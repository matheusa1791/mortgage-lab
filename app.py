"""Streamlit entry point for the Mortgage Lab dashboard."""

from math import isclose
from pathlib import Path

import pandas as pd
import streamlit as st

from assumptions import BUYER_PROFILES, DEFAULT_DEBT_SERVICE_LIMIT, MORTGAGE_MEASURES_URL
from dashboard import balance_chart, breakdown_chart, duration, euro, schedule_frame
from mortgage import Mortgage, Projection, assess_affordability, project

APP_DIR = Path(__file__).resolve().parent
CHART_CONFIG = {"displayModeBar": False, "responsive": True}


def section(title: str, description: str = "") -> None:
    copy = f'<p class="section-copy">{description}</p>' if description else ""
    st.html(f'<h2 class="section-title">{title}</h2>{copy}')


def metrics(items: list[tuple[str, str, str]]) -> None:
    cards = []
    for index, (label, value, detail) in enumerate(items):
        modifier = " primary" if index == 0 else ""
        cards.append(f"""
            <div class="stat{modifier}">
                <div class="metric-label">{label}</div>
                <div class="metric-value">{value}</div>
                <div class="metric-detail">{detail}</div>
            </div>
        """)
    st.html(f'<div class="metrics">{"".join(cards)}</div>')


def loan_inputs(key: str, values: tuple[float, float, float, int]) -> Mortgage:
    price, deposit, rate, term = values
    columns = st.columns(4)
    with columns[0]:
        price = st.number_input("Property value (€)", 0.01, 100_000_000.0, price, 5_000.0,
                                key=f"{key}_price", format="%.2f")
    with columns[1]:
        deposit = st.number_input("Deposit (€)", 0.0, 100_000_000.0, deposit, 1_000.0,
                                  key=f"{key}_deposit", format="%.2f")
    with columns[2]:
        rate = st.number_input("Annual interest rate (%)", 0.0, 100.0, rate, 0.05,
                               key=f"{key}_rate", format="%.2f", help="Nominal annual rate.")
    with columns[3]:
        term = st.number_input("Mortgage term (years)", 1, 50, term, key=f"{key}_term")
    return Mortgage(price, deposit, rate, term * 12)


def show_schedule(projection: Projection, key: str) -> None:
    frame = schedule_frame(projection)
    formats = {
        column: st.column_config.NumberColumn(format="€%.2f")
        for column in frame if column.endswith("(€)")
    }
    formats["Rate (%)"] = st.column_config.NumberColumn(format="%.2f%%")
    st.dataframe(frame, column_config=formats, hide_index=True, height=360, width="stretch")
    st.download_button(
        "Download schedule CSV", frame.to_csv(index=False, float_format="%.8f").encode("utf-8-sig"),
        file_name=f"mortgage-{key}-schedule.csv", mime="text/csv", key=f"download_{key}",
    )


def overview(loan: Mortgage, baseline: Projection) -> None:
    left, right = st.columns([1.9, 1], gap="medium")
    with left, st.container(border=True, key="balance_panel"):
        section("Outstanding balance", "Projected mortgage balance from drawdown to final repayment.")
        st.plotly_chart(balance_chart({"Base mortgage": baseline}), theme=None,
                        config=CHART_CONFIG, key="base_balance")
    with right, st.container(border=True, key="breakdown_panel"):
        section("Repayment breakdown", "Principal and interest over the full term.")
        st.plotly_chart(breakdown_chart(loan.principal, baseline.interest), theme=None,
                        config=CHART_CONFIG, key="base_breakdown")
        st.html(f"""
            <div class="legend-row"><span class="swatch principal"></span>
                Principal<strong>{euro(loan.principal)}</strong></div>
            <div class="legend-row"><span class="swatch interest"></span>
                Interest<strong>{euro(baseline.interest)}</strong></div>
        """)
    with st.expander("Full monthly amortisation schedule"):
        show_schedule(baseline, "base")


def compare(loan: Mortgage, baseline: Projection) -> None:
    section("Compare mortgage options", "Change the rate, term, deposit or property value for each alternative.")
    scenarios = {"Base mortgage": (loan, baseline)}
    for name, key, defaults in [
        ("Option A", "option_a", (425_000.0, 60_000.0, 3.50, 25)),
        ("Option B", "option_b", (425_000.0, 42_500.0, 4.25, 30)),
    ]:
        with st.expander(f"Edit {name}"):
            try:
                alternative = loan_inputs(key, defaults)
            except ValueError as exc:
                st.error(str(exc))
            else:
                scenarios[name] = (alternative, project(alternative))
    columns = {}
    for name, (scenario_loan, result) in scenarios.items():
        columns[name] = [
            euro(scenario_loan.principal), f"{scenario_loan.annual_rate:.2f}%",
            duration(result.months), euro(result.initial_payment), euro(result.interest),
            euro(result.total_paid), f"{scenario_loan.ltv:.1f}%",
        ]
    comparison = pd.DataFrame({"Measure": [
        "Loan principal", "Annual rate", "Term", "Monthly repayment", "Total interest",
        "Total repayment", "Loan-to-value",
    ], **columns})
    st.dataframe(comparison, hide_index=True, width="stretch", height=283)
    with st.container(border=True, key="comparison_chart"):
        section("Outstanding balance by option")
        st.plotly_chart(balance_chart({name: result for name, (_, result) in scenarios.items()}),
                        theme=None, config=CHART_CONFIG, key="comparison_balance")


def simulate(loan: Mortgage, baseline: Projection) -> None:
    section("Stress test your mortgage",
            "Model a permanent rate increase, monthly overpayments, or both together.")
    with st.container(border=True, key="simulation_controls"):
        left, middle, right = st.columns(3)
        max_increase = 100.0 - loan.annual_rate
        with left:
            # Keep the widget's range stable when changing the base mortgage.
            shock = st.number_input("Rate increase (percentage points)", 0.0, 100.0, 1.0, 0.25,
                                    format="%.2f", key="shock")
        with middle:
            reset = st.number_input("Rate increase starts in month", 1, 600, 25, key="reset_month")
        with right:
            extra = st.number_input("Monthly overpayment (€)", 0.0, 100_000_000.0, 200.0, 50.0,
                                    format="%.2f", key="extra")
        if loan.annual_rate + shock > 100.0:
            st.error(f"Choose a rate increase of at most {max_increase:.2f} percentage points.")
            return
        if shock and reset > loan.term_months:
            st.error(f"Choose a rate increase month from 1 to {loan.term_months}.")
            return
    result = project(loan, extra_monthly=extra, rate_increase=shock, reset_month=reset if shock else 1)
    shock_applied = bool(shock and reset <= result.months)
    if shock and not shock_applied:
        st.info("The simulated mortgage is paid off before the requested rate increase.")
    reference_month = reset if shock_applied else 1
    scheduled_payment = result.schedule[reference_month - 1].scheduled_payment
    metrics([
        ("Scheduled repayment", euro(scheduled_payment),
         f"Month {reference_month} · before overpayment"),
        ("Total interest", euro(result.interest), "Across the simulated term"),
        ("Interest change", euro(result.interest - baseline.interest), "Compared with base"),
        ("Time to repay", duration(result.months), f"Base term · {duration(baseline.months)}"),
    ])
    with st.container(border=True, key="simulation_chart"):
        section("Balance under stress", "Overpayments start in month 1 and reduce the balance immediately.")
        st.plotly_chart(balance_chart({"Base mortgage": baseline, "Simulation": result}),
                        theme=None, config=CHART_CONFIG, key="stress_balance")
    st.caption("At the rate reset, the scheduled repayment is recalculated from the remaining "
               "balance and the months left to the original maturity.")
    with st.expander("Simulated monthly amortisation schedule"):
        show_schedule(result, "simulation")


def affordability(loan: Mortgage) -> None:
    section("Affordability assessment", "Screen the base loan against your income and existing debt.")
    with st.container(border=True, key="affordability_controls"):
        first, second, third = st.columns(3)
        with first:
            income = st.number_input("Gross annual household income (€)", 0.0, 100_000_000.0,
                                     110_000.0, 1_000.0, format="%.2f", key="income")
        with second:
            commitments = st.number_input("Existing monthly debt payments (€)", 0.0, 100_000_000.0,
                                          350.0, 50.0, format="%.2f", key="commitments")
        with third:
            buyer = st.selectbox("Buyer category", [*BUYER_PROFILES, "Custom"])
    ltv_default, lti_default = BUYER_PROFILES.get(buyer, (90.0, 4.0))
    with st.expander("Edit screening assumptions"):
        first, second, third, fourth = st.columns(4)
        with first:
            limit = st.number_input("Gross debt service limit (%)", 0.0, 100.0,
                                    DEFAULT_DEBT_SERVICE_LIMIT, 1.0, key="debt_limit")
        with second:
            ltv_limit = st.number_input("LTV reference (%)", 0.0, 100.0, ltv_default, 1.0,
                                        key=f"ltv_{buyer}")
        with third:
            lti_limit = None
            if lti_default is not None:
                lti_limit = st.number_input("LTI reference (×)", 0.0, 100.0, lti_default, 0.1,
                                            key=f"lti_{buyer}")
            else:
                st.caption("Buy-to-let has no LTI reference in the Central Bank measures.")
        with fourth:
            shock = st.number_input("Immediate rate stress (points)", 0.0, 100.0, 2.0, 0.25,
                                    key="affordability_shock")
    if income <= 0:
        st.info("Enter gross annual household income above €0 to run the assessment.")
        return
    try:
        base = assess_affordability(loan, income, commitments, limit)
        stressed = assess_affordability(loan, income, commitments, limit, shock)
    except ValueError as exc:
        st.error(str(exc))
        return
    metrics([
        ("Base debt service", f"{base.debt_to_income:.1f}%", f"{euro(base.monthly_debt)} monthly debt"),
        ("Stressed debt service", f"{stressed.debt_to_income:.1f}%", f"At {loan.annual_rate + shock:.2f}% interest"),
        ("Stressed headroom", euro(stressed.payment_headroom), f"Against your {limit:g}% budget"),
        ("Loan-to-income", f"{base.loan_to_income:.2f}×", "Based on gross annual income"),
    ])
    rows = [
        ("Loan-to-value", loan.ltv, ltv_limit, "%"),
        ("Base debt service", base.debt_to_income, limit, "%"),
        ("Stressed debt service", stressed.debt_to_income, limit, "%"),
    ]
    if lti_limit is not None:
        rows.insert(1, ("Loan-to-income", base.loan_to_income, lti_limit, "×"))
    st.dataframe(pd.DataFrame([
        (name, f"{value:.2f}{unit}", f"{threshold:g}{unit}",
         "Within reference" if value <= threshold or isclose(value, threshold) else "Above reference")
        for name, value, threshold, unit in rows
    ], columns=["Measure", "Your scenario", "Reference", "Result"]), hide_index=True, width="stretch")
    st.caption(
        f"Your {limit:g}% gross debt-service budget leaves {euro(base.payment_budget)} per month "
        f"for the mortgage. At the stressed rate this payment supports a loan of about "
        f"{euro(stressed.budget_loan, 0)} before applying LTV or LTI references."
    )
    st.caption(
        "Illustrative planning screen. The gross debt-service limit is user-defined. "
        "Allowances, exemptions, tax, living expenses and lender underwriting are outside this model. "
        f"[Central Bank of Ireland mortgage measures]({MORTGAGE_MEASURES_URL})."
    )


def main() -> None:
    st.set_page_config(page_title="Mortgage Lab | Irish Mortgage Planner", page_icon="🏠", layout="wide")
    st.html(APP_DIR / "style.css")
    st.html("""
        <div class="mast">
            <div class="brand"><span class="brand-mark" aria-hidden="true">M</span>Mortgage Lab</div>
            <div class="market">Ireland · EUR</div>
        </div>
        <div class="hero">
            <h1>Mortgage planner</h1>
            <p>Estimate repayments, compare mortgage options and see how a rate change could affect your budget.</p>
        </div>
    """)
    with st.container(border=True, key="loan_inputs"):
        section("Mortgage details")
        try:
            loan = loan_inputs("base", (425_000.0, 42_500.0, 3.75, 30))
        except ValueError as exc:
            st.error(str(exc))
            return
    baseline = project(loan)
    metrics([
        ("Monthly repayment", euro(baseline.initial_payment), f"{duration(loan.term_months)} term"),
        ("Total interest", euro(baseline.interest), f"At {loan.annual_rate:.2f}% annual interest"),
        ("Total repayment", euro(baseline.total_paid), "Principal and interest"),
        ("Loan-to-value", f"{loan.ltv:.1f}%", f"{euro(loan.principal, 0)} borrowed"),
    ])
    tabs = st.tabs(["Overview", "Compare", "Stress test", "Affordability"])
    with tabs[0]:
        overview(loan, baseline)
    with tabs[1]:
        compare(loan, baseline)
    with tabs[2]:
        simulate(loan, baseline)
    with tabs[3]:
        affordability(loan)
    st.html('<div class="footer">Illustrative monthly repayment model. Fees, insurance and overpayment charges are excluded.</div>')


if __name__ == "__main__":
    main()
