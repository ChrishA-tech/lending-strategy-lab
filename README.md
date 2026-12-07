# Lending Strategy Lab

An end-to-end credit risk portfolio project using observed origination and default dates for European consumer loans. All monetary amounts are in euros. The framework illustrates methods used in UK lending analytics. The dataset contains no UK loan outcomes.

## Quick start

Open `index.html` from the extracted folder. The dashboard uses an included aggregate snapshot. To serve it locally, run `python -m http.server 8766 --bind 127.0.0.1` in this folder and open http://localhost:8766/.

To reproduce the benchmark:

1. Download the [Bondora data archive](https://www.kaggle.com/datasets/sid321axn/bondora-peer-to-peer-lending-loan-data/download) (report date 20 July 2021).
2. Install the dependencies with `python -m pip install -r requirements.txt`.
3. Run `python build.py /path/to/bondora.zip`. The script also accepts the extracted CSV.
4. Run `python -m unittest discover -s tests` and `node --test tests/finance.test.js`.

The project includes a derived aggregate snapshot, not individual loan records. The source archive SHA-256 is stored in that snapshot. Use the source dataset under its published terms.

## Forecasting workflow

- Load eight fields, validate date formats, enforce unique loan identifiers, and exclude invalid records or loans with less than 12 months of observable follow-up. The source contains 179,235 records. Of these, 5,614 fail quality rules and 30,452 further records lack a complete observation window.
- Use the source's recorded DefaultDate within one year of origination as the binary outcome. A missing default date is treated as no recorded default within the horizon. Early repayment is not separately modelled in this dataset preparation. The target is recorded defaults in the originated portfolio.
- Train on 58,713 loans originated in 2015–2018. Leave 2019 out so all training labels mature before 2020. Score 17,908 loans originated in January–June 2020. No holdout observations are used to fit the model or train the timing distribution.
- Compare historical 12-month rates by Bondora rating with a logistic model using rating, issued amount and term. The rating is an external lender assessment. Results are conditional on access to a comparable origination-time rating.
- Form monthly vintage curves by scaling predicted 12-month probability by the historical cumulative default timing profile, using approximate monthly day buckets (exact one-year horizon at month 12).

| Holdout measure | Historical rating baseline | Logistic model |
| --- | ---: | ---: |
| ROC AUC | 0.6878 | 0.6974 |
| Average precision | 0.3648 | 0.4013 |
| Brier score | 0.1586 | 0.1582 |

The model overpredicts the absolute default rate in both holdout vintages. For Q1, it predicts 29.6% versus 24.1% observed. For Q2, it predicts 24.5% versus 12.0% observed. Ranking improves, while the forecast probabilities remain unsuitable for setting real loan prices. The shift in origination volume or default rate does not establish a causal explanation.

## Loan economics and policy

Each risk band uses the holdout median issued amount, term and interest rate, and the mean out-of-time predicted 12-month probability. The dashboard uses a fixed-amortisation schedule and converts stressed probability into a constant monthly hazard over the term. Surviving loans make scheduled payments. Defaults stop payments and produce expected recovery after a six-month delay. The model discounts expected cash flows at the annual funding rate and subtracts the principal and a €40 upfront operating cost. It has no explicit prepayment, capital, servicing, tax or take-up model. The post-12-month hazard, funding cost, loss severity and operating cost are modelling assumptions.

The rating cutoff accepts AA–C at their observed median rates. The alternative takes the largest of 100%, 75%, and 50% of the representative amount that satisfies the monthly payment cap and non-negative NPV at the lower of the observed median rate and illustrative market rate. A numerical solver finds the full-amount break-even rate by band. The comparison across the portfolio weights these representative offers by their observed band counts. Changing the amount or rate holds band PD fixed apart from the stress factor. The cap is illustrative and does not establish individual affordability.

Under the default scenario, the band C representative loan has approximately €76 expected NPV and a 22.0% break-even rate. At 1.5× default risk, none of the candidate amounts in that band meets both rules at the same pricing assumptions. The approval-share, pricing, loss and NPV outputs are modelled scenarios on historically originated loans. Outcomes for rejected applicants, borrower price response and the causal effect of offering a different loan amount are unobserved.

## CV summary

Built an end-to-end credit strategy backtest using 17,908 time-held-out consumer loans, with 12-month vintage default forecasts, discounted loan NPV, payment-capped approval scenarios and risk-band break-even pricing.

## Portfolio validation and loss stress

Run `python portfolio_stress.py /path/to/bondora.zip` to regenerate the [aggregate stress results](data/portfolio_stress.json). The script reuses the dated split and scored portfolio used in the dashboard, then measures calibration and illustrates scenario-weighted 12-month credit loss across 17,908 held-out loans and €43.39m in issued principal.

| Scenario | Default odds multiplier | Assumed LGD | Weight | Illustrative 12-month loss |
| --- | ---: | ---: | ---: | ---: |
| Base | 1.0× | 40% | 60% | €4.95m |
| Downside | 1.5× | 50% | 30% | €8.03m |
| Severe | 2.0× | 60% | 10% | €11.35m |
| Scenario-weighted | | | | €6.51m |

For each loan, the scenario scales model-implied default odds, converts them back to probability and multiplies by issued principal and scenario LGD. The portfolio weighted loss averages scenario totals. Origination principal proxies EAD. LGD, odds multipliers and weights are illustrative assumptions. The study has no macroeconomic forecast, actual balances at default, recovery timing, discounting, staging, lifetime loss or bank capital calculation. The calculation illustrates the PD × LGD × EAD framework and scenario weighting.

The estimated base default rate was 28.53%, versus 21.59% observed. Both the rating baseline and challenger overpredicted defaults on the holdout, which limits confidence in the illustrative loss levels. Before using the scores for lending or provisioning, obtain actual exposure and recovery histories, validate calibration on a newer out-of-time cohort and independently review the scenarios. The test portfolio consists of European consumer loans from Bondora.
