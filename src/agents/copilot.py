import os
from typing import Any, Dict


class TradeAuditCopilot:
    """
    Generates bank-ready UCP 600 discrepancy notices or EU FTA compliance memos
    grounded strictly in deterministic Policy Engine outputs (zero hallucination).
    """

    def __init__(self, model_name: str = "gemini-2.5-flash") -> None:
        self.model_name = model_name
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()

    def draft_compliance_memo(
        self, shipment: Dict[str, Any], audit_result: Dict[str, Any]
    ) -> str:
        if not self.api_key:
            return self._offline_template_memo(shipment, audit_result)

        try:
            from google import genai

            client = genai.Client(api_key=self.api_key)
            prompt = f"""
            You are a Senior Trade Finance & Customs Compliance Officer at an Indian Export Bank.
            Draft a concise, formal banking & customs compliance memo based ONLY on the verified
            deterministic audit result below. Do NOT alter any numbers, dates, or rule outcomes.

            Shipment ID: {audit_result['shipment_id']}
            Policy Version: {audit_result['policy_version']}
            Exporter: {audit_result['exporter']} ({shipment['exporter']['city']})
            Importer: {shipment['importer']['name']} ({shipment['importer']['country']})
            LC Number: {shipment['letter_of_credit']['lc_number']}
            HSN Code: {audit_result['hsn_code']} ({audit_result['product_category']})
            Invoice Amount: ${audit_result['invoice_amount_usd']:,.2f}
            Calculated DVA: {audit_result['calculated_dva_pct']}% (Required: {audit_result['required_dva_pct']}%)
            FTA Eligible: {audit_result['fta_eligible']}
            Estimated Duty Saved: ${audit_result['duty_saved_usd']:,.2f}
            Final Audit Status: {audit_result['audit_status']}
            Discrepancies: {audit_result['discrepancies']}
            HITL Escalation Reasons: {audit_result['hitl_reasons']}

            Format with:
            1. Executive Decision Summary
            2. UCP 600 Documentary Credit Assessment
            3. India-EU FTA Rules of Origin & Duty Impact
            4. Recommended Next Action for Advising Bank / Exporter
            """
            response = client.models.generate_content(
                model=self.model_name,
                contents=prompt,
            )
            return response.text or self._offline_template_memo(shipment, audit_result)
        except Exception:
            return self._offline_template_memo(shipment, audit_result)

    def _offline_template_memo(
        self, shipment: Dict[str, Any], audit_result: Dict[str, Any]
    ) -> str:
        lc = shipment["letter_of_credit"]
        status = audit_result["audit_status"]

        lines = [
            f"### 📋 Trade Compliance & LC Audit Memo — `{audit_result['shipment_id']}`",
            f"**Policy Engine:** `{audit_result['policy_version']}` | **LC Ref:** `{lc['lc_number']}` | **Status:** `{status}`",
            "",
            "#### 1. Financial & Rules of Origin Summary",
            f"- **Exporter:** {audit_result['exporter']} ({shipment['exporter']['city']})",
            f"- **HSN Classification:** `{audit_result['hsn_code']}` — {audit_result['product_category']}",
            f"- **Invoice Value:** `${audit_result['invoice_amount_usd']:,.2f}` (LC Limit: `${lc['lc_amount_usd']:,.2f}`)",
            f"- **Domestic Value Addition (DVA):** `{audit_result['calculated_dva_pct']}%` (Minimum Threshold: `{audit_result['required_dva_pct']}%`)",
            f"- **FTA Preferential Duty Eligibility:** `{'ELIGIBLE (0% Duty)' if audit_result['fta_eligible'] else 'INELIGIBLE (Standard MFN Duty)'}`",
            f"- **Estimated Tariff Savings:** `${audit_result['duty_saved_usd']:,.2f}`",
            "",
            "#### 2. Audit Findings & Action Required",
        ]

        if audit_result["discrepancies"]:
            lines.append("**🚨 UCP 600 / RoO Discrepancies Flagged (Hold Negotiation):**")
            for idx, item in enumerate(audit_result["discrepancies"], start=1):
                lines.append(f"{idx}. {item}")
            lines.append(
                "\n**Action:** Issue formal UCP 600 Art. 16 refusal/discrepancy notice to beneficiary; "
                "request LC amendment or revised commercial invoice before bank negotiation."
            )
        elif audit_result["hitl_reasons"]:
            lines.append("**⚠️ Human-in-the-Loop (HITL) Escalation Triggered:**")
            for idx, item in enumerate(audit_result["hitl_reasons"], start=1):
                lines.append(f"{idx}. {item}")
            lines.append(
                "\n**Action:** Route Bill of Materials (BoM) cost sheet to Senior Trade Compliance Officer "
                "for manual supplier origin verification prior to issuing Certificate of Origin."
            )
        else:
            lines.append(
                "✅ **Clean Presentation:** All UCP 600 documentary terms and India–EU FTA Rules of Origin "
                "thresholds satisfied. Cleared for zero-duty Certificate of Origin issuance and LC settlement."
            )

        return "\n".join(lines)
