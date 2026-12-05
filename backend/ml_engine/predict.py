from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ALLOWED_THREE_CROP_TOKENS = ("tomato", "potato", "corn", "maize")


def _filter_three_crop_probabilities(
    probabilities: Dict[str, float],
) -> Dict[str, float]:
    filtered = {
        label: prob
        for label, prob in probabilities.items()
        if any(token in label.lower() for token in ALLOWED_THREE_CROP_TOKENS)
    }
    if not filtered:
        return probabilities

    total = sum(filtered.values())
    if total > 0:
        return {
            label: round(prob / total, 4)
            for label, prob in filtered.items()
        }
    return filtered


def predict_sensor_diagnosis(
    payload: Any,
    model: Any,
    scaler: Any,
    feature_order: List[str],
    class_names: Optional[List[str]] = None,
) -> Tuple[str, Dict[str, float]]:

    row = [
        float(getattr(payload, feat))
        for feat in feature_order
    ]

    X = np.array([row], dtype=float)

    # Use the original training feature names.
    model_features = getattr(
        model, "feature_names_in_", None
    )

    if isinstance(model_features, (list, tuple, np.ndarray, pd.Index)):
        if len(model_features) != len(feature_order):
            raise ValueError("Model feature count mismatch")

        X = pd.DataFrame(
            X,
            columns=list(model_features)
        )

    # Avoid double scaling when preprocessing
    # is already included in the trained pipeline.
    has_preprocessor = (
        isinstance(getattr(model, "named_steps", None), dict)
        and "preprocessor" in model.named_steps
    )

    if scaler is not None and not has_preprocessor:
        X = scaler.transform(X)

    if hasattr(model, "predict_proba"):

        raw_probs = np.asarray(
            model.predict_proba(X)[0],
            dtype=float
        ).ravel()

        if (
            raw_probs.size == 0
            or not np.all(np.isfinite(raw_probs))
        ):
            raise ValueError("Invalid model probabilities")

        if class_names and len(class_names) == len(raw_probs):
            labels = [str(c) for c in class_names]

        elif (
            hasattr(model, "classes_")
            and len(model.classes_) == len(raw_probs)
        ):
            labels = [str(c) for c in model.classes_]

        else:
            labels = [
                f"Class_{i}"
                for i in range(len(raw_probs))
            ]

        probabilities = {
            label: round(float(prob), 4)
            for label, prob in zip(labels, raw_probs)
        }

        scoped_probs = _filter_three_crop_probabilities(probabilities)
        best_label = max(scoped_probs, key=lambda k: scoped_probs[k])

        return best_label, scoped_probs

    raw_pred = model.predict(X)

    pred_label = str(raw_pred[0])

    return pred_label, {pred_label: 1.0}