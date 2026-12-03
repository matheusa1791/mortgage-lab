import pytest

from purchase_costs import estimate_stamp_duty


@pytest.mark.parametrize(("consideration", "duty"), [
    (0, 0), (425_000, 4_250), (1_000_000, 10_000), (1_250_000, 15_000),
    (1_500_000, 20_000), (2_000_000, 50_000), (352_422.90, 3_524.23),
])
def test_standard_residential_stamp_duty_bands(consideration, duty):
    assert estimate_stamp_duty(consideration) == duty


def test_stamp_duty_bands_are_editable_and_validate_bounds():
    assert estimate_stamp_duty(50_000, ((None, 2.5),)) == 1_250
    with pytest.raises(ValueError):
        estimate_stamp_duty(-1)
    with pytest.raises(ValueError):
        estimate_stamp_duty(50_000, ((40_000, 1), (20_000, 2), (None, 3)))
