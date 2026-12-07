"""Validate out-of-time default estimates and illustrate 12-month loss stress."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import brier_score_loss

from build import ROOT, RATINGS, load, score_portfolio

SCENARIOS = {
    "base": {"odds_multiplier": 1.0, "lgd": 0.40, "weight": 0.60},
    "downside": {"odds_multiplier": 1.5, "lgd": 0.50, "weight": 0.30},
    "severe": {"odds_multiplier": 2.0, "lgd": 0.60, "weight": 0.10},
}


def portfolio(part):
    pd = part.model.to_numpy()
    exposure = part.Amount.to_numpy()
    scenarios = {}
    for name, assumption in SCENARIOS.items():
        multiplier = assumption["odds_multiplier"]
        stressed_pd = multiplier * pd / (1 + (multiplier - 1) * pd)
        loss = float(np.dot(stressed_pd, exposure) * assumption["lgd"])
        scenarios[name] = {"expected_defaults": float(stressed_pd.sum()), "illustrative_loss_eur": loss}
    return {
        "loans": len(part), "observed_default_rate": float(part.default12.mean()),
        "mean_pd": float(pd.mean()), "calibration_gap": float(pd.mean() - part.default12.mean()),
        "baseline_mean_pd": float(part.baseline.mean()),
        "model_brier": brier_score_loss(part.default12, pd),
        "baseline_brier": brier_score_loss(part.default12, part.baseline),
        "issued_principal_eur": float(exposure.sum()),
        "scenarios": scenarios,
        "weighted_illustrative_loss_eur": sum(
            SCENARIOS[name]["weight"] * outcome["illustrative_loss_eur"]
            for name, outcome in scenarios.items()
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Bondora CSV or single-CSV ZIP")
    args = parser.parse_args()
    population, audit = load(args.snapshot)
    train, test = score_portfolio(population)
    with args.snapshot.open("rb") as file:
        checksum = hashlib.file_digest(file, "sha256").hexdigest()
    result = {"snapshot_as_of": audit["asOf"], "source_sha256": checksum,
              "train_loans": len(train), "scenario_assumptions": SCENARIOS,
              "portfolio": portfolio(test),
              "by_origination_quarter": {key: portfolio(part) for key, part in test.groupby("quarter")},
              "by_rating": {rating: portfolio(test[test.Rating.eq(rating)]) for rating in RATINGS
                            if test.Rating.eq(rating).any()}}
    target = ROOT / "data" / "portfolio_stress.json"
    target.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result["portfolio"], indent=2))


if __name__ == "__main__":
    main()
