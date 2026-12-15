from contextlib import asynccontextmanager
import asyncio
import gc
import importlib.util
import io
import json
import logging
import os
from threading import Lock
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
import joblib
import numpy as np
from PIL import Image, UnidentifiedImageError

from backend.db import init_db, list_diagnosis_logs, save_diagnosis_log
from backend.llm_formatter import format_diagnosis_markdown
from backend.xai_rules.counterfactual import generate_actionable_adjustments
from backend.llm_formatter.prompt_templates import assemble_markdown_report
from backend.ml_engine.input_validation import (
    clamp_sensor_features,
    detect_distribution_anomalies,
)
from backend.ml_engine.predict import predict_sensor_diagnosis
from backend.schemas import (
    DiagnoseRequest,
    DiagnoseResponse,
    DiagnosisHistoryItem,
    DiagnosisHistoryResponse,
    DiagnosisOutput,
    ImageDiagnosisResponse,
    ShapDriver,
)
from backend.shap_explainer import compute_shap_drivers
from backend.xai_rules.ensemble_shap import EnsembleSHAP
from backend.xai_rules.truth_table import build_truth_table_flags, DEFAULT_THRESHOLDS

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent

MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG"}
IMAGE_SIZE = (224, 224)
MIN_IMAGE_CONFIDENCE = 0.75
MIN_SATURATED_PIXEL_RATIO = 0.05
SUPPORTED_CROP_PREFIXES = (
    "Corn_(maize)___",
    "Potato___",
    "Tomato___",
)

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

CROP_ENSEMBLE_FEATURE_ORDER: List[str] = [
    "N",
    "P",
    "K",
    "Temp",
    "Humidity",
    "Soil_pH",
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


def _validate_sensor_artifacts(
    model: Any,
    scaler: Any,
    feature_order: List[str],
    class_names: Optional[List[str]],
) -> None:
    expected_features = len(feature_order)

    if scaler is not None and hasattr(scaler, "n_features_in_"):
        n_in = getattr(scaler, "n_features_in_")
        if isinstance(n_in, (int, np.integer)) and int(n_in) != expected_features:
            raise RuntimeError(
                f"Scaler expects {int(n_in)} features, but feature_order has {expected_features}."
            )

    if model is not None and hasattr(model, "n_features_in_"):
        n_in = getattr(model, "n_features_in_")
        if isinstance(n_in, (int, np.integer)) and int(n_in) != expected_features:
            raise RuntimeError(
                f"Sensor model expects {int(n_in)} features, but feature_order has {expected_features}."
            )

    if (
        model is not None
        and class_names is not None
        and hasattr(model, "classes_")
        and not isinstance(model.classes_, type(model))
    ):
        model_classes = list(model.classes_)
        if len(class_names) != len(model_classes):
            raise RuntimeError(
                f"class_names length ({len(class_names)}) does not match model.classes_ ({len(model_classes)})."
            )


def _load_image_model(model_path: Path) -> Any:
    if not model_path.exists():
        return None
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    return ort.InferenceSession(
        str(model_path),
        sess_options=opts,
        providers=["CPUExecutionProvider"],
    )


def _build_shap_explainer(model: Any, background_data: Any = None) -> Any:
    """Create a SHAP explainer once at startup if model and shap are available."""
    if model is None:
        return None
    try:
        import shap

        if background_data is not None:
            return shap.Explainer(model, background_data)
        try:
            return shap.Explainer(model)
        except Exception:
            if hasattr(model, "estimators_") and model.estimators_:
                return shap.TreeExplainer(model.estimators_[0])
            raise
    except Exception as exc:
        logger.warning("SHAP explainer skipped (%s: %s).", type(exc).__name__, exc)
        return None


def _get_or_init_shap_explainer(request: Request) -> Any:
    if os.getenv("ENABLE_SHAP", "true").strip().lower() in {"0", "false", "no"}:
        return None
    explainer = getattr(request.app.state, "shap_explainer", None)
    if explainer is not None:
        return explainer
    model = getattr(request.app.state, "model", None)
    if model is None:
        return None
    is_crop_model = getattr(request.app.state, "prediction_type", "") == "crop_recommendation"
    try:
        if is_crop_model:
            explainer = EnsembleSHAP(background_size=30, model=model)
        else:
            explainer = _build_shap_explainer(model)
        request.app.state.shap_explainer = explainer
        return explainer
    except Exception as exc:
        logger.warning("Lazy SHAP initialization failed (%s: %s).", type(exc).__name__, exc)
        return None


def _get_or_init_image_model(request: Request) -> Any:
    image_model = getattr(request.app.state, "image_model", None)
    if image_model is not None:
        return image_model
    image_model_path = getattr(
        request.app.state,
        "image_model_path",
        Path(
            os.getenv(
                "IMAGE_MODEL_PATH",
                REPO_ROOT / "models" / "best_agri_finetuned.onnx",
            )
        ),
    )
    try:
        loaded = _load_image_model(image_model_path)
        request.app.state.image_model = loaded
        return loaded
    except Exception as exc:
        logger.error("Lazy image model load failed from %s: %s", image_model_path, exc)
        return None


def _preprocess_leaf_image(raw_bytes: bytes) -> np.ndarray:
    """Decode, validate JPG/PNG, and preprocess identically to MobileNetV2 training."""
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image size must be less than 10 MB.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            img_format = (probe.format or "").upper()
            probe.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid or corrupted image file.",
        ) from exc

    if img_format not in ALLOWED_IMAGE_FORMATS:
        raise HTTPException(
            status_code=415,
            detail="Unsupported image format. Please upload a JPG or PNG image.",
        )

    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb_img = img.convert("RGB")
        resized = rgb_img.resize(IMAGE_SIZE, Image.Resampling.BILINEAR)
        arr = np.asarray(resized, dtype=np.float32)

    arr = (arr / 127.5) - 1.0
    return np.expand_dims(arr, axis=0)


def _has_leaf_color_signal(batch: np.ndarray) -> bool:
    rgb = np.clip((batch[0] + 1.0) * 127.5, 0, 255)
    channel_max = np.max(rgb, axis=2)
    channel_min = np.min(rgb, axis=2)
    saturation = np.divide(
        channel_max - channel_min,
        channel_max,
        out=np.zeros_like(channel_max),
        where=channel_max > 0,
    )
    saturated_pixels = (channel_max > 24) & (saturation > 0.12)
    return float(np.mean(saturated_pixels)) >= MIN_SATURATED_PIXEL_RATIO


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.shap_explainer = None
    app.state.image_model = None
    app.state.prediction_type = "diagnosis"

    try:
        init_db()
        app.state.db_ready = True
    except Exception as exc:
        app.state.db_ready = False
        logger.warning(
            "Database initialization skipped (%s: %s).",
            type(exc).__name__,
            exc,
        )

    crop_model_path = (
        REPO_ROOT / "models" / "ensemble" / "crop_recommendation" / "ensemble_model.joblib"
    )
    model_path = Path(
        os.getenv(
            "SENSOR_MODEL_PATH",
            BACKEND_DIR / "models" / "sensor_model.joblib",
        )
    )
    scaler_path = Path(
        os.getenv(
            "SENSOR_SCALER_PATH",
            BACKEND_DIR / "models" / "sensor_scaler.joblib",
        )
    )

    is_crop_model = model_path.resolve() == crop_model_path.resolve()

    feature_order_env = os.getenv("SENSOR_FEATURE_ORDER", "").strip()
    if feature_order_env:
        app.state.feature_order = [
            col.strip() for col in feature_order_env.split(",") if col.strip()
        ]
    elif is_crop_model:
        app.state.feature_order = list(CROP_ENSEMBLE_FEATURE_ORDER)
    else:
        app.state.feature_order = list(DEFAULT_FEATURE_ORDER)

    app.state.class_names = _load_class_names(os.getenv("SENSOR_CLASS_NAMES_PATH"))
    if is_crop_model and app.state.class_names is None:
        app.state.class_names = _load_class_names(
            str(REPO_ROOT / "models" / "ensemble" / "crop_recommendation" / "class_names.json")
        )

    try:
        app.state.model = joblib.load(model_path) if model_path.exists() else None
    except Exception as exc:
        logger.warning(
            "Sensor model failed to load from %s (%s: %s); skipping.",
            model_path,
            type(exc).__name__,
            exc,
        )
        app.state.model = None

    try:
        app.state.scaler = joblib.load(scaler_path) if scaler_path.exists() else None
    except Exception as exc:
        logger.warning(
            "Sensor scaler failed to load from %s (%s: %s); skipping.",
            scaler_path,
            type(exc).__name__,
            exc,
        )
        app.state.scaler = None

    try:
        _validate_sensor_artifacts(
            app.state.model,
            app.state.scaler,
            app.state.feature_order,
            app.state.class_names,
        )
    except Exception as exc:
        logger.warning(
            "Sensor artifact validation failed (%s: %s); disabling sensor model.",
            type(exc).__name__,
            exc,
        )
        app.state.model = None
        app.state.scaler = None
        app.state.shap_explainer = None

    app.state.prediction_type = (
        "crop_recommendation" if (app.state.model is not None and is_crop_model) else "diagnosis"
    )

    image_model_path = Path(
        os.getenv(
            "IMAGE_MODEL_PATH",
            REPO_ROOT / "models" / "best_agri_finetuned.onnx",
        )
    )
    app.state.image_model_path = image_model_path
    image_class_names_path = os.getenv(
        "IMAGE_CLASS_NAMES_PATH",
        str(REPO_ROOT / "models" / "class_names.json"),
    )
    app.state.image_class_names = _load_class_names(image_class_names_path)
    app.state.image_model_version = os.getenv(
        "IMAGE_MODEL_VERSION", image_model_path.name
    )
    app.state.confidence_threshold = float(
        max(
            MIN_IMAGE_CONFIDENCE,
            min(float(os.getenv("IMAGE_CONFIDENCE_THRESHOLD", "0.75")), 1.0),
        )
    )

    gc.collect()

    startup_summary = (
        f"Startup: db={getattr(app.state, 'db_ready', False)} "
        f"image_model_lazy=True "
        f"sensor_model={app.state.model is not None} "
        f"scaler={app.state.scaler is not None} "
        f"shap_lazy=True"
    )
    logger.warning(startup_summary)

    yield

    app.state.model = None
    app.state.scaler = None
    app.state.shap_explainer = None
    app.state.class_names = None
    app.state.image_model = None
    app.state.image_class_names = None
    with _gradcam_lock:
        global _gradcam_service
        _gradcam_service = None
    gc.collect()


def _verify_counterfactual_rule_changes(payload, thresholds, before_flags, adjustments):
    """Check whether each adjustment actually changes the rule result."""
    before = {
        flag.rule.split(":", 1)[0]: flag.status
        for flag in before_flags
    }

    for item in adjustments:
        rule_id = item.get("rule_id")
        feature = item.get("feature")
        target = item.get("target_value")

        item["rule_status_before"] = before.get(rule_id, "UNKNOWN")
        item["rule_status_after"] = "UNKNOWN"
        item["rule_flip_verified"] = False

        if feature not in DEFAULT_FEATURE_ORDER or target is None:
            continue

        try:
            changed = payload.model_copy(
                update={feature: float(target)}
            )
            after_flags = build_truth_table_flags(
                changed, "Unknown", thresholds
            )
            after = {
                flag.rule.split(":", 1)[0]: flag.status
                for flag in after_flags
            }

            item["rule_status_after"] = after.get(
                rule_id, "UNKNOWN"
            )

            # TRUE means a condition is triggered.
            # The safe-direction flip is TRUE -> FALSE.
            item["rule_flip_verified"] = (
                before.get(rule_id) == "TRUE"
                and after.get(rule_id) == "FALSE"
            )

        except (TypeError, ValueError) as exc:
            logger.warning(
                "Rule verification unavailable for %s: %s",
                rule_id, exc
            )

    return adjustments


def _build_fallback_markdown(contract_data: dict) -> str:
    """Generate a deterministic prediction report."""
    prediction = contract_data.get("prediction", "Unknown")
    lines = []
    for driver in contract_data.get("shap_drivers") or []:
        feature = driver.get("feature", "Sensor")
        impact = float(driver.get("impact", 0.0))
        if impact > 0:
            direction = "Positive contribution"
        elif impact < 0:
            direction = "Negative contribution"
        else:
            direction = "Zero contribution"
        lines.append(
            f"- **{feature} ({impact:+.2f}):** "
            f"{direction} to the model score for {prediction}."
        )
    bullets = "\n".join(lines) or "- SHAP feature attribution unavailable."
    return assemble_markdown_report(contract_data, bullets)


def _get_allowed_origins() -> List[str]:
    defaults = [
        "https://agri-shield-black.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    extra = [
        origin.strip().rstrip("/")
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]
    frontend_url = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
    if frontend_url:
        extra.append(frontend_url)

    origins: List[str] = []
    for item in defaults + extra:
        if item and item not in origins:
            origins.append(item)
    return origins


app = FastAPI(title="AgriShield Diagnosis API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_origin_regex=r"^https://([a-zA-Z0-9-]+\.)*vercel\.app$|^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root(request: Request) -> dict:
    return {
        "service": "AgriShield Diagnosis API",
        "status": "ok",
        "db_ready": getattr(request.app.state, "db_ready", False),
    }


@app.api_route("/health", methods=["GET", "HEAD"])
def health(request: Request) -> dict:
    return {
        "status": "ok",
        "db_ready": getattr(request.app.state, "db_ready", False),
        "model_loaded": getattr(request.app.state, "model", None) is not None,
        "scaler_loaded": getattr(request.app.state, "scaler", None) is not None,
        "shap_loaded": getattr(request.app.state, "shap_explainer", None) is not None,
        "image_model_loaded": getattr(request.app.state, "image_model", None) is not None,
    }
_gradcam_lock = Lock()
_gradcam_service = None


def _init_gradcam_service():
    backend_pref = os.getenv("GRADCAM_BACKEND", "auto").strip().lower()
    if backend_pref == "onnx":
        from backend.xai_rules.onnx_gradcam import ONNXGradCAMService

        return ONNXGradCAMService()

    if backend_pref == "tensorflow":
        from backend.xai_rules.gradcam_service import GradCAMService

        return GradCAMService()

    if importlib.util.find_spec("tensorflow") is not None:
        try:
            from backend.xai_rules.gradcam_service import GradCAMService

            return GradCAMService()
        except Exception as exc:
            logger.warning(
                "TensorFlow Grad-CAM init failed (%s); falling back to ONNX Grad-CAM.",
                exc,
            )

    from backend.xai_rules.onnx_gradcam import ONNXGradCAMService

    return ONNXGradCAMService()


def _generate_image_gradcam(batch, expected_label, expected_confidence):
    global _gradcam_service

    with _gradcam_lock:
        if _gradcam_service is None:
            _gradcam_service = _init_gradcam_service()

        result = _gradcam_service.generate_from_batch(batch)

    if result["prediction"] != expected_label:
        raise RuntimeError(
            "Grad-CAM and ONNX predictions do not match"
        )

    if abs(result["confidence"] / 100 - expected_confidence) > 0.01:
        raise RuntimeError(
            "Grad-CAM and ONNX confidence scores do not match"
        )

    if not result["heatmap_nonzero"]:
        raise RuntimeError("Grad-CAM returned an empty heatmap")

    return result

@app.post("/diagnose-image", response_model=ImageDiagnosisResponse)
async def diagnose_image(
    request: Request,
    file: UploadFile = File(...),
) -> ImageDiagnosisResponse:
    image_model = _get_or_init_image_model(request)
    class_names = getattr(request.app.state, "image_class_names", None)
    model_version = getattr(request.app.state, "image_model_version", "unknown")
    threshold = float(getattr(request.app.state, "confidence_threshold", 0.60))

    if image_model is None or not class_names:
        raise HTTPException(status_code=503, detail="Image model not loaded")

    raw_bytes = await file.read()
    batch = _preprocess_leaf_image(raw_bytes)
    if not _has_leaf_color_signal(batch):
        return ImageDiagnosisResponse(
            prediction="Unsupported image",
            confidence=0.0,
            probabilities={},
            is_low_confidence=True,
            model_version=model_version,
            message=(
                "This image does not look like a supported leaf photo. "
                "Upload a clear leaf image of tomato, potato, or corn."
            ),
            classification_status="unsupported",
            gradcam_available=False,
            gradcam=None,
            gradcam_message="Heatmap unavailable for unsupported images.",
        )

    def _run_image_pred() -> np.ndarray:
        input_name = image_model.get_inputs()[0].name
        preds = image_model.run(None, {input_name: batch})[0][0]
        return np.asarray(preds, dtype=float).ravel()

    try:
        raw_probs = await asyncio.to_thread(_run_image_pred)
    except Exception as exc:
        logger.exception("Image model inference failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="Image model inference failed.",
        ) from exc
    finally:
        gc.collect()

    if raw_probs.size != len(class_names) or not np.all(np.isfinite(raw_probs)):
        raise HTTPException(
            status_code=500,
            detail="Image model returned an invalid probability vector.",
        )

    ranked = sorted(
        zip(class_names, raw_probs.tolist()),
        key=lambda item: item[1],
        reverse=True,
    )

    top_label, top_conf = ranked[0]
    if not top_label.startswith(SUPPORTED_CROP_PREFIXES):
        return ImageDiagnosisResponse(
            prediction="Unsupported crop",
            confidence=0.0,
            probabilities={},
            is_low_confidence=True,
            model_version=model_version,
            message=(
                "This crop is outside the model's supported classes. "
                "The model is trained only on tomato, potato, and corn leaves."
            ),
            classification_status="unsupported",
            gradcam_available=False,
            gradcam=None,
            gradcam_message="Heatmap unavailable for unsupported images.",
        )

    is_low_confidence = bool(top_conf < threshold)
    classification_status = (
        "uncertain"
        if is_low_confidence
        else "healthy"
        if top_label.lower().endswith("___healthy")
        else "diseased"
    )
    probabilities: Dict[str, float] = {
        label: round(float(prob), 4) for label, prob in ranked
    }
    message = (
        "Could not confidently confirm a tomato, potato, or corn leaf. "
        "This model is trained only on those three crops; upload a clear, "
        "close-up photo of one leaf."
        if is_low_confidence
        else None
    )
    image_context = {
        "prediction_type": "image_diagnosis",
        "prediction": top_label,
        "confidence": round(float(top_conf), 4),
        "probabilities": probabilities,
        "classification_status": classification_status,
        "model_version": model_version,
        "crop": top_label.split("___", 1)[0],
        "truth_table_flags": [],
        "shap_drivers": [],
        "counterfactuals": [],
        "warnings": [message] if message else [],
    }

    try:
        markdown_summary, _ = await asyncio.to_thread(
            format_diagnosis_markdown,
            image_context,
        )

        if not markdown_summary or not markdown_summary.strip():
            markdown_summary = _build_fallback_markdown(
                image_context
            )

    except Exception as exc:
        logger.warning(
            "Image report fallback (%s).",
            type(exc).__name__,
        )
        markdown_summary = _build_fallback_markdown(
            image_context
        )

    try:
        save_diagnosis_log(
            prediction=top_label,
            probabilities=probabilities,
            truth_table_flags=[],
            shap_drivers=[],
            markdown_report=markdown_summary,
            input_payload={
                "source": "image",
                "filename": file.filename,
                "model_version": model_version,
                "is_low_confidence": is_low_confidence,
                "classification_status": classification_status,
            },
        )
    except Exception as exc:
        logger.warning("Failed to persist image diagnosis log: %s", exc)

    gradcam_result = None
    gradcam_message = None

    if is_low_confidence:
        gradcam_message = (
            "Heatmap unavailable for uncertain predictions."
        )

    elif os.getenv("ENABLE_GRADCAM", "true").strip().lower() not in {"true", "1", "yes"}:
        gradcam_message = "Grad-CAM is currently disabled."

    else:
        try:
            gradcam_result = await asyncio.to_thread(
                _generate_image_gradcam,
                batch,
                top_label,
                float(top_conf),
            )

        except Exception as exc:
            logger.warning("Grad-CAM generation failed: %s", exc)
            gradcam_message = (
                "Heatmap unavailable. Disease prediction is still available."
            )
        finally:
            gc.collect()

    return ImageDiagnosisResponse(
        prediction=top_label,
        confidence=round(float(top_conf), 4),
        probabilities=probabilities,
        is_low_confidence=is_low_confidence,
        model_version=model_version,
        message=message,
        classification_status=classification_status,
        markdown_metrics=markdown_summary,
        gradcam_available=gradcam_result is not None,
        gradcam=gradcam_result,
        gradcam_message=gradcam_message,
    )

@app.post("/diagnose", response_model=DiagnoseResponse)
def diagnose(payload: DiagnoseRequest, request: Request) -> DiagnosisOutput:
    model = getattr(request.app.state, "model", None)
    scaler = getattr(request.app.state, "scaler", None)
    feature_order = getattr(request.app.state, "feature_order", DEFAULT_FEATURE_ORDER)
    explainer = _get_or_init_shap_explainer(request)
    class_names = getattr(request.app.state, "class_names", None)

    if model is None:
        sensor_values = payload.model_dump()

        # Use identical thresholds for rules and counterfactuals.
        threshold_values = dict(DEFAULT_THRESHOLDS)
        threshold_values.update({
            "N_CRITICAL": 30,
            "P_CRITICAL": 20,
            "K_CRITICAL": 25,
            "M_WATERLOGGING": 80,
            "PH_MIN_CROP": 5.5,
            "PH_MAX_CROP": 7.0,
            "T_MAX_CROP": 34,
            "M_STRESS_CROP": 20,
        })
        threshold_values.update(payload.thresholds or {})

        rule_flags = build_truth_table_flags(
            payload=payload,
            prediction="Unknown",
            thresholds=threshold_values,
        )

        serialized_rules = [
            flag.model_dump(exclude_none=True)
            for flag in rule_flags
        ]

        adjustments = generate_actionable_adjustments(
            sensor_values,
            threshold_values,
            serialized_rules,
        )

        adjustments = _verify_counterfactual_rule_changes(
            payload,
            threshold_values,
            rule_flags,
            adjustments,
        )

        warning = (
            "Sensor ML model not loaded. This is a rule-based "
            "sensor review only; no ML prediction or SHAP "
            "explanation is available."
        )

        warning += " Example demonstration thresholds were used; verify crop-specific limits before field use."

        report_data = {
            "prediction_type": "sensor_rule_review",
            "prediction": "Sensor-only rule review (ML unavailable)",
            "probabilities": {},
            "truth_table_flags": serialized_rules,
            "shap_drivers": [],
            "counterfactuals": adjustments,
            "sensor_readings": {
                k: sensor_values.get(k)
                for k in DEFAULT_FEATURE_ORDER
            },
            "warnings": [warning],
        }

        markdown_metrics, _ = format_diagnosis_markdown(
            report_data
        )

        return DiagnosisOutput(
            prediction=report_data["prediction"],
            probabilities={},
            markdown_metrics=markdown_metrics,
            truth_table_flags=rule_flags,
            shap_drivers=[],
            shap_available=False,
            warnings=[warning],
            counterfactuals=adjustments,
        )

    sanitized_values, warnings = clamp_sensor_features(
        payload.model_dump(), feature_order
    )
    sanitized_payload = payload.model_copy(update=sanitized_values)
    warnings.extend(
        detect_distribution_anomalies(
            sanitized_values,
            feature_order,
            model,
            scaler,
        )
    )

    prediction, probabilities = predict_sensor_diagnosis(
        payload=sanitized_payload,
        model=model,
        scaler=scaler,
        feature_order=feature_order,
        class_names=class_names,
    )

    shap_drivers: List[ShapDriver] = []
    shap_available = False
    if explainer is not None:
        try:
            shap_drivers = compute_shap_drivers(
                payload=sanitized_payload,
                model=model,
                scaler=scaler,
                feature_order=feature_order,
                explainer=explainer,
                top_k=5,
            )
            shap_available = len(shap_drivers) > 0
        except Exception as exc:
            logger.warning("SHAP computation failed (%s).", type(exc).__name__)
            shap_drivers = []
            shap_available = False
        finally:
            gc.collect()

    threshold_values = dict(DEFAULT_THRESHOLDS)
    threshold_values.update(payload.thresholds or {})

    truth_table_flags = build_truth_table_flags(
        payload=sanitized_payload,
        prediction=prediction,
        thresholds=threshold_values,
    )

    counterfactuals = generate_actionable_adjustments(
        sanitized_payload.model_dump(),
        threshold_values,
        [
            flag.model_dump(exclude_none=True)
            for flag in truth_table_flags
        ],
    )

    counterfactuals = _verify_counterfactual_rule_changes(
        sanitized_payload,
        threshold_values,
        truth_table_flags,
        counterfactuals,
    )

    serialized_flags = [
        {
            "rule": flag.rule,
            "status": flag.status,
            **({"message": flag.message} if flag.message is not None else {}),
            **(
                {"remediation": flag.remediation}
                if getattr(flag, "remediation", None) is not None
                else {}
            ),
        }
        for flag in truth_table_flags
    ]
    serialized_drivers = [
        {"feature": drv.feature, "impact": drv.impact} for drv in shap_drivers
    ]

    contract_data = {
        "counterfactuals": counterfactuals,
        "prediction_type": getattr(request.app.state, "prediction_type", "diagnosis"),
        "prediction": prediction,
        "probabilities": probabilities,
        "warnings": warnings,
        "truth_table_flags": [
            {"rule": flag.rule, "status": flag.status} for flag in truth_table_flags
        ],
        "shap_drivers": serialized_drivers,
        "sensor_readings": {
            k: getattr(sanitized_payload, k, None)
            for k in DEFAULT_FEATURE_ORDER
        },
    }

    try:
        markdown_metrics, _ = format_diagnosis_markdown(contract_data)
        if not markdown_metrics or not markdown_metrics.strip():
            markdown_metrics = _build_fallback_markdown(contract_data)
    except Exception as exc:
        logger.warning("LLM pipeline error (%s); using fallback report.", type(exc).__name__)
        markdown_metrics = _build_fallback_markdown(contract_data)

    try:
        save_diagnosis_log(
            prediction=prediction,
            probabilities=probabilities,
            truth_table_flags=serialized_flags,
            shap_drivers=serialized_drivers,
            markdown_report=markdown_metrics,
            input_payload=payload.model_dump(mode="json"),
        )
    except Exception as exc:
        logger.warning("Failed to persist diagnosis log: %s", exc)

    return DiagnosisOutput(
        counterfactuals=counterfactuals,
        prediction=prediction,
        probabilities=probabilities,
        markdown_metrics=markdown_metrics,
        truth_table_flags=truth_table_flags,
        shap_drivers=shap_drivers,
        shap_available=shap_available,
        warnings=warnings,
    )


@app.get("/history", response_model=DiagnosisHistoryResponse)
def get_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> DiagnosisHistoryResponse:
    try:
        rows = list_diagnosis_logs(limit=limit, offset=offset)
        items = [DiagnosisHistoryItem.model_validate(row) for row in rows]
        return DiagnosisHistoryResponse(items=items, total=len(items))
    except Exception as exc:
        logger.error("Failed to retrieve diagnosis history (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve diagnosis history from database.",
        ) from exc

# ---------- Protected History deletion (admin-only) ----------
# HISTORY_ADMIN_KEY must be set as a secret on the backend (Render).
# Never embed it in the Vite frontend or commit it into Git.
import hmac as _history_hmac
import os as _history_os
from fastapi import Header as _HistoryHeader


def _history_require_admin(provided_key: str | None) -> None:
    configured_key = _history_os.environ.get("HISTORY_ADMIN_KEY", "")
    if len(configured_key) < 24:
        raise HTTPException(
            status_code=503,
            detail="History deletion is not configured on the server.",
        )
    if not provided_key or not _history_hmac.compare_digest(provided_key, configured_key):
        raise HTTPException(status_code=403, detail="Invalid History admin key.")


def _history_connect():
    database_url = _history_os.environ.get("DATABASE_URL", "")
    if not database_url:
        raise HTTPException(status_code=503, detail="History database is unavailable.")
    try:
        import psycopg
    except ImportError:
        import psycopg2 as psycopg
    return psycopg.connect(database_url)


@app.delete("/history/{record_id}")
def delete_history_record(
    record_id: int,
    x_history_admin_key: str | None = _HistoryHeader(default=None, alias="X-History-Admin-Key"),
):
    _history_require_admin(x_history_admin_key)
    if record_id < 1:
        raise HTTPException(status_code=400, detail="Invalid diagnosis ID.")

    try:
        conn = _history_connect()
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to connect to history database (%s).", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Unable to connect to history database.") from exc

    try:
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM diagnosis_logs WHERE id = %s RETURNING id", (record_id,))
            deleted = cursor.fetchone()
        conn.commit()
    except Exception as exc:
        conn.rollback()
        logger.error("Failed to delete history record (%s).", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Failed to delete diagnosis.") from exc
    finally:
        conn.close()

    if deleted is None:
        raise HTTPException(status_code=404, detail="Diagnosis not found.")
    return {"deleted": True, "id": record_id}


@app.delete("/history")
def clear_all_diagnosis_history(
    x_history_admin_key: str | None = _HistoryHeader(default=None, alias="X-History-Admin-Key"),
):
    _history_require_admin(x_history_admin_key)

    try:
        conn = _history_connect()
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to connect to history database (%s).", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Unable to connect to history database.") from exc

    try:
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM diagnosis_logs")
            deleted_count = cursor.rowcount
        conn.commit()
    except Exception as exc:
        conn.rollback()
        logger.error("Failed to clear diagnosis history (%s).", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Failed to clear diagnosis history.") from exc
    finally:
        conn.close()

    return {"deleted": True, "deleted_count": deleted_count}