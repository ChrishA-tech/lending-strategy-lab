"""Illustrate dated, discounted 12-month and lifetime ECL from a loan snapshot."""
import argparse
import hashlib
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from build import ROOT, load, score_portfolio

FIELDS = ["LoanId", "Status", "PrincipalBalance", "CurrentDebtDaysPrimary", "LastPaymentOn"]
SCENARIOS = {
    "base": {"weight": 0.60, "hazard_multiplier": 1.0, "recovery_fraction": 0.40, "recovery_delay": 12},
    "downside": {"weight": 0.30, "hazard_multiplier": 1.5, "recovery_fraction": 0.30, "recovery_delay": 18},
    "severe": {"weight": 0.10, "hazard_multiplier": 2.0, "recovery_fraction": 0.20, "recovery_delay": 24},
}


def staged_population(snapshot):
    population, audit = load(snapshot)
    _, heldout = score_portfolio(population)
    fields = pd.read_csv(snapshot, usecols=FIELDS)
    joined = heldout.merge(fields, on="LoanId", validate="one_to_one")
    asof = joined.ReportAsOfEOD.iloc[0]
    paid_on = pd.to_datetime(joined.LastPaymentOn, format="%Y-%m-%d", errors="coerce")
    if (joined.LastPaymentOn.notna() & paid_on.isna()).any() or paid_on.gt(asof).any():
        raise ValueError("Unexpected last payment date")
    active = joined.Status.isin(["Current", "Late"]) & joined.PrincipalBalance.gt(0)
    selected = joined.loc[active].copy()
    selected["stage"] = np.select(
        [selected.DefaultDate.notna(), selected.CurrentDebtDaysPrimary.ge(30)], [3, 2], default=1
    )
    ambiguous = selected.Status.eq("Late") & selected.CurrentDebtDaysPrimary.isna() & selected.stage.ne(3)
    if ambiguous.any():
        warnings.warn(f"Excluded {int(ambiguous.sum())} late loans with unknown delinquency days")
        selected = selected.loc[~ambiguous].copy()
    maturity = pd.to_datetime([
        date + pd.DateOffset(months=int(term))
        for date, term in zip(selected.LoanDate, selected.LoanDuration)
    ])
    remaining = np.ceil((maturity - asof).days / (365.25 / 12)).astype(int)
    expired = selected.stage.ne(3).to_numpy() & (remaining <= 0)
    selected["months"] = np.maximum(remaining, 1)
    selected = selected.loc[~expired].copy()
    audit.update({"holdout_originations": len(joined), "active_positive_balance": int(active.sum()),
                  "excluded_unclear_arrears": int(ambiguous.sum()),
                  "excluded_matured_nondefault": int(expired.sum()),
                  "dated_last_payment_field_present": int(paid_on.notna().sum())})
    return asof, selected, audit


def cashflows(portfolio, asof):
    output = []
    for scenario, assumptions in SCENARIOS.items():
        delay = assumptions["recovery_delay"]
        for stage, part in portfolio.groupby("stage"):
            current = part.PrincipalBalance.to_numpy()
            months = part.months.to_numpy()
            rate = part.Interest.to_numpy() / 1200
            # Stages 1–2 start from a 12-month origination PD. Current hazard
            # changes are illustrative, including the Stage 2 multiplier.
            hazard = -np.log1p(-part.model.to_numpy()) / 12
            hazard *= assumptions["hazard_multiplier"] * (2 if stage == 2 else 1)
            payment = current * rate / (-np.expm1(-months * np.log1p(rate)))
            flows = {}
            for month in (range(0, 1) if stage == 3 else range(1, months.max() + 1)):
                if stage == 3:
                    exposure = current
                else:
                    elapsed = month - 1
                    growth = np.expm1(elapsed * np.log1p(rate))
                    balance = np.maximum(current * (1 + growth) - payment * growth / rate, 0)
                    marginal_pd = np.exp(-hazard * elapsed) * (-np.expm1(-hazard))
                    exposure = balance * marginal_pd * (month <= months)
                discount = (1 + rate) ** month
                recovery = exposure * assumptions["recovery_fraction"]
                labels = ["lifetime"] + (["12_month_default_window"] if month <= 12 else [])
                for label in labels:
                    for offset, leg, amount, pv in [
                        (month, "default_exposure", exposure, exposure / discount),
                        (month + delay, "projected_recovery", recovery,
                         recovery / ((1 + rate) ** (month + delay))),
                    ]:
                        values = flows.setdefault((label, offset, leg), np.zeros(2))
                        values += (amount.sum(), pv.sum())
            for (horizon, month, leg), (amount, pv) in sorted(flows.items()):
                output.append({"stage": int(stage), "scenario": scenario, "horizon": horizon,
                               "date": (asof + pd.DateOffset(months=month)).date().isoformat(),
                               "leg": leg, "projected_eur": float(amount), "discounted_eur": float(pv)})
    return pd.DataFrame(output)


def results(snapshot):
    asof, portfolio, audit = staged_population(snapshot)
    flows = cashflows(portfolio, asof)
    loss = flows.assign(signed=flows.discounted_eur.where(flows.leg.eq("default_exposure"),
                                                           -flows.discounted_eur))
    totals = loss.groupby(["stage", "scenario", "horizon"]).signed.sum()
    stages = {}
    for stage, part in portfolio.groupby("stage"):
        by_scenario = {
            name: {horizon: float(totals.loc[stage, name, horizon])
                   for horizon in ("12_month_default_window", "lifetime")}
            for name in SCENARIOS
        }
        weighted = {h: sum(SCENARIOS[name]["weight"] * result[h] for name, result in by_scenario.items())
                    for h in ("12_month_default_window", "lifetime")}
        selected = "12_month_default_window" if stage == 1 else "lifetime"
        stages[str(stage)] = {"loans": len(part), "reported_principal_balance_eur": float(part.PrincipalBalance.sum()),
                              "by_scenario_eur": by_scenario, "weighted_eur": weighted,
                              "selected_horizon": selected, "selected_ecl_eur": weighted[selected]}
    with snapshot.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    summary = {"as_of": asof.date().isoformat(), "source_sha256": checksum, "audit": audit,
               "scenarios": SCENARIOS, "stages": stages,
               "illustrative_portfolio_ecl_eur": sum(s["selected_ecl_eur"] for s in stages.values())}
    return summary, flows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    settings = parser.parse_args()
    summary, flows = results(settings.snapshot)
    (ROOT / "data/staged_ecl.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    flows.to_csv(ROOT / "data/projected_ecl_cashflows.csv", index=False, float_format="%.8f")
    print(json.dumps(summary, indent=2))
