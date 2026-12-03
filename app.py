"""Streamlit entry point for the Mortgage Lab dashboard."""

from math import isclose
from pathlib import Path

import pandas as pd
import streamlit as st

from assumptions import (
    BUYER_PROFILES,
    DEFAULT_DEBT_SERVICE_LIMIT,
    MORTGAGE_MEASURES_URL,
    STAMP_DUTY_RATES_URL,
    VAT_EXCLUSIVE_URL,
)
from dashboard import balance_chart, breakdown_chart, duration, euro, schedule_frame
from mortgage import Mortgage, Projection, RateChange, assess_affordability, borrowing_limits, project
from purchase_costs import estimate_stamp_duty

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
            "Model a fixed-rate expiry, a later rate increase and monthly overpayments.")
    with st.container(border=True, key="simulation_controls"):
        left, middle, right = st.columns(3)
        with left:
            # Keep the widget's range stable when changing the base mortgage.
            shock = st.number_input("Rate increase (percentage points)", 0.0, 100.0, 1.0, 0.25,
                                    format="%.2f", key="shock")
        with middle:
            reset = st.number_input("Rate increase starts in month", 1, 600, 25, key="reset_month")
        with right:
            extra = st.number_input("Monthly overpayment (€)", 0.0, 100_000_000.0, 200.0, 50.0,
                                    format="%.2f", key="extra")
        rate_changes = ()
        if st.toggle("Model a fixed-rate period", key="enable_fixed"):
            fixed, follow_on = st.columns(2)
            with fixed:
                fixed_months = st.number_input("Fixed period (months)", 1, 599, 24, key="fixed_months")
            with follow_on:
                follow_on_rate = st.number_input("Rate after fixed period (%)", 0.0, 100.0, 4.25,
                                                0.05, format="%.2f", key="follow_on_rate")
            if fixed_months >= loan.term_months:
                st.error("Choose a fixed period shorter than the mortgage term.")
                return
            if shock and reset <= fixed_months:
                st.error("Set the rate increase to start after the fixed period, or set it to zero.")
                return
            rate_changes = (RateChange(fixed_months + 1, follow_on_rate),)
    if shock and reset > loan.term_months:
        st.error(f"Choose a rate increase month from 1 to {loan.term_months}.")
        return
    try:
        result = project(loan, extra_monthly=extra, rate_increase=shock,
                         reset_month=reset if shock else 1, rate_changes=rate_changes)
    except ValueError as exc:
        st.error(str(exc))
        return
    events = {change.month for change in rate_changes}
    if shock:
        events.add(reset)
    if any(month > result.months for month in events):
        st.info("The mortgage is paid off before one or more planned rate changes.")
    reference_month = max((month for month in events if month <= result.months), default=1)
    scheduled_payment = result.schedule[reference_month - 1].scheduled_payment
    metrics([
        ("Scheduled repayment", euro(scheduled_payment),
         f"Month {reference_month} · before overpayment"),
        ("Total interest", euro(result.interest), "Across the simulated term"),
        ("Interest change", euro(result.interest - baseline.interest), "Compared with base"),
        ("Time to repay", duration(result.months), f"Base term · {duration(baseline.months)}"),
    ])
    if rate_changes:
        st.dataframe(pd.DataFrame([
            (month, f"{result.schedule[month - 1].annual_rate:.2f}%",
             euro(result.schedule[month - 1].scheduled_payment))
            for month in sorted({1, *events}) if month <= result.months
        ], columns=["Month", "Annual rate", "Scheduled repayment"]), hide_index=True, width="stretch")
    with st.container(border=True, key="simulation_chart"):
        section("Balance under stress", "Overpayments start in month 1 and reduce the balance immediately.")
        st.plotly_chart(balance_chart({"Base mortgage": baseline, "Simulation": result}),
                        theme=None, config=CHART_CONFIG, key="stress_balance")
    st.caption("At the rate reset, the scheduled repayment is recalculated from the remaining "
               "balance and the months left to the original maturity.")
    with st.expander("Simulated monthly amortisation schedule"):
        show_schedule(result, "simulation")


def affordability(loan: Mortgage) -> None:
    section("Affordability assessment", "Screen the base loan against take-home pay, living costs and debt.")
    with st.container(border=True, key="affordability_controls"):
        first, second, third = st.columns(3)
        with first:
            income = st.number_input("Gross annual household income (€)", 0.0, 100_000_000.0,
                                     110_000.0, 1_000.0, format="%.2f", key="income")
        with second:
            net_income = st.number_input("Net annual household income (€)", 0.0, 100_000_000.0,
                                         76_000.0, 1_000.0, format="%.2f", key="net_income",
                                         help="Combined annual take-home pay after taxes and deductions.")
        with third:
            commitments = st.number_input("Existing monthly debt payments (€)", 0.0, 100_000_000.0,
                                          350.0, 50.0, format="%.2f", key="commitments")
        expenses, category = st.columns(2)
        with expenses:
            living = st.number_input("Monthly living expenses (€)", 0.0, 100_000_000.0,
                                     3_250.0, 50.0, format="%.2f", key="living_costs",
                                     help="Include regular costs that continue after purchase. Enter debt payments separately.")
        with category:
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
        base = assess_affordability(loan, income, commitments, limit, net_annual_income=net_income,
                                    monthly_living_expenses=living)
        stressed = assess_affordability(loan, income, commitments, limit, shock,
                                        net_annual_income=net_income, monthly_living_expenses=living)
        limits = borrowing_limits(loan, income, ltv_limit, lti_limit, stressed)
    except ValueError as exc:
        st.error(str(exc))
        return
    limiting_factor, combined_limit = limits.binding
    limit_gap = combined_limit - loan.principal
    metrics([
        ("Estimated borrowing limit", euro(combined_limit, 0), f"Limited by {limiting_factor.lower()}"),
        ("Stressed debt service", f"{stressed.debt_to_income:.1f}%", f"At {loan.annual_rate + shock:.2f}% interest"),
        ("Stressed budget headroom", euro(stressed.payment_headroom), "Against the tighter payment budget"),
        ("Cash left after stress", euro(stressed.net_cash_remaining), "After living costs and debt"),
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
    lti_text = f" · LTI {euro(limits.lti, 0)}" if limits.lti is not None else ""
    st.markdown(
        f"**Borrowing limits** · LTV {euro(limits.ltv, 0)}{lti_text} · "
        f"Stressed repayment affordability {euro(limits.repayment, 0)}"
    )
    if limit_gap < -0.005:
        st.warning(f"The requested loan exceeds this estimate by {euro(-limit_gap)}.")
    st.caption(
        f"The monthly mortgage budget is {euro(base.payment_budget)}. It uses the smaller of the "
        "gross debt-service allowance and the cash available after living costs and existing debt."
    )
    st.caption(
        "Illustrative planning screen. The gross debt-service limit is user-defined. "
        "Allowances, exemptions and lender-specific underwriting are outside this model. "
        f"[Central Bank of Ireland mortgage measures]({MORTGAGE_MEASURES_URL})."
    )


def purchase_costs(loan: Mortgage, baseline: Projection) -> None:
    section("Purchase costs", "Estimate the cash needed upfront and the monthly cost with insurance.")
    with st.container(border=True, key="purchase_controls"):
        first, second, third = st.columns(3)
        with first:
            legal = st.number_input("Legal and conveyancing (€)", 0.0, 100_000.0, 1_800.0, 100.0)
        with second:
            valuation = st.number_input("Valuation (€)", 0.0, 100_000.0, 150.0, 25.0)
        with third:
            lender = st.number_input("Upfront lender fees (€)", 0.0, 100_000.0, 0.0, 50.0)
        first, second, third = st.columns(3)
        with first:
            protection = st.number_input("Mortgage protection per month (€)", 0.0, 10_000.0, 25.0, 5.0)
        with second:
            home = st.number_input("Home insurance per year (€)", 0.0, 100_000.0, 480.0, 25.0)
        with third:
            vat = st.number_input("VAT included in property price (€)", 0.0, 100_000_000.0, 0.0,
                                  500.0, key="purchase_vat",
                                  help="Enter the VAT amount shown for the purchase, if applicable.")
    if vat >= loan.property_value:
        st.error("The VAT amount must be below the property value.")
        return
    duty = estimate_stamp_duty(loan.property_value - vat)
    fees = legal + valuation + lender
    monthly_insurance = protection + home / 12
    metrics([
        ("Estimated cash upfront", euro(loan.deposit + duty + fees), "Deposit, stamp duty and fees"),
        ("Stamp duty", euro(duty), "Standard residential purchase"),
        ("Other upfront fees", euro(fees), "Legal, valuation and lender fees"),
        ("Monthly cost with insurance", euro(baseline.initial_payment + monthly_insurance),
         f"Includes {euro(monthly_insurance)} estimated insurance"),
    ])
    st.caption(
        "Fee and premium inputs are editable examples. Enter your quotes and include recurring "
        "insurance in living costs if you want it included in the affordability screen. "
        f"[Revenue stamp duty rates]({STAMP_DUTY_RATES_URL}) · "
        f"[VAT-exclusive consideration]({VAT_EXCLUSIVE_URL})"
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
    tabs = st.tabs(["Overview", "Compare", "Stress test", "Affordability", "Purchase costs"])
    with tabs[0]:
        overview(loan, baseline)
    with tabs[1]:
        compare(loan, baseline)
    with tabs[2]:
        simulate(loan, baseline)
    with tabs[3]:
        affordability(loan)
    with tabs[4]:
        purchase_costs(loan, baseline)
    st.html('<div class="footer">Illustrative model. Mortgage repayment metrics exclude fees, insurance and overpayment charges.</div>')


if __name__ == "__main__":
    main()
