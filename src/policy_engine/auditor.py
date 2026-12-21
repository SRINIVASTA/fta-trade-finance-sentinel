from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
import yaml


class TradeComplianceAuditor:
    def __init__(self, rules_path: str = "configs/fta_rules.yaml") -> None:
        self.rules_path = Path(rules_path)
        with open(self.rules_path, "r", encoding="utf-8") as f:
            self.config = yaml.safe_load(f)

        self.policy_version = self.config["policy_metadata"]["version"]
        self.ucp_rules = self.config["ucp_600_tolerances"]
        self.fta_rules = self.config["fta_rules_of_origin"]

    def audit_shipment(self, shipment: Dict[str, Any]) -> Dict[str, Any]:
        lc = shipment["letter_of_credit"]
        inv = shipment["commercial_invoice"]
        bol = shipment["bill_of_lading"]

        discrepancies: List[str] = []
        hitl_reasons: List[str] = []

        # --- 1. UCP 600 Letter of Credit Checks ---
        max_allowed_amount = lc["lc_amount_usd"] * (
            1 + self.ucp_rules["invoice_amount_tolerance_pct"] / 100.0
        )
        if inv["invoice_amount_usd"] > max_allowed_amount:
            diff = inv["invoice_amount_usd"] - lc["lc_amount_usd"]
            discrepancies.append(
                f"UCP 600 Art. 18(b): Invoice amount (${inv['invoice_amount_usd']:,.2f}) "
                f"exceeds LC credit limit (${lc['lc_amount_usd']:,.2f}) by ${diff:,.2f}."
            )

        latest_ship_dt = datetime.strptime(lc["latest_shipment_date"], "%Y-%m-%d")
        on_board_dt = datetime.strptime(bol["on_board_date"], "%Y-%m-%d")
        if on_board_dt > latest_ship_dt:
            late_days = (on_board_dt - latest_ship_dt).days
            discrepancies.append(
                f"UCP 600 Art. 14(c): Late shipment by {late_days} day(s). "
                f"On-board date {bol['on_board_date']} > LC latest date {lc['latest_shipment_date']}."
            )

        if self.ucp_rules["require_exact_port_match"]:
            if lc["port_of_loading"] != bol["port_of_loading"]:
                discrepancies.append(
                    f"Port of Loading mismatch: LC specifies '{lc['port_of_loading']}', "
                    f"BoL states '{bol['port_of_loading']}'."
                )
            if lc["port_of_discharge"] != bol["port_of_discharge"]:
                discrepancies.append(
                    f"Port of Discharge mismatch: LC specifies '{lc['port_of_discharge']}', "
                    f"BoL states '{bol['port_of_discharge']}'."
                )

        # --- 2. India-EU FTA Rules of Origin Checks ---
        hsn_chapter = inv["hsn_code"][:4]
        chapter_rule = self.fta_rules["hsn_chapters"].get(
            hsn_chapter,
            {
                "description": "General Goods",
                "standard_mfn_duty_pct": 10.0,
                "fta_preferential_duty_pct": 0.0,
                "min_dva_pct": self.fta_rules["default_min_dva_pct"],
                "require_ctsh_shift": False,
            },
        )

        fob_val = inv["fob_value_usd"]
        bom_cost = inv["imported_bom_cost_usd"]
        dva_pct = round(((fob_val - bom_cost) / fob_val) * 100.0, 2)
        min_dva_required = chapter_rule["min_dva_pct"]
        buffer_pct = self.fta_rules["hitl_borderline_buffer_pct"]

        fta_eligible = True
        if dva_pct < min_dva_required:
            fta_eligible = False
            discrepancies.append(
                f"FTA RoO Fail (HSN {hsn_chapter}): Calculated DVA is {dva_pct}%, "
                f"below required {min_dva_required}% threshold."
            )
        elif dva_pct <= (min_dva_required + buffer_pct):
            hitl_reasons.append(
                f"Borderline DVA ({dva_pct}% vs {min_dva_required}% threshold, within {buffer_pct}% audit buffer)."
            )

        if chapter_rule["require_ctsh_shift"] and not inv.get("ctsh_tariff_shift_verified", False):
            fta_eligible = False
            discrepancies.append(
                f"FTA RoO Fail (HSN {hsn_chapter}): Change in Tariff Sub-Heading (CTSH) not verified."
            )

        # --- 3. Duty Savings & Final Decision Gate ---
        mfn_duty_usd = round(inv["invoice_amount_usd"] * (chapter_rule["standard_mfn_duty_pct"] / 100.0), 2)
        fta_duty_usd = round(inv["invoice_amount_usd"] * (chapter_rule["fta_preferential_duty_pct"] / 100.0), 2)
        duty_saved_usd = round(mfn_duty_usd - fta_duty_usd, 2) if fta_eligible else 0.0

        if discrepancies:
            status = "REJECTED_DISCREPANCIES"
        elif hitl_reasons:
            status = "ESCALATE_HITL_REVIEW"
        else:
            status = "APPROVED_ZERO_DUTY"

        return {
            "shipment_id": shipment["shipment_id"],
            "policy_version": self.policy_version,
            "exporter": shipment["exporter"]["name"],
            "hsn_code": inv["hsn_code"],
            "product_category": chapter_rule["description"],
            "invoice_amount_usd": inv["invoice_amount_usd"],
            "calculated_dva_pct": dva_pct,
            "required_dva_pct": min_dva_required,
            "fta_eligible": fta_eligible,
            "duty_saved_usd": duty_saved_usd,
            "audit_status": status,
            "discrepancies": discrepancies,
            "hitl_reasons": hitl_reasons,
        }
