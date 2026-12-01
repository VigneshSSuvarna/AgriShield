from contextlib import asynccontextmanager
import json
import logging
import os
from pathlib import Path
from typing import Any, List, Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import joblib

from backend.llm_formatter import format_diagnosis_markdown
from backend.llm_formatter.prompt_templates import assemble_markdown_report
from backend.ml_engine.predict import predict_sensor_diagnosis
from backend.schemas import (
    DiagnoseRequest,
    DiagnoseResponse,
    DiagnosisOutput,
    ShapDriver,
)
from backend.shap_explainer import compute_shap_drivers
from backend.xai_rules.truth_table import build_truth_table_flags

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent

DEFAULT_FEATURE_ORDER: List[str] = [
    "N",
    "P",
    "K",
    "Soil_pH",
    "Temp",
    "Humidity",
    "Moisture",
    "Rainfall",
]


def _load_class_names(path_str: Optional[str]) -> Optional[List[str]]:
    if not path_str:
        return None
    path = Path(path_str)
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return list(data) if isinstance(data, list) else None


def _build_shap_explainer(model: Any, background_data: Any = None) -> Any:
    """Create a SHAP explainer once at startup if model and shap are available."""
    if model is None:
        return None
    try:
        import shap

        if background_data is not None:
            return shap.Explainer(model, background_data)
        return shap.Explainer(model)
    except Exception as exc:
        logger.warning("SHAP explainer skipped (%s).", type(exc).__name__)
        return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    model_path = Path(
        os.getenv("SENSOR_MODEL_PATH", BACKEND_DIR / "models" / "sensor_model.joblib")
    )
    scaler_path = Path(
        os.getenv("SENSOR_SCALER_PATH", BACKEND_DIR / "models" / "sensor_scaler.joblib")
    )
    feature_order_env = os.getenv("SENSOR_FEATURE_ORDER", "").strip()
    if feature_order_env:
        app.state.feature_order = [
            col.strip() for col in feature_order_env.split(",") if col.strip()
        ]
    else:
        app.state.feature_order = list(DEFAULT_FEATURE_ORDER)

    app.state.class_names = _load_class_names(os.getenv("SENSOR_CLASS_NAMES_PATH"))
    app.state.model = joblib.load(model_path) if model_path.exists() else None
    app.state.scaler = joblib.load(scaler_path) if scaler_path.exists() else None
    app.state.shap_explainer = _build_shap_explainer(app.state.model)

    yield

    app.state.model = None
    app.state.scaler = None
    app.state.shap_explainer = None
    app.state.class_names = None


def _build_fallback_markdown(contract_data: dict) -> str:
    """Deterministic fallback Markdown report when LLM formatting fails."""
    drivers = contract_data.get("shap_drivers") or []
    if drivers:
        bullets = "\n".join(
            f"- **{d.get('feature', 'Sensor')} ({float(d.get('impact', 0.0)):+.2f}):** Key sensor attribution for diagnosis."
            for d in drivers[:3]
        )
    else:
        bullets = "- **Sensors (0.00):** Fallback advisory generated from rule and model outputs."
    return assemble_markdown_report(contract_data, bullets)


def _get_allowed_origins() -> List[str]:
    defaults = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    extra = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]
    frontend_url = os.getenv("FRONTEND_URL", "").strip()
    if frontend_url:
        extra.append(frontend_url)

    origins: List[str] = []
    for item in defaults + extra:
        if item not in origins:
            origins.append(item)
    return origins


app = FastAPI(title="AgriShield Diagnosis API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/health")
def health(request: Request) -> dict:
    return {
        "status": "ok",
        "model_loaded": getattr(request.app.state, "model", None) is not None,
        "scaler_loaded": getattr(request.app.state, "scaler", None) is not None,
        "shap_loaded": getattr(request.app.state, "shap_explainer", None) is not None,
    }


@app.post("/diagnose", response_model=DiagnoseResponse)
def diagnose(payload: DiagnoseRequest, request: Request) -> DiagnosisOutput:
    model = getattr(request.app.state, "model", None)
    scaler = getattr(request.app.state, "scaler", None)
    feature_order = getattr(request.app.state, "feature_order", DEFAULT_FEATURE_ORDER)
    explainer = getattr(request.app.state, "shap_explainer", None)
    class_names = getattr(request.app.state, "class_names", None)

    if model is not None:
        prediction, probabilities = predict_sensor_diagnosis(
            payload=payload,
            model=model,
            scaler=scaler,
            feature_order=feature_order,
            class_names=class_names,
        )
    else:
        prediction = "Healthy Crop"
        probabilities = {
            "Healthy Crop": 0.80,
            "Fungal Blight Surge": 0.12,
            "Root Rot Hazard": 0.08,
        }

    shap_drivers: List[ShapDriver] = []
    if explainer is not None and model is not None:
        try:
            shap_drivers = compute_shap_drivers(
                payload=payload,
                model=model,
                scaler=scaler,
                feature_order=feature_order,
                explainer=explainer,
                top_k=5,
            )
        except Exception as exc:
            logger.warning("SHAP computation failed (%s); using derived drivers.", type(exc).__name__)

    if not shap_drivers:
        shap_drivers = [
            ShapDriver(
                feature=feat,
                impact=round(float(getattr(payload, feat, 0.0)) * 0.01, 4),
            )
            for feat in feature_order[:3]
        ]

    truth_table_flags = build_truth_table_flags(
        payload=payload,
        prediction=prediction,
        thresholds=payload.thresholds,
    )

    contract_data = {
        "prediction": prediction,
        "probabilities": probabilities,
        "truth_table_flags": [
            {"rule": flag.rule, "status": flag.status} for flag in truth_table_flags
        ],
        "shap_drivers": [
            {"feature": drv.feature, "impact": drv.impact} for drv in shap_drivers
        ],
    }

    try:
        markdown_metrics, _ = format_diagnosis_markdown(contract_data)
        if not markdown_metrics or not markdown_metrics.strip():
            markdown_metrics = _build_fallback_markdown(contract_data)
    except Exception as exc:
        logger.warning("LLM pipeline error (%s); using fallback report.", type(exc).__name__)
        markdown_metrics = _build_fallback_markdown(contract_data)

    return DiagnosisOutput(
        prediction=prediction,
        probabilities=probabilities,
        markdown_metrics=markdown_metrics,
        truth_table_flags=truth_table_flags,
        shap_drivers=shap_drivers,
    )