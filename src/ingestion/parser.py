import json
from pathlib import Path
from typing import Any, Dict, Union
from pydantic import BaseModel, Field, field_validator


class ExporterInfo(BaseModel):
    name: str
    city: str
    iec_code: str = Field(..., min_length=10, max_length=10, description="10-digit DGFT IEC Code")


class ImporterInfo(BaseModel):
    name: str
    country: str


class LetterOfCredit(BaseModel):
    lc_number: str
    issuing_bank: str
    advising_bank: str
    lc_amount_usd: float = Field(..., gt=0)
    latest_shipment_date: str
    port_of_loading: str
    port_of_discharge: str
    incoterms: str


class CommercialInvoice(BaseModel):
    invoice_number: str
    invoice_date: str
    hsn_code: str = Field(..., min_length=4, max_length=8)
    description: str
    invoice_amount_usd: float = Field(..., gt=0)
    fob_value_usd: float = Field(..., gt=0)
    imported_bom_cost_usd: float = Field(..., ge=0)
    ctsh_tariff_shift_verified: bool = False

    @field_validator("imported_bom_cost_usd")
    @classmethod
    def validate_bom_not_exceeding_fob(cls, v: float, info: Any) -> float:
        fob = info.data.get("fob_value_usd")
        if fob is not None and v > fob:
            raise ValueError("Imported BOM cost cannot exceed FOB value.")
        return v


class BillOfLading(BaseModel):
    bl_number: str
    on_board_date: str
    port_of_loading: str
    port_of_discharge: str


class TradePacket(BaseModel):
    shipment_id: str
    scenario_tag: str = "LIVE_SUBMISSION"
    exporter: ExporterInfo
    importer: ImporterInfo
    letter_of_credit: LetterOfCredit
    commercial_invoice: CommercialInvoice
    bill_of_lading: BillOfLading


def load_and_validate_packet(source: Union[str, Path, Dict[str, Any]]) -> Dict[str, Any]:
    """Validates raw JSON file or dictionary against enterprise Pydantic v2 contracts."""
    if isinstance(source, (str, Path)):
        raw_data = json.loads(Path(source).read_text(encoding="utf-8"))
    else:
        raw_data = source

    validated = TradePacket(**raw_data)
    return validated.model_dump()
