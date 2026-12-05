import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """Each test gets its own cache/log/db dirs; real API keys are never needed by unit tests."""
    from app import config

    config.get_settings.cache_clear()
    s = config.get_settings()
    s.cache_dir = tmp_path / "cache"
    s.log_dir = tmp_path / "logs"
    s.output_dir = tmp_path / "output"
    s.allowed_models = s.allowed_models + ",m,g,fallback-model"  # test doubles
    s.cache_dir.mkdir()
    s.log_dir.mkdir()
    s.database_url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    from app.database import models
    models.get_sessionmaker.cache_clear()
    import app.llm.client as client
    client._cache = None
    yield s
    config.get_settings.cache_clear()
    models.get_sessionmaker.cache_clear()


def raw_ke_standard() -> dict:
    """Synthetic KE-like canonical extraction (structure only; values are synthetic test data)."""
    return {
        "provider": "KE", "layout": "ke_standard", "tariff": "A1-R", "tariff_category": None, "customer_type": "STAR",
        "sanctioned_load": "3", "connected_load": "3", "bill_month": "Apr-26", "reading_date": "03-Apr-26",
        "issue_date": "07-Apr-2026", "due_date": "21st Apr 2026",
        "meter_registers": [{"label": "Energy", "multiplier": None, "previous_reading": "1000", "current_reading": "1150",
                             "units": "150", "mdi": None}],
        "units_consumed": "150",
        "line_items": [
            {"label": "Fixed Charges", "printed_amount": "900.00", "section": "charges", "is_subtotal": False, "suggested_type": "fixed", "units": None, "rate": None, "period": None},
            {"label": "Variable Upto 100 Units", "printed_amount": "1,000.00", "section": "charges", "is_subtotal": False, "suggested_type": "energy", "units": None, "rate": None, "period": None},
            {"label": "Variable Upto 200 Units", "printed_amount": "650.50", "section": "charges", "is_subtotal": False, "suggested_type": "energy", "units": None, "rate": None, "period": None},
            {"label": "Uniform Quarterly Adjustment", "printed_amount": "-50.00", "section": "charges", "is_subtotal": False, "suggested_type": "quarterly_adjustment", "units": None, "rate": None, "period": None},
            {"label": "FCA :Feb-26", "printed_amount": "100.00", "section": "charges", "is_subtotal": False, "suggested_type": "fpa", "units": "80", "rate": "1.25", "period": "Feb-26"},
            {"label": "Electricity Charges", "printed_amount": "2,600.50", "section": "summary", "is_subtotal": True, "suggested_type": "other", "units": None, "rate": None, "period": None},
            {"label": "Electricity Duty", "printed_amount": "30.00", "section": "taxes", "is_subtotal": False, "suggested_type": "electricity_duty", "units": None, "rate": None, "period": None},
            {"label": "Sales Tax u/s 3(1)", "printed_amount": "450.00", "section": "taxes", "is_subtotal": False, "suggested_type": "gst", "units": None, "rate": None, "period": None},
            {"label": "MUCT (KMC)", "printed_amount": "20.00", "section": "taxes", "is_subtotal": False, "suggested_type": "municipal_tax", "units": None, "rate": None, "period": None},
            {"label": "Income Tax", "printed_amount": "0", "section": "taxes", "is_subtotal": False, "suggested_type": "income_tax", "units": None, "rate": None, "period": None},
            {"label": "Taxes and Duties", "printed_amount": "500.00", "section": "summary", "is_subtotal": True, "suggested_type": "other", "units": None, "rate": None, "period": None},
            {"label": "Late Payment Surcharge (10%)", "printed_amount": "310.05", "section": "dues_and_payable", "is_subtotal": False, "suggested_type": "other", "units": None, "rate": None, "period": None},
        ],
        "total_charges": "2,600.50", "net_charges": None, "total_taxes": "500.00", "current_bill": "3,100.50",
        "arrears": "Rs. -0.50", "payable_within_due_date": "3,100",
        "late_payment": [{"label": "5% LPS", "deadline": "22-Apr - 24-Apr", "surcharge": "155.03", "payable": "3,255"},
                         {"label": "10% LPS", "deadline": "After 24-Apr", "surcharge": "310.05", "payable": "3,411"}],
        "fpa": [{"label": "FCA :Feb-26", "period": "Feb-26", "amount": "100.00", "units": "80", "rate": "1.25", "where": "Bill Calculation"}],
        "net_metering_evidence": [],
        "usage_history": [{"month": f"{y}-{m:02d}", "printed_month": None, "units": str(u), "is_current_month": False}
                          for (y, m), u in zip([(2025, k) for k in range(4, 13)] + [(2026, k) for k in range(1, 5)],
                                               [140, 138, 200, 240, 203, 176, 173, 187, 124, 96, 88, 115, 150])],
        "payment_history": [{"month": "2026-03", "billed_amount": "2,577.31", "payment": "2577.00", "pay_date": "16-Mar-26"},
                            {"month": "2026-02", "billed_amount": "2,782.51", "payment": "2783.00", "pay_date": "19-Feb-26"},
                            {"month": "2026-01", "billed_amount": "2,780.55", "payment": "2780.00", "pay_date": "15-Jan-26"}],
        "other_facts": [], "uncertain_fields": [],
    }
