from collections.abc import Mapping
from functools import lru_cache
import json
from typing import Any

import joblib
import numpy as np
import pandas as pd

from .common import CROP_FEATURES, PEST_FEATURES, task_model_dir


FEATURES_BY_TASK = {
    "crop_recommendation": CROP_FEATURES,
    "pest_prediction": PEST_FEATURES,
}


@lru_cache(maxsize=2)
def _load_model(task: str):
    model_path = task_model_dir(task) / "ensemble_model.joblib"
    if not model_path.is_file():
        raise FileNotFoundError(f"Ensemble model is missing: {model_path}.")
    report_path = model_path.parent / "evaluation_report.json"
    if not report_path.is_file():
        raise FileNotFoundError(f"Model metadata is missing: {report_path}.")
    with report_path.open(encoding="utf-8") as file:
        class_labels = json.load(file)["class_labels"]
    return joblib.load(model_path), class_labels


def predict(
    task: str, features: Mapping[str, float | int | None]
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
            numeric_features[name] = np.nan
            continue
        try:
            numeric_value = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"Feature {name!r} must be numeric.") from error
        if not np.isfinite(numeric_value):
            raise ValueError(f"Feature {name!r} must be finite or None.")
        numeric_features[name] = numeric_value

    model, class_labels = _load_model(task)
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
    }
