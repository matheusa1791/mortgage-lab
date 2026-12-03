# Mortgage Lab

[Try the live dashboard](https://mortgage-lab.streamlit.app/)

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
| **Stress test** | A permanent rate increase in a chosen month, recurring overpayments, or both. Compare interest and payoff time with the base mortgage and export the simulated schedule. |
| **Affordability** | Gross-income and existing-debt screening at the base rate and an immediate stressed rate, with editable buyer-profile references and a monthly payment budget. |

![Mortgage Lab stress test with a one-point rate increase and a €200 monthly overpayment](docs/screenshots/stress-test.png)

## Financial model

For principal **P** equal to property value less deposit, monthly rate **r** equal to the nominal annual percentage rate divided by 1,200, and term **n** in months, the level monthly instalment is

`M = P × r / (1 − (1 + r)^(−n))`

At 0% interest, `M = P / n`. Each month the model calculates interest on the opening balance, subtracts it from the repayment to find the principal repaid, and carries the closing balance forward. Lifetime interest and repayments are sums of the schedule. The calculation carries precision through the term and displays currency to cents. The final payment clears the remaining balance.

- **Loan-to-value** is `principal / property value × 100`.
- **Loan-to-income** is `principal / gross annual household income`.
- **Gross debt service** is `(monthly mortgage repayment + monthly debt commitments) / (annual gross income / 12) × 100`.
- **Monthly payment budget** is the gross monthly income times the selected debt-service limit, less existing monthly commitments, floored at zero. Dividing this budget by the monthly payment per euro borrowed gives the budget-based loan estimate.
- **Rate shock and overpayments** are evaluated month by month. A rate reset recalculates the scheduled instalment from the opening balance in the reset month and the months left to the original maturity. Recurring overpayments reduce principal from month one and stop when the loan is cleared.

### Worked example

For a €425,000 property, €42,500 deposit, 3.75% annual interest and a 30-year term, the model borrows €382,500 at 90.0% LTV. It estimates **€1,771.42 per month**, **€255,210.17** in interest and **€637,710.17** in total repayments.

### Irish mortgage assumptions

Buyer profiles use the Central Bank of Ireland's standard purchase references for LTV and LTI. The defaults are defined in `assumptions.py` and can be overridden in the dashboard. The 35% gross debt-service limit and two-percentage-point affordability shock are illustrative planning defaults. Allowances, exemptions, lender-specific underwriting, taxes, living costs, fees, insurance, and overpayment charges are outside the model. The nominal-rate schedule assumes equal monthly periods. [Central Bank of Ireland mortgage measures](https://www.centralbank.ie/financial-system/financial-stability/macro-prudential-policy/mortgage-measures)

## Project structure

| File | Responsibility |
| --- | --- |
| `mortgage.py` | Validates loan inputs and calculates payments, schedules and affordability metrics in pure Python. |
| `app.py` | Connects Streamlit inputs to the engine and renders the four dashboard views. |
| `dashboard.py` | Builds Plotly charts, formats euros and converts schedules to pandas tables. |
| `assumptions.py` | Defines configurable Irish buyer profiles and the illustrative debt-service default. |
| `style.css`, `.streamlit/config.toml` | Dashboard styling and app configuration. |
| `tests/` | Financial unit tests and Streamlit interaction tests. |

### Run the tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Tests cover a worked repayment example, reconciliation of the monthly ledger, zero and near-zero rates, rate resets, early payoff, affordability and invalid inputs. Streamlit tests verify the rendered views, scenario edits and recovery from invalid input.
