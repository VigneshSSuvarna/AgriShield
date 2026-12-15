from datetime import datetime
import math
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TruthTableFlag(BaseModel):
    rule: str
    status: str
    message: Optional[str] = None
    remediation: Optional[Dict[str, Any]] = None


class ShapDriver(BaseModel):
    feature: str
    impact: float


class SensorInput(BaseModel):
    N: float = Field(..., ge=0.0, le=500.0, description="Soil Nitrogen (mg/kg)")
    P: float = Field(..., ge=0.0, le=500.0, description="Soil Phosphorus (mg/kg)")
    K: float = Field(..., ge=0.0, le=500.0, description="Soil Potassium (mg/kg)")
    Soil_pH: float = Field(..., ge=0.0, le=14.0, description="Soil pH level")
    Temp: float = Field(..., ge=-30.0, le=70.0, description="Temperature (°C)")
    Humidity: float = Field(..., ge=0.0, le=100.0, description="Relative humidity (%)")
    Moisture: float = Field(..., ge=0.0, le=100.0, description="Soil moisture (%)")
    Rainfall: float = Field(default=0.0, ge=0.0, le=5000.0, description="Rainfall (mm)")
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

    @field_validator(
        "N", "P", "K", "Soil_pH", "Temp", "Humidity", "Moisture", "Rainfall"
    )
    @classmethod
    def sensor_readings_must_be_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Sensor readings must be finite numbers.")
        return value


DiagnoseRequest = SensorInput
SensorDiagnosisRequest = SensorInput


class DiagnosisOutput(BaseModel):
    counterfactuals: List[Dict[str, Any]] = Field(default_factory=list)
    prediction: str
    probabilities: Dict[str, float]
    markdown_metrics: str
    truth_table_flags: List[TruthTableFlag] = Field(default_factory=list)
    shap_drivers: List[ShapDriver] = Field(default_factory=list)
    shap_available: bool = False
    warnings: List[str] = Field(default_factory=list)


DiagnoseResponse = DiagnosisOutput


class GradCAMResponse(BaseModel):
    prediction: str
    confidence: float = Field(ge=0, le=100)
    heatmap: List[List[float]]
    heatmap_shape: List[int]
    heatmap_nonzero: bool
    execution_time: float = Field(ge=0)


class ImageDiagnosisResponse(BaseModel):
    prediction: str
    confidence: float
    probabilities: Dict[str, float]
    is_low_confidence: bool
    model_version: str
    message: Optional[str] = None
    classification_status: Literal[
        "healthy", "diseased", "unsupported", "uncertain"
    ]

    # Optional Grad-CAM explanation
    gradcam_available: bool = False
    gradcam: Optional[GradCAMResponse] = None
    gradcam_message: Optional[str] = None
    markdown_metrics: str = ""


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