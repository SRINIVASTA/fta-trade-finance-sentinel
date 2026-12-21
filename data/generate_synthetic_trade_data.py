import csv
import json
from pathlib import Path

def generate_data() -> None:
    base_dir = Path(__file__).resolve().parent
    tariff_dir = base_dir / "tariff_schedules"
    invoice_dir = base_dir / "synthetic_invoices"

    tariff_dir.mkdir(parents=True, exist_ok=True)
    invoice_dir.mkdir(parents=True, exist_ok=True)

    # 1. Generate India-EU FTA Tariff Schedule CSV
    tariffs = [
        ["hsn_code", "product_category", "mfn_duty_pct", "fta_duty_pct", "min_dva_pct", "origin_rule"],
        ["851713", "Smartphones (5G Handsets)", 12.0, 0.0, 35.0, "CTSH + 35% DVA"],
        ["850423", "High-Voltage Grid Transformers", 8.5, 0.0, 40.0, "CTSH + 40% DVA"],
        ["030617", "Frozen Vannamei Shrimp (IQF)", 10.5, 0.0, 85.0, "Wholly Obtained / 85% DVA"],
        ["610910", "Organic Cotton T-Shirts", 12.0, 0.0, 30.0, "Double Transformation + 30% DVA"],
    ]

    tariff_file = tariff_dir / "india_eu_fta_tariffs_2026.csv"
    with open(tariff_file, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows(tariffs)

    # 2. Generate 4 Realistic Export Trade Finance Packets (Covering all 4 HSN rules)
    shipments = [
        {
            "shipment_id": "EXP-IND-2026-001",
            "scenario_tag": "COMPLIANT_ZERO_DUTY",
            "exporter": {
                "name": "Deccan Volt Electronics Pvt Ltd",
                "city": "Sri City / Chennai, India",
                "iec_code": "0419088211"
            },
            "importer": {
                "name": "Nordic Telecom Distribution GmbH",
                "country": "Germany (EU)"
            },
            "letter_of_credit": {
                "lc_number": "LC-DE-994012",
                "issuing_bank": "Deutsche Handelsbank AG",
                "advising_bank": "State Bank of India - Overseas Branch",
                "lc_amount_usd": 450000.00,
                "latest_shipment_date": "2026-12-15",
                "port_of_loading": "INMAA (Chennai Port)",
                "port_of_discharge": "DEHAM (Hamburg Port)",
                "incoterms": "CIF Hamburg"
            },
            "commercial_invoice": {
                "invoice_number": "INV-2026-8841",
                "invoice_date": "2026-12-10",
                "hsn_code": "851713",
                "description": "5G Smartphones - Model DV-X1 (1,500 Units)",
                "invoice_amount_usd": 450000.00,
                "fob_value_usd": 432000.00,
                "imported_bom_cost_usd": 250560.00,  # 42.0% DVA -> Passes 35% threshold
                "ctsh_tariff_shift_verified": True
            },
            "bill_of_lading": {
                "bl_number": "MAEU99283711",
                "on_board_date": "2026-12-12",
                "port_of_loading": "INMAA (Chennai Port)",
                "port_of_discharge": "DEHAM (Hamburg Port)"
            }
        },
        {
            "shipment_id": "EXP-IND-2026-002",
            "scenario_tag": "LC_DISCREPANCY_AND_DVA_FAIL",
            "exporter": {
                "name": "Vizag PowerGrid Equipments Ltd",
                "city": "Visakhapatnam, Andhra Pradesh, India",
                "iec_code": "0918044312"
            },
            "importer": {
                "name": "Benelux Renewables NV",
                "country": "Netherlands (EU)"
            },
            "letter_of_credit": {
                "lc_number": "LC-NL-773190",
                "issuing_bank": "ING Commercial Banking",
                "advising_bank": "ICICI Bank Trade Finance Vizag",
                "lc_amount_usd": 620000.00,
                "latest_shipment_date": "2026-12-05",
                "port_of_loading": "INVTZ (Visakhapatnam Port)",
                "port_of_discharge": "NLRTM (Rotterdam Port)",
                "incoterms": "FOB Visakhapatnam"
            },
            "commercial_invoice": {
                "invoice_number": "INV-VZG-2026-309",
                "invoice_date": "2026-12-07",
                "hsn_code": "850423",
                "description": "33kV Step-Up Substation Transformers (4 Units)",
                "invoice_amount_usd": 635000.00,        # Discrepancy 1: Exceeds LC amount by $15,000
                "fob_value_usd": 635000.00,
                "imported_bom_cost_usd": 419100.00,     # 34.0% DVA -> Fails 40% threshold for HSN 8504
                "ctsh_tariff_shift_verified": True
            },
            "bill_of_lading": {
                "bl_number": "MSCU44109283",
                "on_board_date": "2026-12-09",          # Discrepancy 2: Late shipment (after Dec 05)
                "port_of_loading": "INVTZ (Visakhapatnam Port)",
                "port_of_discharge": "NLRTM (Rotterdam Port)"
            }
        },
        {
            "shipment_id": "EXP-IND-2026-003",
            "scenario_tag": "HITL_ESCALATION_BORDERLINE_DVA",
            "exporter": {
                "name": "Coastal Andhra Marine Exports",
                "city": "Visakhapatnam, Andhra Pradesh, India",
                "iec_code": "0915022981"
            },
            "importer": {
                "name": "Iberia Seafood Logistics SL",
                "country": "Spain (EU)"
            },
            "letter_of_credit": {
                "lc_number": "LC-ES-551029",
                "issuing_bank": "Banco Santander Trade",
                "advising_bank": "HDFC Bank Visakhapatnam",
                "lc_amount_usd": 180000.00,
                "latest_shipment_date": "2026-12-20",
                "port_of_loading": "INVTZ (Visakhapatnam Port)",
                "port_of_discharge": "ESVGO (Vigo Port)",
                "incoterms": "CIF Vigo"
            },
            "commercial_invoice": {
                "invoice_number": "INV-CAM-2026-112",
                "invoice_date": "2026-12-14",
                "hsn_code": "030617",
                "description": "IQF Peeled Deveined Vannamei Shrimp (20 MT)",
                "invoice_amount_usd": 180000.00,
                "fob_value_usd": 171000.00,
                "imported_bom_cost_usd": 24795.00,      # 85.5% DVA -> Within 2% HITL buffer of 85% rule
                "ctsh_tariff_shift_verified": True
            },
            "bill_of_lading": {
                "bl_number": "CMDU88371920",
                "on_board_date": "2026-12-16",
                "port_of_loading": "INVTZ (Visakhapatnam Port)",
                "port_of_discharge": "ESVGO (Vigo Port)"
            }
        },
        {
            "shipment_id": "EXP-IND-2026-004",
            "scenario_tag": "PORT_MISMATCH_APPAREL_FTA",
            "exporter": {
                "name": "Tirupur GreenWeave Apparels Ltd",
                "city": "Tirupur, Tamil Nadu, India",
                "iec_code": "3214099812"
            },
            "importer": {
                "name": "Atelier Mode France SAS",
                "country": "France (EU)"
            },
            "letter_of_credit": {
                "lc_number": "LC-FR-302918",
                "issuing_bank": "BNP Paribas Trade Finance",
                "advising_bank": "Axis Bank Tirupur",
                "lc_amount_usd": 220000.00,
                "latest_shipment_date": "2026-12-22",
                "port_of_loading": "INTUT (Tuticorin Port)",
                "port_of_discharge": "FRLEH (Le Havre Port)",
                "incoterms": "FOB Tuticorin"
            },
            "commercial_invoice": {
                "invoice_number": "INV-TGW-2026-504",
                "invoice_date": "2026-12-15",
                "hsn_code": "610910",
                "description": "Organic Combed Cotton Knit T-Shirts (25,000 Pcs)",
                "invoice_amount_usd": 220000.00,
                "fob_value_usd": 220000.00,
                "imported_bom_cost_usd": 55000.00,      # 75.0% DVA -> Easily passes 30% rule
                "ctsh_tariff_shift_verified": True
            },
            "bill_of_lading": {
                "bl_number": "HLCU77482910",
                "on_board_date": "2026-12-18",
                "port_of_loading": "INMAA (Chennai Port)",  # Discrepancy: Shipped from Chennai instead of LC's Tuticorin
                "port_of_discharge": "FRLEH (Le Havre Port)"
            }
        }
    ]

    for item in shipments:
        file_path = invoice_dir / f"{item['shipment_id']}.json"
        with open(file_path, mode="w", encoding="utf-8") as f:
            json.dump(item, f, indent=2)

    print(f"Generated tariff schedule at: {tariff_file}")
    print(f"Generated {len(shipments)} synthetic trade packets in: {invoice_dir}")

if __name__ == "__main__":
    generate_data()
