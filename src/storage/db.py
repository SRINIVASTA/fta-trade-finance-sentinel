from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List
import duckdb


class LocalAuditStore:
    def __init__(self, db_path: str = "data/trade_audit.duckdb") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = duckdb.connect(str(self.db_path))
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS compliance_audit_log (
                audit_timestamp TIMESTAMP,
                shipment_id VARCHAR,
                policy_version VARCHAR,
                exporter VARCHAR,
                hsn_code VARCHAR,
                invoice_amount_usd DOUBLE,
                calculated_dva_pct DOUBLE,
                required_dva_pct DOUBLE,
                fta_eligible BOOLEAN,
                duty_saved_usd DOUBLE,
                audit_status VARCHAR,
                discrepancies_json VARCHAR,
                hitl_reasons_json VARCHAR
            )
        """)

    def log_audit(self, result: Dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO compliance_audit_log VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                datetime.now(timezone.utc),
                result["shipment_id"],
                result["policy_version"],
                result["exporter"],
                result["hsn_code"],
                result["invoice_amount_usd"],
                result["calculated_dva_pct"],
                result["required_dva_pct"],
                result["fta_eligible"],
                result["duty_saved_usd"],
                result["audit_status"],
                json.dumps(result["discrepancies"]),
                json.dumps(result["hitl_reasons"]),
            ],
        )

    def fetch_recent_audits(self, limit: int = 50) -> List[Dict[str, Any]]:
        df = self.conn.execute(
            f"SELECT * FROM compliance_audit_log ORDER BY audit_timestamp DESC LIMIT {limit}"
        ).df()
        return df.to_dict(orient="records")
