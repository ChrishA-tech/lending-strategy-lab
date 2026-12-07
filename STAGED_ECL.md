# Dated staging and lifetime ECL exercise

## Population and staging

Use the 20 July 2021 Bondora reporting snapshot and start with 17,908 loans originated in January–June 2020. Select 14,446 current or late accounts with positive reported principal; exclude 59 non-defaulted accounts past calculated contractual maturity. The remaining 14,387 accounts enter the exercise.

| Stage proxy | Snapshot rule | Loans | Reported principal | Weighted 12-month ECL | Weighted lifetime ECL | Selected horizon |
|---|---|---:|---:|---:|---:|---|
| 1 | No recorded default and below the arrears trigger | 8,914 | €16.94m | €3.10m | €4.25m | 12-month default window |
| 2 | No recorded default and at least 30 days past due on the primary schedule | 455 | €0.97m | €0.32m | €0.38m | Lifetime |
| 3 | Recorded default and positive active principal | 5,018 | €11.84m | €9.15m | €9.15m | Lifetime |

A recorded default takes precedence over arrears. The Stage 2 rule is a delinquency proxy for significant increase in credit risk. It does not compare current lifetime risk against risk at initial recognition; the available snapshot lacks repeated borrower risk estimates and cure histories. The lender's recorded default acts as a credit-impaired proxy.

## Dated cash flows and discounting

Start with reported principal balance. Approximate maturity from origination date and term, project a level-payment amortisation schedule, and apply constant marginal hazards derived from the existing 12-month origination PD. The illustrative Stage 2 hazard is twice the unstressed Stage 1 mapping for the same PD. Under each scenario, multiply the hazard again by the scenario factor. Stage 3 starts with current outstanding principal at month zero.

At each projected default date, compute probability-weighted principal exposure. Model a single principal recovery at the default date plus the scenario lag. Discount both legs back to the reporting date using the contractual interest rate as a proxy for effective interest rate. Stage 1 includes defaults within 12 months and includes associated recoveries even when received later. Stage 2 includes defaults through remaining maturity. Stage 3 is already defaulted, so the two diagnostic windows coincide.

| Scenario | Weight | Hazard multiplier | Recovery fraction | Recovery lag |
|---|---:|---:|---:|---:|
| Base | 60% | 1.0× | 40% | 12 months |
| Downside | 30% | 1.5× | 30% | 18 months |
| Severe | 10% | 2.0× | 20% | 24 months |

The three selected stage amounts sum to **€12.64m in illustrative weighted ECL**. Using lifetime instead of the 12-month default window for Stage 2 adds **€65,364** to that cohort. These values depend on the amortisation, hazard, scenario, recovery and discount assumptions. The [dated aggregates](data/projected_ecl_cashflows.csv) contain both windows; use the selected window per stage so amounts are counted once.

## Data boundary

The source has dates for origination, recorded default and last payment, a snapshot principal balance and cumulative principal recoveries. There is no loan-level transaction ledger with matched cash-flow amounts and dates. The exported dated amounts are **projections**, and the observed recovery totals are reported separately in the [recovery audit](data/observed_loss.json). Calibration on the same vintages showed PD overprediction. The forecast also assumes scheduled amortisation, no early repayment, and a single recovery with no workout expenses. The exercise demonstrates an IFRS 9-style method. Validation for provisioning would require a complete dated cash-flow ledger, effective interest rates, repeated credit-risk grades, observed recoveries and costs, supported macroeconomic scenarios and independent review.

## Reproduce

`python staged_ecl.py /path/to/bondora.zip` regenerates the [summary](data/staged_ecl.json) and the dated aggregate CSV. The source hash and reporting date are included.
