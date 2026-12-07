"""Build a de-identified aggregate lending benchmark from the dated Bondora snapshot."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parent
FIELDS = ['LoanId', 'LoanDate', 'DefaultDate', 'ReportAsOfEOD', 'LoanDuration', 'Amount', 'Interest', 'Rating']
FEATURES = ['Rating', 'Amount', 'LoanDuration']
RATINGS = ['AA', 'A', 'B', 'C', 'D', 'E', 'F', 'HR']


def load(path):
    data = pd.read_csv(path, usecols=FIELDS, low_memory=False)
    original = len(data)
    date_fields = ['LoanDate', 'DefaultDate', 'ReportAsOfEOD']
    bad_date = pd.Series(False, index=data.index)
    for name in date_fields:
        original_values = data[name]
        data[name] = pd.to_datetime(original_values, errors='coerce', format='%Y-%m-%d')
        bad_date |= original_values.notna() & data[name].isna()
    if bad_date.any() or data.ReportAsOfEOD.nunique() != 1 or data.ReportAsOfEOD.isna().any():
        raise ValueError('Invalid date or inconsistent reporting snapshot')
    if data.LoanId.isna().any() or data.LoanId.duplicated().any():
        raise ValueError('Expected exactly one record per loan')
    horizon = data.LoanDate + pd.DateOffset(years=1)
    quality = (data.Rating.isin(RATINGS) & data.Amount.between(1, 100000)
               & data.LoanDuration.between(1, 120) & data.Interest.between(0, 100)
               & data.LoanDate.notna())
    chronology = data.DefaultDate.isna() | data.DefaultDate.between(data.LoanDate, data.ReportAsOfEOD)
    mature = horizon.le(data.ReportAsOfEOD)
    usable = data.loc[quality & chronology & mature].copy()
    usable['default12'] = usable.DefaultDate.le(horizon.loc[usable.index]).astype(int)
    usable['defaultDays'] = (usable.DefaultDate - usable.LoanDate).dt.days
    usable['quarter'] = usable.LoanDate.dt.to_period('Q').astype(str)
    return usable, {'sourceRows': original, 'eligibleRows': len(usable),
                    'excludedInvalid': int((~(quality & chronology)).sum()),
                    'excludedImmature': int((quality & chronology & ~mature).sum()),
                    'asOf': data.ReportAsOfEOD.iloc[0].date().isoformat()}


def scores(target, prediction):
    return {'brier': brier_score_loss(target, prediction),
            'rocAuc': roc_auc_score(target, prediction),
            'prAuc': average_precision_score(target, prediction)}


def score_portfolio(data):
    # A one-year gap lets all training outcomes mature before the holdout starts.
    train = data[data.LoanDate.between('2015-01-01', '2018-12-31')]
    test = data[data.LoanDate.between('2020-01-01', '2020-06-30')].copy()
    if min(len(train), len(test)) < 1000 or test.default12.nunique() < 2:
        raise ValueError('Expected both time splits and both target classes')
    preprocess = ColumnTransformer([
        ('rating', OneHotEncoder(handle_unknown='error'), ['Rating']),
        ('numeric', StandardScaler(), ['Amount', 'LoanDuration']),
    ])
    model = make_pipeline(preprocess, LogisticRegression(max_iter=1000))
    model.fit(train[FEATURES], train.default12)
    test['model'] = model.predict_proba(test[FEATURES])[:, 1]
    baseline = train.groupby('Rating').default12.mean()
    test['baseline'] = test.Rating.map(baseline)
    return train, test


def build(data, audit):
    train, test = score_portfolio(data)
    # Timing profile estimated on training defaults only, then scaled by each prediction.
    midpoints = [round(month * 365.25 / 12) for month in range(1, 12)]
    defaults = train.loc[train.default12.eq(1), 'defaultDays']
    timing = [float(defaults.le(day).mean()) for day in midpoints] + [1.0]
    vintages = []
    for quarter, part in test.groupby('quarter'):
        vintages.append({'quarter': quarter, 'count': len(part),
                         'actual': [float((part.default12.eq(1) & part.defaultDays.le(day)).mean())
                                    for day in midpoints] + [float(part.default12.mean())],
                         'predicted': [float(part.model.mean() * weight) for weight in timing],
                         'baseline': [float(part.baseline.mean() * weight) for weight in timing]})
    bands = []
    for rating, part in test.groupby('Rating'):
        bands.append({'rating': rating, 'count': len(part), 'observed': float(part.default12.mean()),
                      'pd': float(part.model.mean()), 'baseline': float(part.baseline.mean()),
                      'amount': float(part.Amount.median()), 'term': int(part.LoanDuration.median()),
                      'rate': float(part.Interest.median()) / 100})
    # Export aggregates exclusively. No loan identifiers, personal data or row-level records.
    return {'audit': audit, 'train': len(train), 'test': len(test),
            'metrics': {'Rating baseline': scores(test.default12, test.baseline),
                        'Logistic model': scores(test.default12, test.model)},
            'vintages': vintages, 'bands': sorted(bands, key=lambda b: RATINGS.index(b['rating']))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path, help='Bondora CSV or single-CSV ZIP')
    args = parser.parse_args()
    frame, audit = load(args.snapshot)
    with args.snapshot.open('rb') as file:
        audit['sha256'] = hashlib.file_digest(file, 'sha256').hexdigest()
    payload = build(frame, audit)
    (ROOT / 'data').mkdir(exist_ok=True)
    target = ROOT / 'data/benchmark.js'
    temporary = target.with_suffix('.tmp')
    temporary.write_text('const BENCHMARK = ' + json.dumps(payload, allow_nan=False) + ';\n')
    temporary.replace(target)
    print(json.dumps({key: payload[key] for key in ('audit', 'train', 'test', 'metrics')}, indent=2))


if __name__ == '__main__':
    main()
