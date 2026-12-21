import json
from pathlib import Path

import pytest

from data.generate_synthetic_trade_data import generate_data
from src.policy_engine.auditor import TradeComplianceAuditor
from src.storage.db import LocalAuditStore


@pytest.fixture(scope="module")
def setup_data() -> Path:
    invoice_dir = Path("data/synthetic_invoices")
    if not invoice_dir.exists() or not list(invoice_dir.glob("*.json")):
        generate_data()
    return invoice_dir


@pytest.fixture(scope="module")
def auditor() -> TradeComplianceAuditor:
    return TradeComplianceAuditor("configs/fta_rules.yaml")


def test_compliant_smartphone_shipment(setup_data: Path, auditor: TradeComplianceAuditor) -> None:
    shipment = json.loads((setup_data / "EXP-IND-2026-001.json").read_text(encoding="utf-8"))
    result = auditor.audit_shipment(shipment)

    assert result["audit_status"] == "APPROVED_ZERO_DUTY"
    assert result["fta_eligible"] is True
    assert result["calculated_dva_pct"] == 42.0
    assert result["duty_saved_usd"] == 54000.0
    assert len(result["discrepancies"]) == 0


def test_rejected_transformer_shipment(setup_data: Path, auditor: TradeComplianceAuditor) -> None:
    shipment = json.loads((setup_data / "EXP-IND-2026-002.json").read_text(encoding="utf-8"))
    result = auditor.audit_shipment(shipment)

    assert result["audit_status"] == "REJECTED_DISCREPANCIES"
    assert result["fta_eligible"] is False
    assert result["duty_saved_usd"] == 0.0
    # Expects 3 discrepancies: Invoice > LC, Late BoL date, and DVA < 40%
    assert len(result["discrepancies"]) == 3


def test_hitl_borderline_marine_shipment(setup_data: Path, auditor: TradeComplianceAuditor) -> None:
    shipment = json.loads((setup_data / "EXP-IND-2026-003.json").read_text(encoding="utf-8"))
    result = auditor.audit_shipment(shipment)

    assert result["audit_status"] == "ESCALATE_HITL_REVIEW"
    assert result["fta_eligible"] is True
    assert len(result["hitl_reasons"]) == 1


def test_duckdb_audit_persistence(tmp_path: Path, setup_data: Path, auditor: TradeComplianceAuditor) -> None:
    db_file = tmp_path / "test_audit.duckdb"
    store = LocalAuditStore(str(db_file))

    shipment = json.loads((setup_data / "EXP-IND-2026-001.json").read_text(encoding="utf-8"))
    result = auditor.audit_shipment(shipment)
    store.log_audit(result)

    logs = store.fetch_recent_audits(limit=5)
    assert len(logs) == 1
    assert logs[0]["shipment_id"] == "EXP-IND-2026-001"
    assert logs[0]["audit_status"] == "APPROVED_ZERO_DUTY"
