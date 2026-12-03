"""Pure-Python calculations for a monthly repayment mortgage."""

from dataclasses import dataclass
from math import expm1, fsum, isfinite, log1p


def _validate_amount(value: float, label: str, minimum: float, maximum: float) -> None:
    if not isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"{label} must be between {minimum:g} and {maximum:g}.")


@dataclass(frozen=True)
class Mortgage:
    property_value: float
    deposit: float
    annual_rate: float  # Percentage, e.g. 3.75
    term_months: int

    def __post_init__(self) -> None:
        _validate_amount(self.property_value, "Property value", 0.01, 100_000_000)
        _validate_amount(self.deposit, "Deposit", 0, self.property_value)
        if self.principal < 0.01:
            raise ValueError("Deposit must leave at least €0.01 to borrow.")
        _validate_amount(self.annual_rate, "Annual interest rate", 0, 100)
        if type(self.term_months) is not int or not 1 <= self.term_months <= 600:
            raise ValueError("Mortgage term must be between 1 and 600 whole months.")

    @property
    def principal(self) -> float:
        return round(self.property_value - self.deposit, 2)

    @property
    def ltv(self) -> float:
        return self.principal / self.property_value * 100


@dataclass(frozen=True)
class Instalment:
    month: int
    annual_rate: float
    opening_balance: float
    scheduled_payment: float
    overpayment: float
    interest: float
    principal: float
    closing_balance: float

    @property
    def payment(self) -> float:
        return self.scheduled_payment + self.overpayment


@dataclass(frozen=True)
class Projection:
    schedule: tuple[Instalment, ...]
    initial_payment: float

    @property
    def interest(self) -> float:
        return fsum(row.interest for row in self.schedule)

    @property
    def total_paid(self) -> float:
        return fsum(row.payment for row in self.schedule)

    @property
    def months(self) -> int:
        return len(self.schedule)


def monthly_payment(principal: float, annual_rate: float, term_months: int) -> float:
    """Return the level payment using a nominal annual rate and monthly periods."""
    _validate_amount(principal, "Principal", 0, 100_000_000)
    _validate_amount(annual_rate, "Annual interest rate", 0, 100)
    if type(term_months) is not int or not 1 <= term_months <= 600:
        raise ValueError("Mortgage term must be between 1 and 600 whole months.")
    rate = annual_rate / 1200
    if rate == 0:
        return principal / term_months
    # Stable evaluation of 1 - (1 + rate) ** -term_months.
    return principal * (rate / -expm1(-term_months * log1p(rate)))


def project(
    loan: Mortgage,
    *,
    extra_monthly: float = 0,
    rate_increase: float = 0,
    reset_month: int = 1,
) -> Projection:
    """Apply a permanent rate increase in the specified month, before interest accrues.

    Extra payments reduce principal immediately. The payment is re-amortised
    only at a rate reset, using the remaining balance and original maturity.
    """
    _validate_amount(extra_monthly, "Monthly overpayment", 0, 100_000_000)
    _validate_amount(rate_increase, "Rate increase", 0, 100)
    _validate_amount(loan.annual_rate + rate_increase, "Rate after increase", 0, 100)
    if type(reset_month) is not int or not 1 <= reset_month <= loan.term_months:
        raise ValueError("Rate reset month must be within the original mortgage term.")

    balance = loan.principal
    annual_rate = loan.annual_rate
    payment = monthly_payment(balance, annual_rate, loan.term_months)
    initial_payment = payment
    schedule = []
    for month in range(1, loan.term_months + 1):
        if rate_increase and month == reset_month:
            annual_rate += rate_increase
            payment = monthly_payment(balance, annual_rate, loan.term_months - month + 1)
            if month == 1:
                initial_payment = payment

        interest = balance * (annual_rate / 1200)
        amount_due = balance + interest
        # Settle the residual at maturity, including floating-point drift.
        scheduled = amount_due if month == loan.term_months else min(payment, amount_due)
        extra = min(extra_monthly, amount_due - scheduled)
        principal_paid = scheduled + extra - interest
        closing = amount_due - (scheduled + extra)
        if closing < 1e-9:
            scheduled += closing
            principal_paid = balance
            closing = 0.0
        schedule.append(
            Instalment(month, annual_rate, balance, scheduled, extra, interest, principal_paid, closing)
        )
        if closing == 0:
            break
        balance = closing
    return Projection(tuple(schedule), initial_payment)


@dataclass(frozen=True)
class Affordability:
    loan_to_income: float
    monthly_debt: float
    debt_to_income: float
    payment_budget: float
    payment_headroom: float
    budget_loan: float


def assess_affordability(
    loan: Mortgage,
    gross_annual_income: float,
    monthly_commitments: float,
    gross_debt_limit: float,
    rate_increase: float = 0,
) -> Affordability:
    """Screen gross debt service at today's balance, including an optional immediate shock."""
    _validate_amount(gross_annual_income, "Gross annual income", 0.01, 100_000_000)
    _validate_amount(monthly_commitments, "Monthly commitments", 0, 100_000_000)
    _validate_amount(gross_debt_limit, "Debt service limit", 0, 100)
    _validate_amount(rate_increase, "Rate increase", 0, 100)
    _validate_amount(loan.annual_rate + rate_increase, "Rate after increase", 0, 100)
    gross_monthly = gross_annual_income / 12
    debt = monthly_payment(loan.principal, loan.annual_rate + rate_increase, loan.term_months)
    budget = max(0.0, gross_monthly * gross_debt_limit / 100 - monthly_commitments)
    return Affordability(
        loan_to_income=loan.principal / gross_annual_income,
        monthly_debt=debt + monthly_commitments,
        debt_to_income=(debt + monthly_commitments) * 100 / gross_monthly,
        payment_budget=budget,
        payment_headroom=gross_monthly * gross_debt_limit / 100 - monthly_commitments - debt,
        budget_loan=budget / monthly_payment(1, loan.annual_rate + rate_increase, loan.term_months),
    )
