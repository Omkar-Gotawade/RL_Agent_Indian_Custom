"""Pydantic models for the CBIC Customs Inspection RL Environment."""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class AnomalyType(str, Enum):
    WEIGHT_VOLUME_MISMATCH = "weight_volume_mismatch"
    SEVERE_UNDERVALUATION = "severe_undervaluation"
    SUSPICIOUS_ROUTING = "suspicious_routing"
    NEW_IEC_HIGH_VALUE = "new_iec_high_value"
    HIGH_RISK_ORIGIN = "high_risk_origin"
    UNDISCLOSED_RELATED_PARTY = "undisclosed_related_party"
    REPEAT_VIOLATOR = "repeat_violator"
    HS_CODE_RISK = "hs_code_risk"


class InspectionChannel(str, Enum):
    GREEN = "GREEN"
    ORANGE = "ORANGE"
    RED = "RED"


# ---------------------------------------------------------------------------
# Severity weights for weighted scoring
# ---------------------------------------------------------------------------

ANOMALY_SEVERITY: Dict[AnomalyType, float] = {
    AnomalyType.REPEAT_VIOLATOR: 1.5,
    AnomalyType.HIGH_RISK_ORIGIN: 1.4,
    AnomalyType.WEIGHT_VOLUME_MISMATCH: 1.3,
    AnomalyType.SEVERE_UNDERVALUATION: 1.3,
    AnomalyType.NEW_IEC_HIGH_VALUE: 1.2,
    AnomalyType.SUSPICIOUS_ROUTING: 1.2,
    AnomalyType.UNDISCLOSED_RELATED_PARTY: 1.1,
    AnomalyType.HS_CODE_RISK: 1.0,
}


# ---------------------------------------------------------------------------
# Core data models
# ---------------------------------------------------------------------------

class CargoManifest(BaseModel):
    """Bill of Entry / Cargo Manifest presented to the customs agent."""

    boe_number: str = Field(..., description="Bill of Entry number")
    importer_name: str = Field(..., description="Name of the importer")
    iec_code: str = Field(..., description="Importer-Exporter Code")
    iec_age_months: int = Field(..., description="Age of IEC in months")
    country_of_origin: str = Field(..., description="Country of origin of goods")
    commodity: str = Field(..., description="Description of the commodity")
    hs_code: str = Field(..., description="Harmonised System code")
    declared_weight_kg: float = Field(..., description="Declared weight in kg")
    declared_value_inr: float = Field(..., description="Declared value in INR")
    market_value_inr: Optional[float] = Field(None, description="Estimated market value in INR")
    previous_violations: int = Field(0, description="Number of past violations by importer")
    related_party: bool = Field(False, description="Whether transaction involves a related party")
    related_party_disclosed: bool = Field(False, description="Whether related-party relation was disclosed")
    routing_countries: List[str] = Field(default_factory=list, description="Countries in shipment route")
    port_of_entry: str = Field("JNPT", description="Indian port of entry")
    exporter_name: Optional[str] = Field(None, description="Name of the exporter")
    container_count: Optional[int] = Field(None, description="Number of containers")
    volume_cbm: Optional[float] = Field(None, description="Volume in cubic metres")
    invoice_number: Optional[str] = Field(None, description="Commercial invoice number")

    model_config = {"populate_by_name": True}


class CaseMetadata(BaseModel):
    """Ground-truth metadata for a case (hidden from agent, used for grading)."""

    case_id: str
    difficulty: str  # clean | easy | medium | hard
    true_anomalies: List[AnomalyType] = Field(default_factory=list)
    correct_channel: InspectionChannel
    duty_gap_inr: Optional[float] = Field(None, description="Estimated duty gap in INR")
    explanation: Optional[str] = Field(None, description="Human-readable ground-truth explanation")


# ---------------------------------------------------------------------------
# API response models
# ---------------------------------------------------------------------------

class ResetResponse(BaseModel):
    """Returned by POST /reset."""

    task_name: str
    manifest: CargoManifest
    env_name: str = "india-customs-inspection"
    case_id: str
    step: int = 0
    done: bool = False


class StepResponse(BaseModel):
    """Returned by POST /step."""

    step: int
    action: str
    reward: float
    done: bool
    feedback: str
    details: Dict[str, Any] = Field(default_factory=dict)
    cumulative_reward: float


class EnvironmentState(BaseModel):
    """Returned by GET /state."""

    episode: int
    step: int
    done: bool
    cumulative_reward: float
    task_name: Optional[str]
    manifest: Optional[CargoManifest]
