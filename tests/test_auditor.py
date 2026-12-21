import json
from pathlib import Path

import pytest

from data.generate_synthetic_trade_data import generate_data
from src.ingestion.parser import load_and_validate_packet
from src.policy_engine.auditor import TradeComplianceAuditor
from src.storage.db import LocalAuditStore

@pytest.fixture(scope="module")
def setup_data() -> Path:
    invoice_dir = Path("data/synthetic_invoices")
    expected_files = [
        "EXP-IND-2026-001.json",
        "EXP-IND-2026-002.json",
        "EXP-IND-2026-003.json",
        "EXP-IND-2026-004.json",
    ]
    if not invoice_dir.exists() or not all((invoice_dir / f).exists() for f in expected_files):
        generate_data()
    return invoice_dir

@pytest.fixture(scope="module")
def auditor() -> TradeComplianceAuditor:
    return TradeComplianceAuditor("configs/fta_rules.yaml")

def test_compliant_smartphone_shipment(setup_data: Path, auditor: TradeComplianceAuditor) -> None:
    shipment = load_and_validate_packet(setup_data / "EXP-IND-2026-001.json")
    result = auditor.audit_shipment(shipment)

    assert result["audit_status"] == "APPROVED_ZERO_DUTY"
    assert result["fta_eligible"] is True
    assert result["calculated_dva_pct"] == 42.0
    assert result["duty_saved_usd"] == 54000.0
    assert len(result["discrepancies"]) == 0

def test_rejected_transformer_shipment(setup_data: Path, auditor: TradeComplianceAuditor) -> None:
    shipment = load_and_validate_packet(setup_data / "EXP-IND-2026-002.json")
    result = auditor.audit_shipment(shipment)

    assert result["audit_status"] == "REJECTED_DISCREPANCIES"
    assert result["fta_eligible"] is False
    assert result["duty_saved_usd"] == 0.0
    # Expects 3 discrepancies: Invoice > LC, Late BoL date, and DVA < 40%
    assert len(result["discrepancies"]) == 3

def test_hitl_borderline_marine_shipment(setup_data: Path, auditor: TradeComplianceAuditor) -> None:
    shipment = load_and_validate_packet(setup_data / "EXP-IND-2026-003.json")
    result = auditor.audit_shipment(shipment)

    assert result["audit_status"] == "ESCALATE_HITL_REVIEW"
    assert result["fta_eligible"] is True
    assert len(result["hitl_reasons"]) == 1

def test_port_mismatch_apparel_shipment(setup_data: Path, auditor: TradeComplianceAuditor) -> None:
    shipment = load_and_validate_packet(setup_data / "EXP-IND-2026-004.json")
    result = auditor.audit_shipment(shipment)

    assert result["audit_status"] == "REJECTED_DISCREPANCIES"
    assert result["fta_eligible"] is True
    assert result["calculated_dva_pct"] == 75.0
    assert len(result["discrepancies"]) == 1
    assert "Port of Loading mismatch" in result["discrepancies"][0]

def test_duckdb_audit_persistence(tmp_path: Path, setup_data: Path, auditor: TradeComplianceAuditor) -> None:
    db_file = tmp_path / "test_audit.duckdb"
    store = LocalAuditStore(str(db_file))

    shipment = load_and_validate_packet(setup_data / "EXP-IND-2026-001.json")
    result = auditor.audit_shipment(shipment)
    store.log_audit(result)

    logs = store.fetch_recent_audits(limit=5)
    assert len(logs) == 1
    assert logs[0]["shipment_id"] == "EXP-IND-2026-001"
    assert logs[0]["audit_status"] == "APPROVED_ZERO_DUTY"
