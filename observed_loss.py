"""Audit reported exposure and observed principal recoveries on Bondora defaults."""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from build import ROOT, load

FIELDS = ["LoanId", "EAD1", "PrincipalRecovery", "PrincipalBalance"]


def reconcile(frame):
    complete = frame.EAD1.gt(0) & frame.PrincipalRecovery.ge(0) & frame.PrincipalBalance.notna()
    valid = frame.loc[complete].copy()
    valid["net_principal"] = valid.EAD1 - valid.PrincipalRecovery
    valid["age_months"] = (valid.ReportAsOfEOD - valid.DefaultDate).dt.days / 30.4375
    valid["zero_balance"] = valid.PrincipalBalance.abs().le(0.01)
    ead = float(valid.EAD1.sum())
    summary = {
        "recorded_defaults": len(frame), "usable_defaults": len(valid),
        "unusable_defaults": int((~complete).sum()),
        "ead1_eur": ead, "principal_recovered_eur": float(valid.PrincipalRecovery.sum()),
        "net_principal_as_of_eur": float(valid.net_principal.sum()),
        "principal_recovery_to_ead": float(valid.PrincipalRecovery.sum() / ead),
        "snapshot_residual_ratio": float(valid.net_principal.sum() / ead),
        "median_months_since_default": float(valid.age_months.median()),
        "positive_reported_principal_balance": int(valid.PrincipalBalance.gt(0.01).sum()),
        "zero_reported_principal_balance": int(valid.zero_balance.sum()),
        "recoveries_exceeding_ead1": int(valid.net_principal.lt(-0.01).sum()),
        "mean_absolute_error_ead1_vs_issued_eur": float((valid.EAD1 - valid.Amount).abs().mean()),
    }
    return valid, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    loans, audit = load(args.snapshot)
    exposure = pd.read_csv(args.snapshot, usecols=FIELDS)
    population = loans.merge(exposure, on="LoanId", validate="one_to_one")
    defaults = population[population.default12.eq(1)]
    train = defaults[defaults.LoanDate.between("2015-01-01", "2018-12-31")]
    test = defaults[defaults.LoanDate.between("2020-01-01", "2020-06-30")]
    train_usable, history = reconcile(train)
    test_usable, holdout = reconcile(test)
    calibration = train_usable.EAD1.sum() / train_usable.Amount.sum()
    inferred = test_usable.Amount * calibration
    holdout["mean_absolute_error_calibrated_ead_eur"] = float((inferred - test_usable.EAD1).abs().mean())
    holdout["calibrated_ead_total_eur"] = float(inferred.sum())
    holdout["issued_principal_on_usable_defaults_eur"] = float(test_usable.Amount.sum())
    with args.snapshot.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    result = {"as_of": audit["asOf"], "source_sha256": checksum,
              "history": history, "out_of_time": holdout,
              "train_ead_to_issued_principal_ratio": float(calibration),
              "holdout_by_origination_quarter": {
                  str(quarter): reconcile(part)[1] for quarter, part in test.groupby("quarter")
              }}
    (ROOT / "data" / "observed_loss.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
