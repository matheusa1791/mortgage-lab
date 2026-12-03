import math

import pytest

from mortgage import Mortgage, RateChange, assess_affordability, borrowing_limits, monthly_payment, project


def test_standard_payment_and_totals_against_worked_example():
    loan = Mortgage(250_000, 50_000, 5, 360)
    result = project(loan)
    assert loan.ltv == 80
    assert result.initial_payment == pytest.approx(1073.64, abs=0.005)
    assert result.interest == pytest.approx(186_511.57, abs=0.005)
    assert result.total_paid == pytest.approx(386_511.57, abs=0.005)
    assert result.months == 360
    assert result.schedule[-1].closing_balance == 0


@pytest.mark.parametrize("rate", [0, 1e-10, 3.75, 25, 100])
def test_schedule_reconciles_every_month(rate):
    loan = Mortgage(425_000, 42_500, rate, 360)
    result = project(loan)
    previous_balance = loan.principal
    for row in result.schedule:
        assert row.opening_balance == previous_balance
        assert row.interest == pytest.approx(previous_balance * rate / 1200)
        assert row.payment == pytest.approx(row.interest + row.principal)
        assert row.closing_balance == pytest.approx(previous_balance - row.principal)
        assert row.closing_balance >= 0
        previous_balance = row.closing_balance
    assert sum(row.principal for row in result.schedule) == pytest.approx(loan.principal)
    assert result.total_paid == pytest.approx(loan.principal + result.interest)


def test_zero_rate_and_small_principal():
    assert monthly_payment(120_000, 0, 120) == 1_000
    result = project(Mortgage(100_000, 99_999.99, 0, 600))
    assert result.months == 600
    assert result.total_paid == pytest.approx(0.01)


def test_overpayment_clears_earlier_and_caps_last_payment():
    loan = Mortgage(120_000, 0, 0, 120)
    result = project(loan, extra_monthly=900)
    assert result.months == 64
    assert result.schedule[-1].scheduled_payment == 300
    assert result.schedule[-1].overpayment == 0
    assert result.total_paid == loan.principal
    interest_bearing = Mortgage(120_000, 0, 4, 120)
    assert project(interest_bearing, extra_monthly=900).interest < project(interest_bearing).interest


def test_delayed_rate_shock_recasts_over_remaining_original_term():
    loan = Mortgage(400_000, 40_000, 3.75, 360)
    baseline = project(loan)
    stressed = project(loan, rate_increase=2, reset_month=25)
    reset = stressed.schedule[24]
    assert stressed.schedule[:24] == baseline.schedule[:24]
    assert reset.annual_rate == 5.75
    assert reset.scheduled_payment == pytest.approx(
        monthly_payment(baseline.schedule[23].closing_balance, 5.75, 336)
    )
    assert stressed.months == 360
    assert stressed.interest > baseline.interest


def test_combined_scenario_recasts_from_balance_after_overpayment():
    loan = Mortgage(200_000, 20_000, 3, 240)
    result = project(loan, rate_increase=2, reset_month=13, extra_monthly=500)
    reset = result.schedule[12]
    assert reset.scheduled_payment == pytest.approx(
        monthly_payment(result.schedule[11].closing_balance, 5, 228)
    )
    assert result.months < loan.term_months


def test_shock_at_start_or_after_payoff():
    loan = Mortgage(200_000, 20_000, 3, 240)
    immediate = project(loan, rate_increase=2)
    assert immediate == project(Mortgage(200_000, 20_000, 5, 240))
    early_payoff = project(loan, rate_increase=2, reset_month=24, extra_monthly=200_000)
    assert early_payoff.months == 1
    assert early_payoff.schedule[0].annual_rate == 3


def test_affordability_accounts_for_existing_debt_and_rate_increase():
    loan = Mortgage(180_000, 60_000, 0, 120)
    result = assess_affordability(loan, 60_000, 400, 35)
    assert result.loan_to_income == 2
    assert result.monthly_debt == 1400
    assert result.debt_to_income == 28
    assert result.payment_budget == 1350
    assert result.payment_headroom == 350
    assert result.budget_loan == pytest.approx(162_000)
    assert assess_affordability(loan, 60_000, 400, 35, 3).payment_headroom < 350
    over_budget = assess_affordability(loan, 60_000, 2000, 35)
    assert over_budget.payment_budget == 0
    assert over_budget.budget_loan == 0
    assert over_budget.payment_headroom < 0


@pytest.mark.parametrize("inputs", [
    (0, 0, 3, 360), (200_000, 200_000, 3, 360), (200_000, 210_000, 3, 360),
    (200_000, -1, 3, 360), (200_000, 20_000, math.nan, 360),
    (200_000, 20_000, -1, 360), (200_000, 20_000, 3, 0), (200_000, 20_000, 3, 30.5),
])
def test_invalid_mortgages(inputs):
    with pytest.raises(ValueError):
        Mortgage(*inputs)


@pytest.mark.parametrize("options", [
    {"reset_month": 361}, {"extra_monthly": -50}, {"rate_increase": 99},
])
def test_invalid_simulation(options):
    with pytest.raises(ValueError):
        project(Mortgage(200_000, 20_000, 3, 360), **options)


def test_below_minimum_affordability_income_is_invalid():
    with pytest.raises(ValueError, match="income"):
        assess_affordability(Mortgage(200_000, 20_000, 3, 360), 0, 100, 35)


def test_fixed_expiry_recasts_at_lower_rate_then_applies_later_shock():
    loan = Mortgage(250_000, 50_000, 5, 300)
    baseline = project(loan)
    result = project(loan, rate_changes=(RateChange(37, 3), RateChange(61, 3.5)),
                     rate_increase=1, reset_month=49)
    assert result.schedule[:36] == baseline.schedule[:36]
    for month, rate in [(37, 3), (49, 4), (61, 4.5)]:
        row = result.schedule[month - 1]
        assert row.annual_rate == rate
        assert row.scheduled_payment == pytest.approx(
            monthly_payment(row.opening_balance, rate, loan.term_months - month + 1)
        )
    assert result.schedule[-1].closing_balance == 0


def test_rate_reset_and_shock_can_take_effect_in_the_same_month():
    loan = Mortgage(200_000, 20_000, 98, 120)
    result = project(loan, rate_changes=(RateChange(13, 3),), rate_increase=3, reset_month=13)
    assert result.schedule[11].annual_rate == 98
    assert result.schedule[12].annual_rate == 6
    with pytest.raises(ValueError, match="Only one"):
        project(loan, rate_changes=(RateChange(13, 3), RateChange(13, 4)))


def test_net_living_costs_can_bind_affordability_and_combined_limit():
    loan = Mortgage(200_000, 20_000, 0, 120)
    result = assess_affordability(loan, 72_000, 500, 35,
                                  net_annual_income=48_000, monthly_living_expenses=2_500)
    assert result.payment_budget == 1_000
    assert result.net_cash_remaining == -500
    assert result.payment_headroom == -500
    limits = borrowing_limits(loan, 72_000, 90, 4, result)
    assert limits.ltv == 180_000
    assert limits.lti == 288_000
    assert limits.binding == ("Repayment affordability", pytest.approx(120_000))


def test_combined_limit_can_bind_on_ltv_or_lti_and_omit_buy_to_let_lti():
    loan = Mortgage(300_000, 60_000, 0, 360)
    result = assess_affordability(loan, 40_000, 0, 100,
                                  net_annual_income=36_000, monthly_living_expenses=1_000)
    assert borrowing_limits(loan, 40_000, 90, 4, result).binding == ("Loan-to-income", 160_000)
    buy_to_let = borrowing_limits(loan, 40_000, 70, None, result)
    assert buy_to_let.lti is None
    assert buy_to_let.binding == ("Loan-to-value", 210_000)


def test_net_income_validation_and_zero_budget():
    loan = Mortgage(200_000, 20_000, 3, 360)
    with pytest.raises(ValueError, match="Net annual income"):
        assess_affordability(loan, 60_000, 0, 35, net_annual_income=60_001)
    with pytest.raises(ValueError, match="Net annual income"):
        assess_affordability(loan, 60_000, 0, 35, monthly_living_expenses=100)
    result = assess_affordability(loan, 60_000, 50, 35, net_annual_income=0)
    assert result.payment_budget == 0
    assert result.budget_loan == 0
    assert result.net_cash_remaining < 0
