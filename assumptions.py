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
