from collections.abc import Mapping
from functools import lru_cache
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from .common import (
    CONTRACT_VERSION,
    CROP_FEATURES,
    PEST_FEATURES,
    runtime_versions,
    sha256_file,
    task_model_dir,
)
from ..input_validation import clamp_sensor_features


FEATURES_BY_TASK = {
    "crop_recommendation": CROP_FEATURES,
    "pest_prediction": PEST_FEATURES,
}


@lru_cache(maxsize=2)
def _load_model(task: str):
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

    expected_packages = manifest["runtime_versions"]["packages"]
    installed_packages = runtime_versions()["packages"]
    mismatched_packages = {
        package: (expected, installed_packages.get(package))
        for package, expected in expected_packages.items()
        if installed_packages.get(package) != expected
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
        raise ValueError("Saved training statistics do not match the live feature order.")
    return model, class_labels, feature_statistics


def predict(
    task: str, features: Mapping[str, float | int]
) -> dict[str, Any]:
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

    numeric_features = {}
    for name in expected_features:
        value = features[name]
        if value is None:
            raise ValueError(f"Feature {name!r} is required and cannot be None.")
        try:
            numeric_value = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"Feature {name!r} must be numeric.") from error
        if not np.isfinite(numeric_value):
            raise ValueError(f"Feature {name!r} must be finite.")
        numeric_features[name] = numeric_value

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
