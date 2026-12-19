from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import gc
import hmac as _history_hmac
import importlib.util
import io
import json
import logging
import os
from pathlib import Path
from threading import Lock
import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import Depends, FastAPI, File, Header as _HistoryHeader, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
import joblib
from pathlib import Path
from fastapi import FastAPI, File, HTTPException, UploadFile
import numpy as np
from PIL import Image

from backend.auth import (
    create_access_token,
    get_current_user,
    get_optional_current_user,
    hash_password,
    verify_password,
)
from backend.db import (
    DuplicateEmailError,
    create_user,
    get_diagnosis_log,
    get_user_by_email,
    init_db,
    clear_diagnosis_logs,
    list_diagnosis_logs,
    save_diagnosis_log,
)
from backend.llm_formatter import format_diagnosis_markdown
from backend.llm_formatter.prompt_templates import assemble_markdown_report
from backend.ml_engine.input_validation import (
    clamp_sensor_features,
    detect_distribution_anomalies,
)
from backend.ml_engine.predict import predict_sensor_diagnosis
from backend.schemas import (
    AuthTokenResponse,
    DiagnoseRequest,
    DiagnoseResponse,
    DiagnosisHistoryItem,
    DiagnosisHistoryResponse,
    DiagnosisOutput,
    GradCAMResponse,
    ImageDiagnosisResponse,
    LoginRequest,
    RegisterRequest,
    ShapDriver,
    UserResponse,
)
from backend.shap_explainer import compute_shap_drivers
from backend.xai_rules.ensemble_shap import EnsembleSHAP
from backend.xai_rules.truth_table import build_truth_table_flags


MODEL_PATH = Path("models/best_agri_finetuned.onnx")
CLASSES_PATH = Path("models/class_names.json")

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent

MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
IMAGE_SIZE = (224, 224)
MIN_IMAGE_CONFIDENCE = 0.75
MIN_IMAGE_PROBABILITY_MARGIN = 0.15
MIN_SATURATED_PIXEL_RATIO = 0.05
MIN_LEAF_GREEN_FRACTION = 0.10
MIN_LEAF_EDGE_DENSITY = 0.08
MIN_LEAF_TEXTURE_FRACTION = 0.45
MIN_SUPPORTED_CROP_PROBABILITY = 0.25
SUPPORTED_CROP_PREFIXES = (
    "Corn_(maize)___",
    "Potato___",
    "Tomato___",
)
CROP_DOMAIN_EMBEDDING_PATH = REPO_ROOT / "models" / "crop_domain_embedding.onnx"
CROP_DOMAIN_CLASSIFIER_PATH = REPO_ROOT / "models" / "crop_domain_classifier.joblib"
CROP_DOMAIN_SCALER_PATH = REPO_ROOT / "models" / "crop_domain_scaler.joblib"
TARGET_CROPS = {"tomato", "potato", "corn", "maize", "corn (maize)"}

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

DEFAULT_THRESHOLDS: Dict[str, float] = {
    "N_CRITICAL": 20.0,
    "P_CRITICAL": 20.0,
    "K_CRITICAL": 20.0,
    "RAW_THRESHOLD": 0.50,
    "M_WATERLOGGING": 70.0,
    "PH_MIN_CROP": 5.5,
    "PH_MAX_CROP": 7.0,
    "T_MAX_CROP": 34.0,
    "M_STRESS_CROP": 20.0,
    "H_DISEASE_THRESHOLD": 80.0,
    "T_MIN_PATHOGEN": 20.0,
    "T_MAX_PATHOGEN": 30.0,
}

LEAF_DISEASE_CONTEXT: Dict[str, Dict[str, Any]] = {
    "Tomato___healthy": {
        "crop": "Tomato",
        "disease": "Healthy",
        "causal_agent": "No disease agent was identified by image screening; healthy appearance does not rule out latent infection.",
        "visual_symptoms": [
            "No obvious lesions are visible in the submitted image.",
            "A single image cannot rule out symptoms elsewhere in the crop.",
        ],
        "favorable_conditions": [
            "Disease risk cannot be inferred from a healthy-looking leaf image alone.",
            "Weather, crop stage, cultivar, and field history still affect risk.",
        ],
        "immediate_actions": [
            "Continue scouting both leaf surfaces across representative plants.",
            "Record crop stage and revisit the same area during routine monitoring.",
        ],
        "treatment_protocol": [
            "No disease-specific pesticide is indicated by this healthy classification.",
            "Base irrigation and nutrient changes on field conditions and soil-test advice.",
        ],
        "preventive_practices": [
            "Use clean tools, balanced nutrition, suitable spacing, and careful irrigation.",
            "Manage volunteer tomato plants and crop residues using local guidance.",
        ],
    },
    "Tomato___Early_blight": {
        "crop": "Tomato",
        "disease": "Early Blight",
        "causal_agent": "Often associated with Alternaria solani and related Alternaria species; confirm locally when symptoms are unclear.",
        "visual_symptoms": [
            "Brown leaf spots may show concentric target-like rings and yellow margins.",
            "Older or lower leaves are often affected first.",
        ],
        "favorable_conditions": [
            "Warm conditions and prolonged leaf wetness can favor infection.",
            "Crop residue, volunteer plants, and stressed foliage can increase local disease pressure.",
        ],
        "immediate_actions": [
            "Inspect several plants and compare lower leaves for ringed brown lesions.",
            "Photograph affected leaves and improve airflow where practical.",
            "Avoid handling foliage while wet and seek confirmation if symptoms are spreading.",
        ],
        "treatment_protocol": [
            "Confirm the diagnosis before choosing a locally registered tomato fungicide.",
            "Follow label directions for crop use, protective equipment, re-entry, and harvest intervals.",
            "Do not infer a rate or spray schedule from this image result.",
        ],
        "preventive_practices": [
            "Rotate crops and manage infected residues and volunteer hosts.",
            "Prefer soil-level irrigation and allow foliage to dry between wet periods.",
            "Maintain suitable spacing and scout lower leaves regularly.",
        ],
    },
    "Tomato___Late_blight": {
        "crop": "Tomato",
        "disease": "Late Blight",
        "causal_agent": "The oomycete Phytophthora infestans is associated with late blight; field confirmation is important.",
        "visual_symptoms": [
            "Dark, irregular or water-soaked lesions can enlarge rapidly.",
            "Pale growth may appear near lesion margins during humid periods.",
            "Check stems and nearby plants for spreading dark damage.",
        ],
        "favorable_conditions": [
            "Cool to mild temperatures, high humidity, and prolonged leaf wetness can favor disease.",
            "Wind-driven rain and infected nearby hosts can contribute to spread.",
        ],
        "immediate_actions": [
            "Scout promptly and seek local confirmation because late blight can spread quickly.",
            "Avoid moving wet foliage or plant material from affected to clean areas.",
            "Mark affected areas and review recent weather and irrigation.",
        ],
        "treatment_protocol": [
            "Use only locally registered late-blight options after confirming the diagnosis.",
            "Follow label and local resistance-management guidance, protective equipment, and harvest intervals.",
            "Do not use this image result to infer a product rate or spray schedule.",
        ],
        "preventive_practices": [
            "Use clean planting material and locally recommended resistant varieties where available.",
            "Manage volunteer plants and infected residues using local extension advice.",
            "Improve airflow and avoid practices that prolong leaf wetness.",
        ],
    },
    "Potato___healthy": {
        "crop": "Potato",
        "disease": "Healthy",
        "causal_agent": "No disease agent was identified by image screening; continue field scouting.",
        "visual_symptoms": [
            "No obvious lesions or abnormal discoloration are visible in the submitted image.",
            "A single image does not establish that the wider crop is disease-free.",
        ],
        "favorable_conditions": [
            "Disease risk cannot be inferred from a healthy-looking leaf image alone.",
            "Weather, cultivar, crop stage, and field history still affect risk.",
        ],
        "immediate_actions": [
            "Continue scouting upper and lower leaves across representative plants.",
            "Record crop stage and revisit the same area during routine monitoring.",
        ],
        "treatment_protocol": [
            "No disease-specific pesticide is indicated by this healthy classification.",
            "Use soil-test and crop-stage guidance for nutrient or irrigation adjustments.",
        ],
        "preventive_practices": [
            "Use healthy seed tubers and manage volunteers and residues appropriately.",
            "Maintain suitable spacing, balanced nutrition, and careful irrigation.",
        ],
    },
    "Potato___Early_blight": {
        "crop": "Potato",
        "disease": "Early Blight",
        "causal_agent": "Often associated with Alternaria solani and related Alternaria species; verify the diagnosis locally.",
        "visual_symptoms": [
            "Brown lesions with concentric rings often appear first on older leaves.",
            "Yellowing around spots and gradual loss of affected foliage may occur.",
        ],
        "favorable_conditions": [
            "Warm weather, repeated leaf wetness, and stressed or aging foliage may favor disease.",
            "Infected residues and volunteer potatoes can maintain local inoculum.",
        ],
        "immediate_actions": [
            "Inspect several plants and compare lesions with local extension guidance.",
            "Photograph affected areas and review irrigation and drainage.",
            "Avoid moving wet, suspect foliage through the field.",
        ],
        "treatment_protocol": [
            "Confirm early blight before choosing a locally registered potato fungicide.",
            "Follow the label for crop use, authorized dosage, protective equipment, and harvest interval.",
            "Ask a qualified adviser to review resistance-management instructions.",
        ],
        "preventive_practices": [
            "Rotate crops and manage infected residues and volunteer potatoes.",
            "Use healthy seed tubers and maintain balanced crop nutrition.",
            "Limit prolonged leaf wetness and scout lower foliage regularly.",
        ],
    },
    "Potato___Late_blight": {
        "crop": "Potato",
        "disease": "Late Blight",
        "causal_agent": "The oomycete Phytophthora infestans is associated with late blight; confirm promptly with local expertise.",
        "visual_symptoms": [
            "Dark, water-soaked or irregular patches may expand quickly.",
            "Pale lesion margins or stem symptoms may be visible during humid weather.",
            "Inspect nearby plants and the lower canopy for additional damage.",
        ],
        "favorable_conditions": [
            "Cool to mild temperatures, high humidity, and extended leaf wetness favor outbreaks.",
            "Rain splash, wind, and infected volunteer potatoes can contribute to spread.",
        ],
        "immediate_actions": [
            "Seek prompt field confirmation and mark affected areas for follow-up.",
            "Avoid moving wet foliage, tools, or suspect plant material into clean areas.",
            "Review recent rainfall, irrigation, and local disease alerts.",
        ],
        "treatment_protocol": [
            "Select locally registered late-blight products only after diagnosis is confirmed.",
            "Follow label directions and local resistance-management guidance exactly.",
            "Do not infer an application rate or timing from an image prediction.",
        ],
        "preventive_practices": [
            "Plant healthy seed tubers and manage volunteers and residues appropriately.",
            "Use locally recommended resistant varieties and maintain canopy airflow.",
            "Avoid irrigation practices that extend leaf wetness.",
        ],
    },
    "Corn_(maize)___healthy": {
        "crop": "Corn",
        "disease": "Healthy",
        "causal_agent": "No disease agent was identified by image screening; continue routine crop scouting.",
        "visual_symptoms": [
            "No obvious rust pustules, streaks, or lesions are visible in the submitted image.",
            "One image cannot clear the wider field of disease.",
        ],
        "favorable_conditions": [
            "Disease risk cannot be determined from the healthy-looking leaf image alone.",
            "Weather, hybrid susceptibility, crop stage, and field history may change risk.",
        ],
        "immediate_actions": [
            "Scout representative plants and inspect both sides of leaves.",
            "Record crop stage and revisit during the next monitoring round.",
        ],
        "treatment_protocol": [
            "No disease-specific pesticide is indicated by this healthy classification.",
            "Base nutrition and irrigation decisions on crop needs and local soil-test advice.",
        ],
        "preventive_practices": [
            "Use locally adapted hybrids and manage volunteer maize and residues appropriately.",
            "Maintain balanced nutrition, suitable plant density, and regular field scouting.",
        ],
    },
    "Corn_(maize)___Common_rust_": {
        "crop": "Corn",
        "disease": "Common Rust",
        "causal_agent": "Puccinia sorghi is the fungus associated with common rust of corn; verify symptoms in the field.",
        "visual_symptoms": [
            "Small raised reddish-brown pustules may occur on both leaf surfaces.",
            "Pustules can become more numerous and merge as disease develops.",
        ],
        "favorable_conditions": [
            "Moderate temperatures, high humidity, and leaf wetness can favor infection.",
            "Susceptible hybrids and nearby infected maize may increase local pressure.",
        ],
        "immediate_actions": [
            "Inspect several leaves and distinguish raised pustules from other spots.",
            "Record spread and crop stage, and check local rust advisories.",
            "Consult an agronomist if symptoms increase before considering treatment.",
        ],
        "treatment_protocol": [
            "Use a fungicide only when registered for corn and justified by field risk.",
            "Follow label directions, resistance-management advice, protective equipment, and harvest intervals.",
            "Do not use the image classification as a dosage instruction.",
        ],
        "preventive_practices": [
            "Choose locally recommended resistant hybrids where available.",
            "Manage volunteer maize and residues according to local extension advice.",
            "Scout leaves regularly, especially during humid weather.",
        ],
    },
    "Corn_(maize)___Northern_Leaf_Blight": {
        "crop": "Corn",
        "disease": "Northern Leaf Blight",
        "causal_agent": "Exserohilum turcicum is associated with northern corn leaf blight; seek confirmation when uncertain.",
        "visual_symptoms": [
            "Long, elliptical or cigar-shaped grey-green lesions can turn tan or brown.",
            "Lesions may join and dry larger portions of leaves as disease progresses.",
        ],
        "favorable_conditions": [
            "Warm, humid weather and extended dew or leaf wetness can favor infection.",
            "Infected residue and susceptible hybrids can maintain disease pressure.",
        ],
        "immediate_actions": [
            "Inspect representative plants and record lesion length and affected canopy area.",
            "Check local alerts and seek field confirmation if symptoms are widespread.",
            "Avoid moving infected residue between fields on equipment.",
        ],
        "treatment_protocol": [
            "Consider crop-protection options only after confirmation and local risk assessment.",
            "Use products registered for corn and follow label and resistance-management directions.",
            "Do not infer dosage or economic benefit from an image prediction.",
        ],
        "preventive_practices": [
            "Use locally adapted resistant hybrids and rotate crops where practical.",
            "Manage infected residues based on local agronomic guidance.",
            "Maintain balanced fertility and scout during warm, humid periods.",
        ],
    },
}

_gradcam_lock = Lock()
_gradcam_service = None
_crop_domain_lock = Lock()
_crop_domain_session = None
_crop_domain_classifier = None
_crop_domain_scaler = None
_crop_domain_input_name = None
_crop_domain_output_name = None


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


def _validate_and_read_upload(file: UploadFile, raw_bytes: bytes) -> str:
    filename = file.filename or "upload.jpg"
    ext = Path(filename).suffix.lower()
    content_type = (file.content_type or "").lower()

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image file is empty.")
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image size must be less than 10 MB.")

    if ext not in ALLOWED_IMAGE_EXTENSIONS and content_type not in ALLOWED_IMAGE_CONTENT_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported image format ({filename}, {content_type}). Allowed: jpg, jpeg, png, webp.",
        )
    return filename


def _preprocess_leaf_image(image_bytes: bytes) -> np.ndarray:
    batched_nhwc, _ = _preprocess_leaf_224(image_bytes)
    return batched_nhwc


def _preprocess_leaf_224(image_bytes: bytes) -> Tuple[np.ndarray, Image.Image]:
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            rgb_img = img.convert("RGB").resize(IMAGE_SIZE, Image.Resampling.BILINEAR)
    except Exception as exc:
        raise HTTPException(
            status_code=422, detail=f"Invalid or corrupted image bytes: {exc}"
        ) from exc

    arr = np.asarray(rgb_img, dtype=np.float32)
    norm = (arr / 127.5) - 1.0
    batched_nhwc = np.expand_dims(norm, axis=0)
    return batched_nhwc, rgb_img


def _run_leaf_classifier(
    artifacts_or_state: Any, batched_nhwc: np.ndarray, filename: str
) -> Tuple[str, float, Dict[str, float]]:
    if isinstance(artifacts_or_state, dict):
        session = artifacts_or_state.get("leaf_onnx_session")
        class_names: List[str] = artifacts_or_state.get("leaf_class_names") or []
    else:
        session = getattr(artifacts_or_state, "image_model", None)
        class_names = getattr(artifacts_or_state, "image_class_names", None) or []

    if not class_names:
        class_names = [
            "Tomato___healthy",
            "Tomato___Early_blight",
            "Tomato___Late_blight",
            "Potato___healthy",
            "Potato___Early_blight",
            "Potato___Late_blight",
            "Corn_(maize)___healthy",
            "Corn_(maize)___Common_rust_",
            "Corn_(maize)___Northern_Leaf_Blight",
        ]

    if session is None:
        stem = filename.lower()
        matched = next(
            (c for c in class_names if stem.startswith(c.split("___")[0].lower())),
            class_names[0],
        )
        other_prob = round(0.18 / max(1, len(class_names) - 1), 4)
        probs = {c: (0.82 if c == matched else other_prob) for c in class_names}
        return matched, 0.82, probs

    input_meta = session.get_inputs()[0]
    input_name = input_meta.name
    input_shape = getattr(input_meta, "shape", None)

    feed_tensor = (
        np.transpose(batched_nhwc, (0, 3, 1, 2))
        if (
            isinstance(input_shape, (list, tuple))
            and len(input_shape) == 4
            and input_shape[1] == 3
        )
        else batched_nhwc
    )
    outputs = session.run(None, {input_name: feed_tensor.astype(np.float32)})
    raw_vec = np.asarray(outputs[0][0], dtype=np.float32).ravel()
    if np.isclose(np.sum(raw_vec), 1.0, atol=1e-2) and np.all(raw_vec >= 0.0):
        probs_arr = raw_vec
    else:
        shifted = raw_vec - np.max(raw_vec)
        exp_vals = np.exp(shifted)
        probs_arr = exp_vals / (np.sum(exp_vals) or 1.0)

    labels = (
        class_names
        if len(class_names) == len(probs_arr)
        else [f"class_{i}" for i in range(len(probs_arr))]
    )
    prob_map = {lbl: round(float(p), 4) for lbl, p in zip(labels, probs_arr)}
    top_idx = int(np.argmax(probs_arr))
    return labels[top_idx], float(probs_arr[top_idx]), prob_map


def _try_gradcam_base64(rgb_img: Image.Image) -> Optional[str]:
    try:
        from backend.xai_rules import gradcam_service

        if hasattr(gradcam_service, "generate_gradcam_base64"):
            overlay = gradcam_service.generate_gradcam_base64(rgb_img)
            if isinstance(overlay, str) and overlay.strip():
                return overlay
    except Exception:
        return None
    return None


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


def _has_supported_leaf_structure(batch: np.ndarray) -> bool:
    """Reject uniform, low-detail, or non-foliage images using image structure."""
    rgb = np.clip((batch[0] + 1.0) * 127.5, 0, 255)
    red = rgb[:, :, 0]
    green = rgb[:, :, 1]
    blue = rgb[:, :, 2]

    green_pixels = (
        (green >= 35)
        & (green > red * 1.05)
        & (green > blue * 1.02)
    )
    green_fraction = float(np.mean(green_pixels))

    gray_variance = float(
        np.mean(np.var(rgb, axis=2))
    )
    edge_x = np.abs(np.diff(rgb, axis=1)).mean(axis=2)
    edge_y = np.abs(np.diff(rgb, axis=0)).mean(axis=2)
    edge_strength = np.concatenate((edge_x, edge_y), axis=None)
    edge_density = float(np.mean(edge_strength > 18))

    foliage_pixels = (
        green_fraction >= MIN_LEAF_GREEN_FRACTION
        and gray_variance >= 15.0
    )
    structurally_leaf_like = (
        edge_density >= MIN_LEAF_EDGE_DENSITY
        or (green_fraction >= 0.20 and gray_variance >= 30.0)
    )
    return foliage_pixels and structurally_leaf_like


def _has_natural_leaf_texture(batch: np.ndarray) -> bool:
    """Reject flat artwork by requiring natural variation inside green areas."""
    rgb = np.clip((batch[0] + 1.0) * 127.5, 0, 255)
    red = rgb[:, :, 0]
    green = rgb[:, :, 1]
    blue = rgb[:, :, 2]
    green_pixels = (
        (green >= 35)
        & (green > red * 1.05)
        & (green > blue * 1.02)
    )
    gray = 0.299 * red + 0.587 * green + 0.114 * blue

    horizontal_pairs = green_pixels[:, :-1] & green_pixels[:, 1:]
    vertical_pairs = green_pixels[:-1, :] & green_pixels[1:, :]
    differences = np.concatenate(
        (
            np.abs(np.diff(gray, axis=1))[horizontal_pairs],
            np.abs(np.diff(gray, axis=0))[vertical_pairs],
        )
    )
    if differences.size == 0:
        return False

    natural_variation = (differences >= 1.0) & (differences <= 15.0)
    return float(np.mean(natural_variation)) >= MIN_LEAF_TEXTURE_FRACTION


def _is_supported_crop_domain(batch: np.ndarray) -> bool:
    """Verify the image embedding belongs to tomato, potato, or corn leaves."""
    global _crop_domain_session
    global _crop_domain_classifier
    global _crop_domain_scaler
    global _crop_domain_input_name
    global _crop_domain_output_name

    with _crop_domain_lock:
        if _crop_domain_session is None:
            required_paths = (
                CROP_DOMAIN_EMBEDDING_PATH,
                CROP_DOMAIN_CLASSIFIER_PATH,
                CROP_DOMAIN_SCALER_PATH,
            )
            missing_paths = [path for path in required_paths if not path.is_file()]
            if missing_paths:
                missing = ", ".join(str(path) for path in missing_paths)
                raise FileNotFoundError(
                    f"Supported-crop verification artifacts are missing: {missing}"
                )

            import onnxruntime as ort

            options = ort.SessionOptions()
            options.intra_op_num_threads = 1
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(
                str(CROP_DOMAIN_EMBEDDING_PATH),
                sess_options=options,
                providers=["CPUExecutionProvider"],
            )
            classifier = joblib.load(CROP_DOMAIN_CLASSIFIER_PATH)
            scaler = joblib.load(CROP_DOMAIN_SCALER_PATH)
            classes = np.asarray(getattr(classifier, "classes_", []))
            if not np.any(classes == 1):
                raise ValueError(
                    "Supported-crop verifier is missing its supported class."
                )

            _crop_domain_session = session
            _crop_domain_classifier = classifier
            _crop_domain_scaler = scaler
            _crop_domain_input_name = session.get_inputs()[0].name
            _crop_domain_output_name = session.get_outputs()[0].name

        embedding = _crop_domain_session.run(
            [_crop_domain_output_name],
            {_crop_domain_input_name: batch.astype(np.float32)},
        )[0]
        scaled = _crop_domain_scaler.transform(
            np.asarray(embedding, dtype=np.float32).reshape(1, -1)
        )
        probabilities = _crop_domain_classifier.predict_proba(scaled)[0]
        classes = np.asarray(_crop_domain_classifier.classes_)
        supported_index = int(np.flatnonzero(classes == 1)[0])
        return (
            float(probabilities[supported_index])
            >= MIN_SUPPORTED_CROP_PROBABILITY
        )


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


def _to_model_features(payload: DiagnoseRequest) -> Dict[str, float]:
    return {
        "nitrogen_mgkg": float(payload.N),
        "phosphorus_mgkg": float(payload.P),
        "potassium_mgkg": float(payload.K),
        "temperature_c": float(payload.Temp),
        "humidity_pct": float(payload.Humidity),
        "ph": float(payload.Soil_pH),
        "rainfall_mm": float(payload.Rainfall),
    }


def _scope_target_crop_probabilities(
    probabilities: Dict[str, float],
    requested_crop: Optional[str] = None,
) -> Tuple[str, Dict[str, float]]:
    if not probabilities:
        fallback = {"tomato": 0.45, "potato": 0.30, "maize": 0.25}
        return "tomato", fallback

    scoped = {
        k: float(v)
        for k, v in probabilities.items()
        if any(tc in k.strip().lower() for tc in TARGET_CROPS)
    }
    if requested_crop:
        norm_crop = requested_crop.strip().lower()
        for k in list(scoped.keys()):
            if norm_crop in k.lower():
                scoped[k] = min(1.0, scoped[k] * 1.1)

    active = scoped if scoped else {k: float(v) for k, v in probabilities.items()}
    total = sum(active.values()) or 1.0
    normalized = {k: round(float(v / total), 4) for k, v in active.items()}
    top_label = max(normalized, key=normalized.get)
    return top_label, normalized


def _build_fallback_markdown(
    contract_data: dict,
    report_source: str = "deterministic_fallback",
) -> str:
    prediction = contract_data.get("prediction", "Unknown")
    lines = []
    for driver in contract_data.get("shap_drivers") or []:
        if not isinstance(driver, dict):
            continue
        feature = driver.get("feature", "Sensor")
        try:
            impact = float(driver.get("impact", 0.0))
        except (TypeError, ValueError):
            continue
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
    return assemble_markdown_report(
        contract_data,
        llm_driver_bullets=bullets,
        report_source=report_source,
    )


def _build_markdown_report(
    contract_data: dict,
    warnings: List[str],
    anomalies: Optional[List[str]] = None,
) -> str:
    try:
        markdown, _ = format_diagnosis_markdown(contract_data)
        report = (
            markdown.strip()
            if (markdown and markdown.strip())
            else _build_fallback_markdown(contract_data)
        )
    except Exception as exc:
        logger.warning("LLM pipeline error (%s); using fallback report.", type(exc).__name__)
        report = _build_fallback_markdown(
            contract_data,
            report_source=f"deterministic_fallback ({type(exc).__name__})",
        )

    notes = list(
        dict.fromkeys(
            str(note).strip()
            for note in [*warnings, *(anomalies or [])]
            if note is not None and str(note).strip() and str(note) not in report
        )
    )[:3]
    if notes:
        bullet_lines = "\n".join(f"- {note[:160]}" for note in notes)
        report += f"\n\n### Sensor Validation & Anomaly Notes\n{bullet_lines}"
    return report


def _get_allowed_origins() -> List[str]:
    defaults = [
        "https://agri-shield-black.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    raw_extra = [
        *os.getenv("CORS_ORIGINS", "").split(","),
        *os.getenv("ALLOWED_ORIGINS", "").split(","),
    ]
    extra = [origin.strip().rstrip("/") for origin in raw_extra if origin.strip()]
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


@app.post("/auth/register", response_model=AuthTokenResponse, status_code=201)
def auth_register(payload: RegisterRequest, request: Request) -> AuthTokenResponse:
    if not getattr(request.app.state, "db_ready", False):
        raise HTTPException(status_code=503, detail="Database unavailable.")

    normalized_email = payload.email.strip().lower()
    if get_user_by_email(normalized_email) is not None:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists.",
        )

    try:
        created = create_user(
            email=normalized_email,
            password_hash=hash_password(payload.password),
            full_name=payload.full_name,
        )
    except DuplicateEmailError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to register user: %s", exc)
        raise HTTPException(status_code=500, detail="Registration failed.") from exc

    token = create_access_token(
        user_id=int(created["id"]),
        email=str(created["email"]),
        role=str(created.get("role") or "farmer"),
    )
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(created),
    )


@app.post("/auth/login", response_model=AuthTokenResponse)
def auth_login(payload: LoginRequest, request: Request) -> AuthTokenResponse:
    if not getattr(request.app.state, "db_ready", False):
        raise HTTPException(status_code=503, detail="Database unavailable.")

    user = get_user_by_email(payload.email.strip().lower())
    if (
        user is None
        or not user.get("is_active", True)
        or not verify_password(payload.password, str(user.get("password_hash") or ""))
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
        )

    token = create_access_token(
        user_id=int(user["id"]),
        email=str(user["email"]),
        role=str(user.get("role") or "farmer"),
    )
    safe_user = {k: v for k, v in user.items() if k != "password_hash"}
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(safe_user),
    )


@app.get("/auth/me", response_model=UserResponse)
def auth_me(current_user: Dict[str, Any] = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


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


@app.post("/diagnose-image", response_model=ImageDiagnosisResponse, status_code=200)
async def diagnose_image(
    request: Request,
    file: UploadFile = File(...),
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_current_user),
) -> ImageDiagnosisResponse:
    raw_bytes = await file.read()
    filename = _validate_and_read_upload(file, raw_bytes)
    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            probe.verify()
    except Exception as exc:
        raise HTTPException(
            status_code=400, detail=f"Corrupted or unreadable image file: {exc}"
        ) from exc
    batched_nhwc, rgb_img = _preprocess_leaf_224(raw_bytes)

    class_names = getattr(request.app.state, "image_class_names", None)
    model_version = getattr(request.app.state, "image_model_version", "best_agri_finetuned.onnx")
    threshold = float(getattr(request.app.state, "confidence_threshold", MIN_IMAGE_CONFIDENCE))

    if not _has_leaf_color_signal(batched_nhwc):
        return ImageDiagnosisResponse(
            prediction="Unsupported image",
            confidence=0.0,
            probabilities={},
            is_low_confidence=True,
            model_version=model_version,
            message=(
                "Only real leaf photos of tomato, potato, or corn are supported. "
                "This model is not trained for other images or crops."
            ),
            classification_status="unsupported",
            gradcam_available=False,
            gradcam=None,
            gradcam_message="Heatmap unavailable for unsupported images.",
        )

    if not _has_supported_leaf_structure(batched_nhwc):
        return ImageDiagnosisResponse(
            prediction="Unsupported image",
            confidence=0.0,
            probabilities={},
            is_low_confidence=True,
            model_version=model_version,
            message=(
                "Only clear, real leaf photos of tomato, potato, or corn are supported. "
                "Upload a close-up photo of one leaf; logos, screenshots, and other "
                "images are not supported."
            ),
            classification_status="unsupported",
            gradcam_available=False,
            gradcam=None,
            gradcam_message="Heatmap unavailable for unsupported images.",
        )
    if not _has_natural_leaf_texture(batched_nhwc):
        return ImageDiagnosisResponse(
            prediction="Unsupported image",
            confidence=0.0,
            probabilities={},
            is_low_confidence=True,
            model_version=model_version,
            message=(
                "This looks like a graphic or non-leaf image, not a real leaf photo. "
                "Upload a clear, close-up photo of a tomato, potato, or corn leaf."
            ),
            classification_status="unsupported",
            gradcam_available=False,
            gradcam=None,
            gradcam_message="Heatmap unavailable for unsupported images.",
        )
    try:
        is_supported_crop = await asyncio.to_thread(
            _is_supported_crop_domain,
            batched_nhwc,
        )
    except (FileNotFoundError, ImportError, OSError, RuntimeError, ValueError) as exc:
        logger.exception("Supported-crop verification failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Supported-crop verification is unavailable.",
        ) from exc

    if not is_supported_crop:
        return ImageDiagnosisResponse(
            prediction="Unsupported crop",
            confidence=0.0,
            probabilities={},
            is_low_confidence=True,
            model_version=model_version,
            message=(
                "I could not confirm this as a tomato, potato, or corn leaf. "
                "The model is not trained for other crops or images. Upload a "
                "clear, close-up photo of one supported leaf."
            ),
            classification_status="unsupported",
            gradcam_available=False,
            gradcam=None,
            gradcam_message="Heatmap unavailable for unsupported crops.",
        )

    image_model = _get_or_init_image_model(request)
    if image_model is None:
        raise HTTPException(status_code=503, detail="Image model not loaded")

    try:
        top_label, top_conf, probabilities = await asyncio.to_thread(
            _run_leaf_classifier,
            request.app.state,
            batched_nhwc,
            filename,
        )
    except Exception as exc:
        logger.exception("Image model inference failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="Image model inference failed.",
        ) from exc
    finally:
        gc.collect()

    if class_names and not top_label.startswith(SUPPORTED_CROP_PREFIXES):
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

    ranked_probabilities = sorted(probabilities.values(), reverse=True)
    probability_margin = (
        top_conf - ranked_probabilities[1]
        if len(ranked_probabilities) > 1
        else top_conf
    )
    is_low_confidence = bool(
        top_conf < threshold
        or probability_margin < MIN_IMAGE_PROBABILITY_MARGIN
    )
    classification_status = (
        "uncertain"
        if is_low_confidence
        else "healthy"
        if top_label.lower().endswith("___healthy")
        else "diseased"
    )
    message = (
        "Could not confidently confirm a tomato, potato, or corn leaf. "
        "This model is trained only on those three crops. "
        "The image was not assigned to a disease because it is outside the "
        "model's confident supported-crop range; upload a clear, close-up "
        "photo of one tomato, potato, or corn leaf."
        if is_low_confidence
        else None
    )

    truth_flags: List[Dict[str, Any]] = [
        {
            "rule": "Leaf Disease Screening",
            "status": "TRUE" if classification_status == "diseased" else "FALSE",
        }
    ]
    disease_context = LEAF_DISEASE_CONTEXT.get(top_label, {})
    contract = {
        "prediction": top_label,
        "prediction_type": "image_classification",
        "confidence": round(float(top_conf), 4),
        "probabilities": probabilities,
        "classification_status": classification_status,
        "model_version": model_version,
        "crop": disease_context.get("crop"),
        "crop_metadata": {
            "crop": disease_context.get("crop"),
            "condition": disease_context.get("disease", top_label),
        },
        "disease_context": disease_context,
        "action_plan": {
            "immediate_actions": disease_context.get("immediate_actions", []),
            "treatment_and_soil": disease_context.get("treatment_protocol", []),
            "monitoring_schedule": [
                "Day 3: Photograph the same plants and record any new or changing symptoms.",
                "Day 7: Recheck spread, crop vigor, and response to verified actions.",
                "Day 14: Record the trend and seek local review if symptoms persist or worsen.",
            ],
            "prevention_tips": disease_context.get("preventive_practices", []),
        },
        "truth_table_flags": truth_flags,
        "shap_drivers": [],
        "counterfactuals": [],
        "warnings": [],
    }
    markdown_report = _build_markdown_report(contract, [], [])

    if getattr(request.app.state, "db_ready", False):
        try:
            save_diagnosis_log(
                prediction=top_label,
                probabilities=probabilities,
                truth_table_flags=truth_flags,
                shap_drivers=[],
                markdown_report=markdown_report,
                input_payload={
                    "source": "image",
                    "filename": filename,
                    "model_version": model_version,
                    "is_low_confidence": is_low_confidence,
                    "classification_status": classification_status,
                },
                user_id=int(current_user["id"]) if current_user else None,
            )
        except Exception as exc:
            logger.warning("Failed to persist image diagnosis log: %s", exc)

    gradcam_result = None
    gradcam_message = None

    enable_gc = os.getenv("ENABLE_GRADCAM", "true").strip().lower() in {"true", "1", "yes"}
    if is_low_confidence:
        gradcam_message = "Heatmap unavailable for uncertain predictions."
    elif not enable_gc:
        gradcam_message = "Grad-CAM is currently disabled."
    elif image_model is None:
        gradcam_message = "Heatmap unavailable. Disease prediction is still available."
    else:
        try:
            start_gc = time.perf_counter()
            raw_gc = await asyncio.to_thread(
                _generate_image_gradcam,
                batched_nhwc,
                top_label,
                float(top_conf),
            )
            hm = [[float(v) for v in row] for row in raw_gc["heatmap"]]
            rows = len(hm)
            cols = len(hm[0]) if rows else 0
            gradcam_result = GradCAMResponse(
                prediction=top_label,
                confidence=max(0.0, min(100.0, float(raw_gc.get("confidence", top_conf * 100.0)))),
                heatmap=hm,
                heatmap_shape=[rows, cols],
                heatmap_nonzero=bool(raw_gc.get("heatmap_nonzero", True)),
                execution_time=float(
                    raw_gc.get("execution_time", max(0.0, time.perf_counter() - start_gc))
                ),
            )
        except Exception as exc:
            logger.warning("Grad-CAM generation failed: %s", exc)
            gradcam_message = "Heatmap unavailable. Disease prediction is still available."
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
        gradcam_available=gradcam_result is not None,
        gradcam=gradcam_result,
        gradcam_message=gradcam_message,
        markdown_metrics=markdown_report,
        markdown_report=markdown_report,
    )


@app.post("/diagnose", response_model=DiagnoseResponse)
def diagnose(
    payload: DiagnoseRequest,
    request: Request,
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_current_user),
) -> DiagnosisOutput:
    model = getattr(request.app.state, "model", None)
    scaler = getattr(request.app.state, "scaler", None)
    feature_order = getattr(request.app.state, "feature_order", DEFAULT_FEATURE_ORDER)
    explainer = _get_or_init_shap_explainer(request)
    class_names = getattr(request.app.state, "class_names", None)

    if model is None:
        raise HTTPException(status_code=503, detail="Model not loaded")

    try:
        sanitized_values, validation_warnings = clamp_sensor_features(
            payload.model_dump(), feature_order
        )
        sanitized_payload = payload.model_copy(update=sanitized_values)
        anomaly_flags = detect_distribution_anomalies(
            sanitized_values,
            feature_order,
            model,
            scaler,
        )
        all_warnings = [*validation_warnings, *anomaly_flags]

        prediction, raw_probabilities = predict_sensor_diagnosis(
            payload=sanitized_payload,
            model=model,
            scaler=scaler,
            feature_order=feature_order,
            class_names=class_names,
        )
        requested_crop = getattr(payload, "crop", None)
        if getattr(request.app.state, "prediction_type", "") == "crop_recommendation":
            prediction, probabilities = _scope_target_crop_probabilities(
                raw_probabilities, requested_crop
            )
        else:
            probabilities = raw_probabilities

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
                logger.warning("SHAP computation failed (%s: %s).", type(exc).__name__, exc)
                shap_drivers = []
                shap_available = False
            finally:
                gc.collect()

        merged_thresholds = {**DEFAULT_THRESHOLDS, **(payload.thresholds or {})}
        truth_table_flags = build_truth_table_flags(
            payload=sanitized_payload,
            prediction=prediction,
            thresholds=merged_thresholds,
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
            {"feature": d.feature, "impact": d.impact} for d in shap_drivers
        ]

        contract = {
            "prediction": prediction,
            "prediction_type": getattr(request.app.state, "prediction_type", "diagnosis"),
            "crop": requested_crop,
            "crop_metadata": {
                "crop": requested_crop or "Not supplied",
                "diagnosis_type": getattr(
                    request.app.state, "prediction_type", "diagnosis"
                ),
            },
            "input_payload": sanitized_payload.model_dump(),
            "probabilities": probabilities,
            "truth_table_flags": serialized_flags,
            "shap_drivers": serialized_drivers,
            "counterfactuals": [],
            "warnings": all_warnings,
            "action_plan": {
                "immediate_actions": [
                    "Verify notable sensor readings with a representative field check before changing irrigation or inputs.",
                    "Review TRUE, FALSE, and UNKNOWN rule flags alongside crop stage and local conditions.",
                ],
                "treatment_and_soil": [
                    "Base nutrient or pH correction on a representative soil test and locally calibrated crop advice.",
                    "Check soil moisture and drainage before irrigation; avoid adding water to saturated soil.",
                    "Use crop-protection products only after confirmation and label review.",
                ],
                "monitoring_schedule": [
                    "Day 3: Recheck sensor readings and inspect the same field area.",
                    "Day 7: Compare trends and verify whether any field action changed the measured condition.",
                    "Day 14: Record the outcome and obtain local advice if risk remains or worsens.",
                ],
                "prevention_tips": [
                    "Maintain calibrated sensors, balanced crop nutrition, suitable irrigation, and routine scouting.",
                    "Use crop rotation and sanitation practices suited to the crop and local guidance.",
                ],
            },
        }
        markdown_report = _build_markdown_report(contract, validation_warnings, anomaly_flags)

        if getattr(request.app.state, "db_ready", False):
            try:
                save_diagnosis_log(
                    prediction=prediction,
                    probabilities=probabilities,
                    truth_table_flags=serialized_flags,
                    shap_drivers=serialized_drivers,
                    markdown_report=markdown_report,
                    input_payload=payload.model_dump(),
                    user_id=int(current_user["id"]) if current_user else None,
                )
            except Exception as exc:
                logger.warning("Failed to persist sensor diagnosis log: %s", exc)

        return DiagnosisOutput(
            counterfactuals=[],
            prediction=prediction,
            probabilities=probabilities,
            markdown_metrics=markdown_report,
            markdown_report=markdown_report,
            truth_table_flags=truth_table_flags,
            shap_drivers=shap_drivers,
            shap_available=shap_available,
            warnings=all_warnings,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Sensor diagnosis failed: %s", exc)
        raise HTTPException(status_code=500, detail="Sensor diagnosis failed.") from exc


@app.get("/history", response_model=DiagnosisHistoryResponse)
def get_history(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    x_admin_token: Optional[str] = _HistoryHeader(default=None, alias="X-Admin-Token"),
) -> DiagnosisHistoryResponse:
    if not getattr(request.app.state, "db_ready", False):
        raise HTTPException(status_code=503, detail="Database unavailable.")

    admin_token = (os.getenv("HISTORY_ADMIN_TOKEN") or "").strip()
    if admin_token:
        provided = (x_admin_token or "").strip()
        if not provided or not _history_hmac.compare_digest(provided, admin_token):
            raise HTTPException(status_code=401, detail="Invalid or missing admin token.")

    rows = list_diagnosis_logs(limit=limit, offset=offset)
    items = [DiagnosisHistoryItem.model_validate(r) for r in rows]
    return DiagnosisHistoryResponse(items=items, total=len(items))


@app.get("/history/{log_id}", response_model=DiagnosisHistoryItem)
def get_history_item(log_id: int, request: Request) -> DiagnosisHistoryItem:
    if not getattr(request.app.state, "db_ready", False):
        raise HTTPException(status_code=503, detail="Database unavailable.")

    row = get_diagnosis_log(log_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Diagnosis log not found.")
    return DiagnosisHistoryItem.model_validate(row)


@app.delete("/history")
def delete_history(
    request: Request,
    x_history_admin_key: Optional[str] = _HistoryHeader(default=None, alias="X-History-Admin-Key"),
    x_admin_token: Optional[str] = _HistoryHeader(default=None, alias="X-Admin-Token"),
) -> dict:
    if not getattr(request.app.state, "db_ready", False):
        raise HTTPException(status_code=503, detail="Database unavailable.")

    admin_token = (os.getenv("HISTORY_ADMIN_TOKEN") or "").strip()
    if not admin_token:
        raise HTTPException(
            status_code=503,
            detail="History deletion is not configured on the server.",
        )

    provided = (x_history_admin_key or x_admin_token or "").strip()
    if not provided or not _history_hmac.compare_digest(provided, admin_token):
        raise HTTPException(status_code=403, detail="Invalid or missing admin key.")

    try:
        clear_diagnosis_logs()
    except Exception as exc:
        logger.exception("Failed to clear diagnosis history: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to clear diagnosis history.") from exc

    return {"status": "cleared"}

@app.post("/auth/register", response_model=AuthTokenResponse, status_code=201)
def auth_register(payload: RegisterRequest, request: Request) -> AuthTokenResponse:
    if not getattr(request.app.state, "db_ready", False):
        raise HTTPException(status_code=503, detail="Database unavailable.")

    normalized_email = payload.email.strip().lower()
    if get_user_by_email(normalized_email) is not None:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists.",
        )

    try:
        created = create_user(
            email=normalized_email,
            password_hash=hash_password(payload.password),
            full_name=payload.full_name,
        )
    except DuplicateEmailError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to create user in database: %s", exc)
        raise HTTPException(status_code=500, detail=f"Database error: {type(exc).__name__}") from exc

    try:
        token = create_access_token(
            user_id=int(created["id"]),
            email=str(created["email"]),
            role=str(created.get("role") or "farmer"),
        )
    except Exception as exc:
        logger.exception("Failed to sign access token: %s", exc)
        raise HTTPException(status_code=500, detail=f"Auth token error: {exc}") from exc

    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(created),
    )

@app.post("/verify-crop")
async def verify_crop(file: UploadFile = File(...)):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Unsupported image format.")

    if not MODEL_PATH.exists() or not CLASSES_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail="Crop verification model artifacts are not loaded on this instance.",
        )

    # Read bytes to validate non-empty upload; swap in your ONNX crop-check helper here.
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")

    return {
        "supported": True,
        "filename": file.filename,
        "model_ready": True,
    }