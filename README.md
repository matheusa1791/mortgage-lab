# Mortgage Lab

[Try the live dashboard](https://mortgage-lab.streamlit.app/)

[![Tests](https://github.com/matheusa1791/mortgage-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/matheusa1791/mortgage-lab/actions/workflows/tests.yml)

A Python dashboard for exploring Irish residential mortgage repayments. Compare borrowing options, see how a rate increase changes the repayment, and check how existing commitments affect the household budget.

![Mortgage Lab overview with mortgage inputs, key figures and repayment charts](docs/screenshots/overview.png)

## Run locally

Use Python 3.12. From the project directory, create a virtual environment and install the dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

On macOS or Linux, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`. Streamlit prints the local URL, normally `http://localhost:8501`.

## Dashboard

| View | What it shows |
| --- | --- |
| **Overview** | Monthly repayment, lifetime interest, total repayment and LTV. Explore the balance curve and principal/interest split, then inspect or export every monthly payment. |
| **Compare** | The base mortgage alongside two editable alternatives, with a metrics table and overlaid balance projections. |
| **Stress test** | Model a fixed-rate period, a rate at expiry, an additional permanent rate rise and recurring overpayments. Inspect rate milestones and export the simulated schedule. |
| **Affordability** | Model gross and net household income, monthly living costs and debt. Compare the requested loan with the lowest applicable LTV, LTI and stressed repayment limits. |
| **Purchase costs** | Estimate deposit and upfront cash including stamp duty and fees, and monthly outgoings including mortgage protection and home insurance. |

![Mortgage Lab stress test with a fixed-rate expiry and monthly overpayments](docs/screenshots/stress-test.png)

![Mortgage Lab affordability with living costs and a combined borrowing estimate](docs/screenshots/affordability.png)

## Financial model

For principal **P** equal to property value less deposit, monthly rate **r** equal to the nominal annual percentage rate divided by 1,200, and term **n** in months, the level monthly instalment is

`M = P × r / (1 − (1 + r)^(−n))`

At 0% interest, `M = P / n`. Each month the model calculates interest on the opening balance, subtracts it from the repayment to find the principal repaid, and carries the closing balance forward. Lifetime interest and repayments are sums of the schedule. The calculation carries precision through the term and displays currency to cents. The final payment clears the remaining balance.

- **Loan-to-value** is `principal / property value × 100`.
- **Loan-to-income** is `principal / gross annual household income`.
- **Gross debt service** is `(monthly mortgage repayment + monthly debt commitments) / (annual gross income / 12) × 100`.
- **Monthly payment budget** is the smaller of the gross debt-service allowance after existing debt and the net monthly income left after existing debt and living costs. The payment budget has a floor of zero. Dividing it by the monthly payment per euro at the stressed rate gives the repayment-based borrowing limit.
- **Combined borrowing limit** is the lowest applicable value of the property price multiplied by the LTV reference, gross annual income multiplied by the LTI reference, and the stressed repayment-based limit. The buy-to-let profile omits LTI.
- **Fixed-rate expiry, rate shocks and overpayments** are evaluated month by month. Each rate change recalculates the instalment from the opening balance and original remaining term. The follow-on rate starts in the month after the fixed period. An optional percentage-point increase applies from its selected month. Overpayments reduce principal from month one.
- **Upfront cash and insurance** are shown separately from the loan schedule. Upfront cash adds the deposit, stamp duty and fees. Ongoing cost adds a monthly mortgage protection estimate and one-twelfth of the annual home insurance quote to the base mortgage payment.

### Worked example

For a €425,000 property, €42,500 deposit, 3.75% annual interest and a 30-year term, the model borrows €382,500 at 90.0% LTV. It estimates **€1,771.42 per month**, **€255,210.17** in interest and **€637,710.17** in total repayments.

### Irish mortgage assumptions

Buyer profiles use the Central Bank of Ireland's standard purchase references for LTV and LTI. The defaults are defined in `assumptions.py` and can be overridden in the dashboard. The 35% gross debt-service limit and two-percentage-point affordability shock are illustrative planning defaults. The expense budget uses user-entered take-home pay, recurring living costs and debt. Allowances, exemptions, lender-specific underwriting and overpayment charges are outside the model. [Central Bank of Ireland mortgage measures](https://www.centralbank.ie/financial-system/financial-stability/macro-prudential-policy/mortgage-measures)

The stamp duty estimate uses the marginal bands for a standard residential purchase from 2 October 2024, applied to the price after subtracting any entered VAT. The bands are configurable in `assumptions.py`. Special cases such as bulk acquisitions and reliefs fall outside this estimate. Fee and insurance defaults are editable examples. [Revenue stamp duty rates](https://www.revenue.ie/en/property/stamp-duty/residential-property/rates.aspx) · [VAT-exclusive consideration](https://www.revenue.ie/en/property/stamp-duty/consideration/vat-exclusive-consideration.aspx)

## Project structure

| File | Responsibility |
| --- | --- |
| `mortgage.py` | Validates loan inputs and calculates payments, schedules and affordability metrics in pure Python. |
| `app.py` | Connects Streamlit inputs to the engine and renders the five dashboard views. |
| `dashboard.py` | Builds Plotly charts, formats euros and converts schedules to pandas tables. |
| `assumptions.py` | Defines Irish buyer profiles, illustrative debt-service assumptions and residential stamp duty bands. |
| `purchase_costs.py` | Applies the marginal stamp duty bands to VAT-exclusive consideration. |
| `style.css`, `.streamlit/config.toml` | Dashboard styling and app configuration. |
| `tests/`, `.github/workflows/tests.yml` | Financial and Streamlit interaction tests, with CI on pushes and pull requests. |

### Run the tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Tests cover repayment reconciliation, zero and near-zero rates, rate changes and early payoff, affordability limits, stamp duty band boundaries and invalid inputs. Streamlit tests exercise the dashboard controls and recovery from invalid inputs.

## Licence

[MIT](LICENSE)
