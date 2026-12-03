"""Editable reference assumptions for standard Irish purchase mortgages."""

MORTGAGE_MEASURES_URL = (
    "https://www.centralbank.ie/financial-system/financial-stability/"
    "macro-prudential-policy/mortgage-measures"
)

# (maximum LTV %, maximum gross income multiple). None means no LTI reference.
BUYER_PROFILES = {
    "First-time buyer": (90.0, 4.0),
    "Second / subsequent buyer": (90.0, 3.5),
    "Buy-to-let buyer": (70.0, None),
}

# Illustrative planning preference. Lenders perform their own assessments.
DEFAULT_DEBT_SERVICE_LIMIT = 35.0

STAMP_DUTY_RATES_URL = "https://www.revenue.ie/en/property/stamp-duty/residential-property/rates.aspx"
VAT_EXCLUSIVE_URL = (
    "https://www.revenue.ie/en/property/stamp-duty/consideration/vat-exclusive-consideration.aspx"
)

# Standard residential purchase bands effective 2 October 2024.
# Each pair contains the upper band limit and the marginal percentage.
STAMP_DUTY_BANDS = ((1_000_000, 1.0), (1_500_000, 2.0), (None, 6.0))
