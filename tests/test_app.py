from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_dashboard_renders_all_views_and_exports():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    assert not app.exception
    assert not app.error
    assert [tab.label for tab in app.tabs] == [
        "Overview", "Compare", "Stress test", "Affordability", "Purchase costs",
    ]
    assert len(app.get("plotly_chart")) == 4
    assert len(app.get("download_button")) == 2
    assert len(app.dataframe[0].value) == 360
    assert list(app.dataframe[1].value) == ["Measure", "Base mortgage", "Option A", "Option B"]


def test_invalid_deposit_recovers_after_correction():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    app.number_input(key="base_deposit").set_value(425_000.0).run()
    assert "leave at least" in app.error[0].value
    assert not app.exception
    app.number_input(key="base_deposit").set_value(50_000.0).run()
    assert not app.error
    assert not app.exception
    assert app.dataframe[0].value.iloc[0]["Opening balance (€)"] == 375_000


def test_comparison_edits_and_buyer_selection():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    app.number_input(key="option_a_rate").set_value(0.0).run()
    assert app.dataframe[1].value.loc[4, "Option A"] == "€0.00"
    app.selectbox[0].select("Buy-to-let buyer").run()
    assert not app.exception
    assert "Loan-to-income" not in app.dataframe[-1].value["Measure"].tolist()
    app.number_input(key="income").set_value(0.0).run()
    assert "above €0" in app.info[0].value


def test_fixed_rate_expiry_milestones_and_validation():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    app.toggle(key="enable_fixed").set_value(True).run()
    assert not app.error
    milestones = app.dataframe[2].value
    assert milestones["Month"].tolist() == [1, 25]
    assert milestones["Annual rate"].tolist() == ["3.75%", "5.25%"]
    app.number_input(key="reset_month").set_value(24).run()
    assert "after the fixed period" in app.error[0].value


def test_affordability_reacts_to_living_costs():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    app.number_input(key="living_costs").set_value(6_500.0).run()
    assert not app.exception
    assert any("exceeds this estimate" in warning.value for warning in app.warning)


def test_purchase_costs_validates_vat():
    app = AppTest.from_file(str(APP), default_timeout=15).run()
    app.number_input(key="purchase_vat").set_value(425_000.0).run()
    assert "VAT amount must be below" in app.error[0].value
    app.number_input(key="purchase_vat").set_value(50_000.0).run()
    assert not app.error
