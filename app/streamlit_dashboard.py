import copy
import json
import os
from pathlib import Path
import sys

import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data.generate_synthetic_trade_data import generate_data
from src.agents.copilot import TradeAuditCopilot
from src.ingestion.parser import load_and_validate_packet
from src.policy_engine.auditor import TradeComplianceAuditor
from src.storage.db import LocalAuditStore

st.set_page_config(
    page_title="FTA Trade Finance Sentinel",
    page_icon="🛡️",
    layout="wide",
)

INVOICE_DIR = ROOT_DIR / "data" / "synthetic_invoices"
EXPECTED_FILES = [f"EXP-IND-2026-00{i}.json" for i in range(1, 5)]
if not INVOICE_DIR.exists() or not all((INVOICE_DIR / f).exists() for f in EXPECTED_FILES):
    generate_data()

@st.cache_resource
def get_auditor() -> TradeComplianceAuditor:
    return TradeComplianceAuditor(str(ROOT_DIR / "configs" / "fta_rules.yaml"))

@st.cache_resource
def get_store() -> LocalAuditStore:
    return LocalAuditStore(str(ROOT_DIR / "data" / "trade_audit.duckdb"))

auditor = get_auditor()
store = get_store()

# --- SIDEBAR: API Key Configuration & Admin Controls ---
with st.sidebar:
    st.header("⚙️ Engine & Copilot Settings")

    env_key = os.getenv("GEMINI_API_KEY", "")
    user_api_key = st.text_input(
        "Google Gemini API Key (Optional)",
        value=env_key,
        type="password",
        placeholder="AIzaSy...",
        help="Enter your Gemini API key for live AI-drafted banking memos. Leave blank for deterministic offline mode.",
    )

    if user_api_key.strip():
        os.environ["GEMINI_API_KEY"] = user_api_key.strip()
        st.success("🟢 **AI Copilot Mode:** Gemini 2.5 Flash Active")
    else:
        os.environ.pop("GEMINI_API_KEY", None)
        st.info("🟡 **Offline Mode:** Deterministic Rule Templates Active")

    st.divider()
    st.subheader("🛠️ Demo & Storage Controls")

    if st.button("🔄 Regenerate Synthetic Fixtures", use_container_width=True):
        generate_data()
        st.toast("Synthetic trade packets regenerated!")
        st.rerun()

    if st.button("🗑️ Clear DuckDB Audit History", use_container_width=True):
        store.conn.execute("DELETE FROM compliance_audit_log")
        st.toast("Local DuckDB audit log cleared!")
        st.rerun()

    st.divider()
    st.caption(
        "**Governance Note:** All tariff calculations, DVA %, and UCP 600 tolerances execute "
        "deterministically in Python before any LLM call."
    )

copilot = TradeAuditCopilot()

# --- MAIN WORKSPACE ---
st.title("🛡️ FTA Trade Finance Sentinel")
st.caption(
    f"Policy-as-Code Compliance & UCP 600 Letter of Credit Audit Engine | "
    f"Active Policy: **{auditor.policy_version}** | Storage: **Local DuckDB**"
)

shipment_files = sorted(INVOICE_DIR.glob("*.json"))
shipments = {f.stem: load_and_validate_packet(f) for f in shipment_files}

tab_audit, tab_history = st.tabs(["🔍 Live Shipment Audit & What-If Sandbox", "🗄️ DuckDB Audit Trail"])

with tab_audit:
    col_select, col_sim = st.columns([1, 2])

    with col_select:
        st.subheader("1. Select Export Packet")
        selected_id = st.selectbox(
            "Shipment ID",
            options=list(shipments.keys()),
            format_func=lambda k: f"{k} — {shipments[k]['exporter']['name']}",
        )
        base_shipment = shipments[selected_id]
        lc_info = base_shipment["letter_of_credit"]

        st.markdown("**Trade & Banking Metadata**")
        st.write(f"**Exporter:** {base_shipment['exporter']['name']}")
        st.write(f"**Importer:** {base_shipment['importer']['name']} ({base_shipment['importer']['country']})")
        st.write(f"**LC Reference:** `{lc_info['lc_number']}` ({lc_info['incoterms']})")
        st.write(f"**Issuing Bank:** {lc_info['issuing_bank']}")
        st.write(f"**Advising Bank:** {lc_info['advising_bank']}")
        st.write(f"**Origin / Dest:** {lc_info['port_of_loading']} ➔ {lc_info['port_of_discharge']}")
        st.write(f"**HSN Code:** `{base_shipment['commercial_invoice']['hsn_code']}`")
        st.write(f"**LC Limit:** `${lc_info['lc_amount_usd']:,.2f}`")
        st.write(f"**Latest Ship Date:** `{lc_info['latest_shipment_date']}`")

    with col_sim:
        st.subheader("2. Interactive Policy & LC Sandbox")
        sim_shipment = copy.deepcopy(base_shipment)

        c1, c2, c3 = st.columns(3)
        with c1:
            sim_inv_amount = st.number_input(
                "Invoice Amount (USD)",
                min_value=1000.0,
                value=float(base_shipment["commercial_invoice"]["invoice_amount_usd"]),
                step=5000.0,
            )
        with c2:
            fob_val = float(base_shipment["commercial_invoice"]["fob_value_usd"])
            sim_bom_cost = st.number_input(
                "Imported BOM Cost (USD)",
                min_value=0.0,
                max_value=fob_val,
                value=float(base_shipment["commercial_invoice"]["imported_bom_cost_usd"]),
                step=2500.0,
            )
        with c3:
            sim_on_board = st.text_input(
                "BoL On-Board Date (YYYY-MM-DD)",
                value=base_shipment["bill_of_lading"]["on_board_date"],
            )

        sim_ctsh = st.checkbox(
            "Change in Tariff Sub-Heading (CTSH) Verified",
            value=bool(base_shipment["commercial_invoice"]["ctsh_tariff_shift_verified"]),
        )

        sim_shipment["commercial_invoice"]["invoice_amount_usd"] = sim_inv_amount
        sim_shipment["commercial_invoice"]["imported_bom_cost_usd"] = sim_bom_cost
        sim_shipment["bill_of_lading"]["on_board_date"] = sim_on_board
        sim_shipment["commercial_invoice"]["ctsh_tariff_shift_verified"] = sim_ctsh

        result = auditor.audit_shipment(sim_shipment)

        st.divider()
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Calculated DVA", f"{result['calculated_dva_pct']}%", f"Req: {result['required_dva_pct']}%")
        m2.metric("FTA Duty-Free", "YES (0%)" if result["fta_eligible"] else "NO (MFN)")
        m3.metric("Estimated Duty Saved", f"${result['duty_saved_usd']:,.2f}")
        m4.metric("Decision Gate", result["audit_status"])

        if result["audit_status"] == "APPROVED_ZERO_DUTY":
            st.success(
                f"✅ **APPROVED:** Zero-duty EU FTA eligibility confirmed. "
                f"Estimated tariff savings: **${result['duty_saved_usd']:,.2f}**."
            )
        elif result["audit_status"] == "ESCALATE_HITL_REVIEW":
            st.warning("⚠️ **HUMAN-IN-THE-LOOP (HITL) ESCALATION REQUIRED:**")
            for reason in result["hitl_reasons"]:
                st.write(f"- {reason}")
        else:
            st.error("🚨 **REJECTED — COMPLIANCE / UCP 600 DISCREPANCIES DETECTED:**")
            for err in result["discrepancies"]:
                st.write(f"- {err}")

        btn1, btn2 = st.columns(2)
        with btn1:
            if st.button("💾 Persist Audit Decision to DuckDB", type="primary", use_container_width=True):
                store.log_audit(result)
                st.toast(f"Audit logged for {result['shipment_id']} ({result['audit_status']})")
        with btn2:
            generate_memo = st.button("📝 Generate Bank Compliance Memo", use_container_width=True)

        if generate_memo:
            with st.spinner("Drafting grounded banking & customs compliance memo..."):
                memo_md = copilot.draft_compliance_memo(sim_shipment, result)
            st.markdown("---")
            st.markdown(memo_md)
            st.download_button(
                label="⬇️ Download Compliance Memo (.md)",
                data=memo_md,
                file_name=f"{result['shipment_id']}_compliance_memo.md",
                mime="text/markdown",
            )

with tab_history:
    st.subheader("Immutable Local Compliance Audit Log (DuckDB)")
    records = store.fetch_recent_audits(limit=50)
    if records:
        df = pd.DataFrame(records)
        st.dataframe(df, use_container_width=True)
    else:
        st.info("No audits logged yet. Run a shipment audit and click **Persist Audit Decision to DuckDB**.")
