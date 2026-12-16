from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
import sys
from threading import Lock
import time
from typing import Any, Dict, List, Optional, Tuple

if __package__ in (None, ""):
    _PROJECT_ROOT = Path(__file__).resolve().parents[3]
    if str(_PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(_PROJECT_ROOT))
    __package__ = "backend.ml_engine.ensemble"

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from .common import (
    CONTRACT_VERSION,
    CROP_FEATURES,
    MODEL_NAMES,
    PEST_FEATURES,
    runtime_versions,
    sha256_file,
    task_model_dir,
)
from ..input_validation import clamp_sensor_features, detect_distribution_anomalies


FEATURES_BY_TASK = {
    "crop_recommendation": CROP_FEATURES,
    "pest_prediction": PEST_FEATURES,
}

# Maps user-friendly / API sensor field names to canonical training feature names
SENSOR_INPUT_ALIASES: Dict[str, tuple[str, ...]] = {
    "nitrogen_mgkg": ("nitrogen_mgkg", "N", "n", "nitrogen"),
    "phosphorus_mgkg": ("phosphorus_mgkg", "P", "p", "phosphorus"),
    "potassium_mgkg": ("potassium_mgkg", "K", "k", "potassium"),
    "ph": ("ph", "pH", "Soil_pH", "soil_ph"),
    "temperature_c": ("temperature_c", "temperature", "Temp", "temp"),
    "humidity_pct": ("humidity_pct", "humidity", "Humidity"),
    "rainfall_mm": ("rainfall_mm", "rainfall", "Rainfall"),
    "Moisture": ("Moisture", "moisture", "soil_moisture"),
    "water_depletion": ("water_depletion", "D"),
}

TRUTH_TABLE_FLAG_ALIASES: Dict[str, tuple[str, ...]] = {
    "N_REQUIREMENT_CONFIRMED": ("N_REQUIREMENT_CONFIRMED", "n_requirement_confirmed"),
    "P_REQUIREMENT_CONFIRMED": ("P_REQUIREMENT_CONFIRMED", "p_requirement_confirmed"),
    "K_REQUIREMENT_CONFIRMED": ("K_REQUIREMENT_CONFIRMED", "k_requirement_confirmed"),
    "IRRIGATION_REQUIRED": ("IRRIGATION_REQUIRED", "irrigation_required"),
    "WATERLOGGING_RISK": ("WATERLOGGING_RISK", "waterlogging_risk"),
    "ACIDITY_CONFIRMED": ("ACIDITY_CONFIRMED", "acidity_confirmed"),
    "ALKALINITY_CONFIRMED": ("ALKALINITY_CONFIRMED", "alkalinity_confirmed"),
    "DISEASE_CONFIRMED": ("DISEASE_CONFIRMED", "disease_confirmed"),
    "REGISTERED_TREATMENT_AVAILABLE": (
        "REGISTERED_TREATMENT_AVAILABLE",
        "registered_treatment_available",
    ),
}

_MODEL_CACHE_LOCK = Lock()
_MODEL_CACHE: Dict[str, Dict[str, Any]] = {}


def _json_safe_value(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, np.ndarray):
        return [_json_safe_value(item) for item in value.tolist()]
    if isinstance(value, dict):
        return {str(k): _json_safe_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe_value(item) for item in value]
    return value


def _load_artifacts(task: str) -> Dict[str, Any]:
    if task not in FEATURES_BY_TASK:
        raise ValueError(
            f"Unknown task {task!r}; choose one of {tuple(FEATURES_BY_TASK)}."
        )

    with _MODEL_CACHE_LOCK:
        cached = _MODEL_CACHE.get(task)
        if cached is not None:
            return cached

        model_dir = task_model_dir(task)
        model_path = model_dir / "ensemble_model.joblib"
        manifest_path = model_dir / "artifact_manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Artifact manifest is missing: {manifest_path}.")
        with manifest_path.open(encoding="utf-8") as file:
            manifest = json.load(file)
        if manifest.get("contract_version") != CONTRACT_VERSION:
            raise ValueError(
                f"Unsupported contract version in {manifest_path}: "
                f"{manifest.get('contract_version')!r}."
            )
        if manifest.get("task") != task:
            raise ValueError(f"Artifact manifest task does not match {task!r}.")
        if manifest.get("feature_order") != FEATURES_BY_TASK[task]:
            raise ValueError(
                f"Feature order in {manifest_path} does not match the live input schema."
            )
        preprocessing = manifest.get("preprocessing", {})
        if preprocessing.get("imputer") != "SimpleImputer(strategy='median')":
            raise ValueError("Artifact manifest specifies an unsupported imputer.")
        if preprocessing.get("scaler") != "StandardScaler":
            raise ValueError("Artifact manifest specifies an unsupported scaler.")

        required_artifacts = {
            "ensemble_model.joblib",
            "scaler.joblib",
            "best_parameters.json",
            "evaluation_report.json",
        }
        artifact_hashes = manifest.get("artifacts", {})
        if not required_artifacts.issubset(artifact_hashes):
            raise ValueError(f"Artifact manifest is incomplete: {manifest_path}.")
        for filename, expected_hash in artifact_hashes.items():
            if Path(filename).name != filename:
                raise ValueError(
                    f"Invalid artifact path in {manifest_path}: {filename!r}."
                )
            artifact_path = model_dir / filename
            if not artifact_path.is_file():
                raise FileNotFoundError(f"Artifact is missing: {artifact_path}.")
            if sha256_file(artifact_path) != expected_hash:
                raise ValueError(f"Artifact checksum mismatch: {artifact_path}.")

        inference_packages = {
            "numpy",
            "pandas",
            "scikit-learn",
            "joblib",
            "xgboost",
            "lightgbm",
        }
        expected_packages = manifest["runtime_versions"]["packages"]
        installed_packages = runtime_versions()["packages"]
        mismatched_packages = {
            package: (expected, installed_packages.get(package))
            for package, expected in expected_packages.items()
            if (package in inference_packages or installed_packages.get(package) is not None)
            and installed_packages.get(package) != expected
        }
        if mismatched_packages:
            raise RuntimeError(
                "Installed ML package versions do not match the saved model contract: "
                f"{mismatched_packages}."
            )

        report_path = model_dir / "evaluation_report.json"
        with report_path.open(encoding="utf-8") as file:
            report = json.load(file)
        class_mapping = manifest.get("class_mapping")
        class_labels = report.get("class_labels")
        expected_mapping = {
            str(index): label for index, label in enumerate(class_labels or [])
        }
        if class_mapping != expected_mapping:
            raise ValueError("Saved class mapping and evaluation report do not match.")
        if report.get("features") != FEATURES_BY_TASK[task]:
            raise ValueError("Saved report feature order does not match the live schema.")

        class_names_path = model_dir / "class_names.json"
        if class_names_path.is_file():
            with class_names_path.open(encoding="utf-8") as file:
                saved_class_names = json.load(file)
            if saved_class_names != class_labels:
                raise ValueError(
                    f"{class_names_path} does not match evaluation_report.json class_labels."
                )

        model = joblib.load(model_path)
        preprocessor = model.named_steps["preprocessor"]
        imputer = preprocessor.named_steps["imputer"]
        pipeline_scaler = preprocessor.named_steps["scaler"]
        if imputer.feature_names_in_.tolist() != FEATURES_BY_TASK[task]:
            raise ValueError("Model input feature order does not match the live schema.")
        if imputer.strategy != "median":
            raise ValueError("Saved model does not use the contracted median imputer.")
        classifier = model.named_steps["classifier"]
        if classifier.voting != "soft":
            raise ValueError("Saved model does not use soft voting.")
        classifier_classes = classifier.classes_
        if [int(class_id) for class_id in classifier_classes] != list(
            range(len(class_labels))
        ):
            raise ValueError("Saved class labels do not match the model classes.")
        if not isinstance(pipeline_scaler, StandardScaler):
            raise ValueError("Saved model does not use the contracted StandardScaler.")
        if pipeline_scaler.n_features_in_ != len(FEATURES_BY_TASK[task]):
            raise ValueError("Saved model scaler dimensions do not match the live schema.")
        saved_scaler = joblib.load(model_dir / "scaler.joblib")
        if not isinstance(saved_scaler, StandardScaler):
            raise ValueError("Standalone scaler artifact is not a StandardScaler.")
        if not np.array_equal(saved_scaler.mean_, pipeline_scaler.mean_) or not np.array_equal(
            saved_scaler.scale_, pipeline_scaler.scale_
        ):
            raise ValueError("Standalone scaler does not match the fitted model pipeline.")

        feature_statistics = manifest["training"]["feature_statistics"]
        if list(feature_statistics) != FEATURES_BY_TASK[task]:
            raise ValueError(
                "Saved training statistics do not match the live feature order."
            )

        named_estimators = getattr(classifier, "named_estimators_", {})
        for estimator_name in MODEL_NAMES:
            if estimator_name not in named_estimators:
                raise ValueError(
                    f"Soft-voting ensemble is missing base estimator {estimator_name!r}."
                )

        bundle = {
            "task": task,
            "model": model,
            "preprocessor": preprocessor,
            "scaler": saved_scaler,
            "classifier": classifier,
            "estimators": dict(named_estimators),
            "class_labels": list(class_labels),
            "class_mapping": dict(class_mapping),
            "feature_order": list(FEATURES_BY_TASK[task]),
            "feature_statistics": feature_statistics,
            "manifest": manifest,
        }
        _MODEL_CACHE[task] = bundle
        return bundle


def _load_model(task: str):
    """Cached artifact loader returning (model, class_labels, feature_statistics)."""
    bundle = _load_artifacts(task)
    return bundle["model"], bundle["class_labels"], bundle["feature_statistics"]


def get_loaded_ensemble_artifacts(task: str = "crop_recommendation") -> Dict[str, Any]:
    """Return cached ensemble model, base estimators, scaler, and metadata."""
    return _load_artifacts(task)


def clear_model_cache() -> None:
    """Clear the cached ensemble artifacts (primarily for testing)."""
    with _MODEL_CACHE_LOCK:
        _MODEL_CACHE.clear()


def _parse_finite_number(value: Any, name: str) -> float:
    if value is None or isinstance(value, bool):
        raise ValueError(f"Feature {name!r} is required and must be a finite number.")
    try:
        numeric_value = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"Feature {name!r} must be numeric.") from error
    if not np.isfinite(numeric_value):
        raise ValueError(f"Feature {name!r} must be finite.")
    return numeric_value


def _resolve_sensor_inputs(
    sensor_data: Mapping[str, Any], expected_features: List[str]
) -> Tuple[Dict[str, float], Dict[str, float], Dict[str, Any]]:
    """Extract canonical model inputs, optional extra sensor readings, and rule flags."""
    if hasattr(sensor_data, "model_dump"):
        raw = sensor_data.model_dump()
    elif isinstance(sensor_data, Mapping):
        raw = dict(sensor_data)
    else:
        raise TypeError("sensor_data must be a dictionary or mapping.")

    model_inputs: Dict[str, float] = {}
    missing: List[str] = []
    for canonical_name in expected_features:
        aliases = SENSOR_INPUT_ALIASES.get(canonical_name, (canonical_name,))
        matched_key = next((k for k in aliases if k in raw), None)
        if matched_key is None or raw[matched_key] is None:
            missing.append(canonical_name)
            continue
        model_inputs[canonical_name] = _parse_finite_number(
            raw[matched_key], matched_key
        )

    if missing:
        raise ValueError(
            f"Missing required sensor feature(s): {', '.join(missing)}."
        )

    extra_sensors: Dict[str, float] = {}
    for extra_key in ("Moisture", "water_depletion"):
        aliases = SENSOR_INPUT_ALIASES.get(extra_key, (extra_key,))
        matched_key = next((k for k in aliases if k in raw and raw[k] is not None), None)
        if matched_key is not None:
            extra_sensors[extra_key] = _parse_finite_number(raw[matched_key], matched_key)

    rule_flags: Dict[str, Any] = {}
    for flag_name, aliases in TRUTH_TABLE_FLAG_ALIASES.items():
        for alias in aliases:
            if alias in raw:
                rule_flags[flag_name] = raw[alias]
                break

    return model_inputs, extra_sensors, rule_flags


def predict(
    task: str, features: Mapping[str, float | int]
) -> dict[str, Any]:
    """Strict canonical-key ensemble prediction used by evaluation benchmarks."""
    if task not in FEATURES_BY_TASK:
        raise ValueError(
            f"Unknown task {task!r}; choose one of {tuple(FEATURES_BY_TASK)}."
        )
    expected_features = FEATURES_BY_TASK[task]
    missing = set(expected_features).difference(features)
    unexpected = set(features).difference(expected_features)
    if missing or unexpected:
        raise ValueError(
            f"Invalid feature keys; missing={sorted(missing)}, "
            f"unexpected={sorted(unexpected)}."
        )

    numeric_features = {
        name: _parse_finite_number(features[name], name)
        for name in expected_features
    }

    numeric_features, clamp_warnings = clamp_sensor_features(
        numeric_features, expected_features
    )
    model, class_labels, feature_statistics = _load_model(task)
    distribution_warnings = list(clamp_warnings)
    for name in expected_features:
        value = numeric_features[name]
        statistics = feature_statistics[name]
        if value < statistics["percentile_01"] or value > statistics["percentile_99"]:
            distribution_warnings.append(
                f"{name}={value:g} is outside the training 1st-99th percentile "
                f"range [{statistics['percentile_01']:g}, "
                f"{statistics['percentile_99']:g}]."
            )

    row = pd.DataFrame([numeric_features], columns=expected_features)
    probabilities = model.predict_proba(row)[0]
    classifier = model.named_steps["classifier"]
    predicted_index = int(np.argmax(probabilities))
    class_id = int(classifier.classes_[predicted_index])
    confidence = float(probabilities[predicted_index])
    return {
        "task": task,
        "prediction": class_labels[class_id],
        "confidence": confidence,
        "confidence_percent": round(confidence * 100, 2),
        "distribution_warnings": distribution_warnings,
    }


def predict_sensor_diagnosis(
    sensor_data: Mapping[str, Any],
    task: str = "crop_recommendation",
    include_shap: bool = False,
    include_rules: bool = False,
    thresholds: Optional[Dict[str, float]] = None,
    top_k_shap: int = 5,
) -> Dict[str, Any]:
    """Run validated tabular ensemble inference with optional SHAP & truth-table XAI."""
    start = time.perf_counter()

    bundle = _load_artifacts(task)
    expected_features: List[str] = bundle["feature_order"]
    model = bundle["model"]
    scaler = bundle["scaler"]
    classifier = bundle["classifier"]
    class_labels: List[str] = bundle["class_labels"]
    feature_statistics: Dict[str, Dict[str, float]] = bundle["feature_statistics"]

    original_model_inputs, extra_sensors, rule_flags = _resolve_sensor_inputs(
        sensor_data, expected_features
    )

    combined_to_validate = {**original_model_inputs, **extra_sensors}
    validation_order = list(expected_features) + list(extra_sensors.keys())
    sanitized_all, clamp_warnings = clamp_sensor_features(
        combined_to_validate, validation_order
    )

    clamped_features = [
        name
        for name in validation_order
        if sanitized_all[name] != combined_to_validate[name]
    ]

    validated_model_inputs = {
        name: float(sanitized_all[name]) for name in expected_features
    }
    validated_all_inputs = {
        name: float(sanitized_all[name]) for name in validation_order
    }

    z_anomalies = detect_distribution_anomalies(
        validated_model_inputs,
        expected_features,
        model=model,
        scaler=scaler,
    )
    percentile_anomalies: List[str] = []
    for name in expected_features:
        value = validated_model_inputs[name]
        stats = feature_statistics[name]
        if value < stats["percentile_01"] or value > stats["percentile_99"]:
            percentile_anomalies.append(
                f"{name}={value:g} is outside the training 1st-99th percentile "
                f"range [{stats['percentile_01']:g}, {stats['percentile_99']:g}]."
            )

    anomalies = list(dict.fromkeys([*z_anomalies, *percentile_anomalies]))
    warnings = list(dict.fromkeys([*clamp_warnings, *anomalies]))

    row = pd.DataFrame([validated_model_inputs], columns=expected_features)
    raw_probs = np.asarray(model.predict_proba(row)[0], dtype=float).ravel()
    if raw_probs.size != len(class_labels) or not np.all(np.isfinite(raw_probs)):
        raise RuntimeError("Ensemble model returned invalid probability values.")

    class_id_list = [int(cid) for cid in classifier.classes_]
    probabilities = {
        str(class_labels[cid]): round(float(prob), 6)
        for cid, prob in sorted(
            zip(class_id_list, raw_probs),
            key=lambda item: item[1],
            reverse=True,
        )
    }

    best_pos = int(np.argmax(raw_probs))
    best_class_id = class_id_list[best_pos]
    predicted_label = str(class_labels[best_class_id])
    confidence = float(raw_probs[best_pos])

    response: Dict[str, Any] = {
        "task": task,
        "predicted_label": predicted_label,
        "confidence": round(confidence, 6),
        "probabilities": probabilities,
        "original_inputs": {k: float(v) for k, v in combined_to_validate.items()},
        "validated_inputs": validated_all_inputs,
        "validation": {
            "is_valid": len(clamped_features) == 0,
            "clamped_features": clamped_features,
            "anomalies": anomalies,
            "warnings": warnings,
        },
        "feature_order": expected_features,
    }

    if include_shap:
        if task != "crop_recommendation":
            response["shap"] = {
                "available": False,
                "error": f"SHAP explainer is configured only for crop_recommendation, not {task!r}.",
                "top_features": [],
                "feature_contributions": {},
            }
        else:
            try:
                from backend.xai_rules.ensemble_shap import get_ensemble_shap_explainer

                explainer = get_ensemble_shap_explainer(model=model)
                feature_vec = [validated_model_inputs[name] for name in expected_features]
                shap_res = explainer.explain(feature_vec, top_k=top_k_shap)
                response["shap"] = {
                    "available": True,
                    "predicted_class": shap_res["prediction"],
                    "base_value": float(shap_res["base_value"]),
                    "top_features": _json_safe_value(shap_res["top_drivers"]),
                    "feature_contributions": _json_safe_value(
                        shap_res["feature_contributions"]
                    ),
                    "additivity_error": float(shap_res["additivity_error"]),
                }
            except Exception as exc:
                response["shap"] = {
                    "available": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "top_features": [],
                    "feature_contributions": {},
                }

    if include_rules:
        from backend.xai_rules.truth_table import evaluate_all_rules

        rule_inputs: Dict[str, Any] = {
            "N": validated_model_inputs.get("nitrogen_mgkg"),
            "P": validated_model_inputs.get("phosphorus_mgkg"),
            "K": validated_model_inputs.get("potassium_mgkg"),
            "Soil_pH": validated_model_inputs.get("ph"),
            "Temp": validated_model_inputs.get("temperature_c"),
            "Humidity": validated_model_inputs.get("humidity_pct"),
            "Moisture": validated_all_inputs.get("Moisture"),
            "water_depletion": validated_all_inputs.get("water_depletion"),
            **rule_flags,
        }
        response["rules"] = _json_safe_value(
            evaluate_all_rules(rule_inputs, thresholds=thresholds)
        )

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    response["inference_time_ms"] = round(elapsed_ms, 3)
    return _json_safe_value(response)


if __name__ == "__main__":
    sample_sensor_input = {
        "N": 90,
        "P": 42,
        "K": 43,
        "pH": 6.5,
        "temperature": 25.5,
        "humidity": 80,
        "moisture": 60,
        "rainfall": 200,
    }

    clear_model_cache()
    t0 = time.perf_counter()
    cold_result = predict_sensor_diagnosis(sample_sensor_input)
    cold_wall_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    t1 = time.perf_counter()
    warm_result = predict_sensor_diagnosis(sample_sensor_input)
    warm_wall_ms = round((time.perf_counter() - t1) * 1000.0, 3)

    t2 = time.perf_counter()
    full_xai_result = predict_sensor_diagnosis(
        sample_sensor_input, include_shap=True, include_rules=True
    )
    xai_wall_ms = round((time.perf_counter() - t2) * 1000.0, 3)

    print(f"Cold-start tabular inference time: {cold_wall_ms} ms")
    print(f"Warm tabular inference time: {warm_wall_ms} ms")
    print(f"Combined prediction + SHAP + truth-table time: {xai_wall_ms} ms")
    print(json.dumps(full_xai_result, indent=2))
