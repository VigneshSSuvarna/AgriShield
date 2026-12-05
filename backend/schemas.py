from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class TruthTableFlag(BaseModel):
    rule: str
    status: str
    message: Optional[str] = None
    remediation: Optional[Dict[str, Any]] = None


class ShapDriver(BaseModel):
    feature: str
    impact: float


class SensorInput(BaseModel):
    N: float = Field(..., ge=0.0, le=500.0)
    P: float = Field(..., ge=0.0, le=500.0)
    K: float = Field(..., ge=0.0, le=500.0)
    Soil_pH: float = Field(..., ge=0.0, le=14.0)
    Temp: float = Field(..., ge=-30.0, le=70.0)
    Humidity: float = Field(..., ge=0.0, le=100.0)
    Moisture: float = Field(..., ge=0.0, le=100.0)
    Rainfall: float = Field(0.0, ge=0.0, le=5000.0)
    water_depletion: Optional[float] = Field(None, ge=0.0, le=1.0)
    planned_actions: List[str] = Field(default_factory=list)
    n_requirement_confirmed: Optional[bool] = None
    p_requirement_confirmed: Optional[bool] = None
    k_requirement_confirmed: Optional[bool] = None
    irrigation_required: Optional[bool] = None
    waterlogging_risk: Optional[bool] = None
    acidity_confirmed: Optional[bool] = None
    alkalinity_confirmed: Optional[bool] = None
    disease_confirmed: Optional[bool] = None
    registered_treatment_available: Optional[bool] = None
    thresholds: Optional[Dict[str, float]] = None


DiagnoseRequest = SensorInput


class DiagnosisOutput(BaseModel):
    prediction: str
    probabilities: Dict[str, float]
    markdown_metrics: str
    truth_table_flags: List[TruthTableFlag] = Field(default_factory=list)
    shap_drivers: List[ShapDriver] = Field(default_factory=list)
    shap_available: bool = False


DiagnoseResponse = DiagnosisOutput


class ImageDiagnosisResponse(BaseModel):
    prediction: str
    confidence: float
    probabilities: Dict[str, float]
    is_low_confidence: bool
    model_version: str
    message: Optional[str] = None


class DiagnosisHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    prediction: str
    probabilities: Dict[str, Any]
    truth_table_flags: List[Dict[str, Any]]
    shap_drivers: List[Dict[str, Any]]
    markdown_report: str
    input_payload: Optional[Dict[str, Any]] = None


class DiagnosisHistoryResponse(BaseModel):
    items: List[DiagnosisHistoryItem]
    total: int