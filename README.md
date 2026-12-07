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

## Observed exposure and recovery audit

Run `python observed_loss.py /path/to/bondora.zip` to reproduce the [observed aggregates](data/observed_loss.json). The audit joins lender-reported EAD1, principal recoveries and reported principal balance to the same matured loan cohorts. It compares exposure conditional on observed 12-month default. Check the source field definition before using EAD1 as an accounting balance.

| First-year defaults | 2015–18 originations | Jan–Jun 2020 originations |
| --- | ---: | ---: |
| Usable defaulted loans | 17,284 | 3,866 |
| Reported EAD1 | €42.91m | €9.09m |
| Principal recovered by 20 July 2021 | €9.34m | €0.48m |
| Median months since default at snapshot | 39.8 | 9.4 |

A simple exposure challenger multiplies issued principal by the historical EAD1-to-issued-principal ratio of 0.9675. Against reported EAD1 on the 2020 defaulted cohort, it reduced mean absolute error from €104.47 to €75.61. This conditional validation uses origination principal as the prediction input and measures performance only for loans that defaulted and had usable EAD1.

Holdout recoveries were 5.27% of reported EAD1 at the snapshot. The corresponding principal residual was €8.61m. A total of 3,659 loans still showed positive principal balances, and the earlier cohort had much longer for recoveries to accumulate. Snapshot residuals measure exposure less recoveries through the reporting date. The two vintage ratios cannot establish whether ultimate severity changed.

IFRS 9 use would require dated post-default cash flows and costs for discounted loss measurement, point-in-time exposure and repeated credit-risk observations for significant-increase-in-credit-risk assessment and staging, and forecasts for 12-month and lifetime default risk under documented scenarios. The dataset's recovery-stage field concerns collections. The audit reports observed components separately from the illustrative scenarios above.

## Dated staging and lifetime expected credit loss

The [staged ECL exercise](STAGED_ECL.md) applies snapshot staging proxies to 14,387 active loans, exports dated projected and discounted default/recovery legs, and reconciles 12-month versus lifetime estimates. The report states which fields are observed, which cash flows are projected, and what would be needed for provisioning.

## Larger TensorFlow default challenger

The TensorFlow extension trains on 33,633 loans from 2015–2017, selects the stopping epoch on 25,080 loans originated in 2018 and compares frozen models on 17,908 loans originated in January–June 2020. The year-2019 gap allows the tuning labels to mature. Logistic regression and TensorFlow use the same training observations and input features. Install `tensorflow-cpu==2.20.0` alongside the standard requirements and run `python tensorflow_challenger.py /path/to/bondora.zip`.

| Model | Holdout ROC AUC | Brier score | Mean predicted default |
|---|---:|---:|---:|
| Logistic regression | 0.6970 | 0.16310 | 30.62% |
| TensorFlow | 0.6857 | 0.16289 | 30.05% |

The paired 95% stratified loan-bootstrap AUC difference interval was [−0.0158, −0.0070] (TensorFlow minus logistic; 2,000 resamples). Retain the logistic benchmark on discrimination. Both models overpredicted the 21.59% observed default rate. The interval is conditional on the fitted models and this historical holdout; common vintage effects and repeat borrowers may reduce effective sample size. These estimates use earlier training data than the original dashboard benchmark. [Run artifacts](data/tensorflow_challenger.json)
