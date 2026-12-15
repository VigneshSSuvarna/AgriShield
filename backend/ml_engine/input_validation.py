from collections.abc import Mapping, Sequence
from typing import Any, Dict, List, Tuple

import numpy as np


SENSOR_BOUNDS: Dict[str, Tuple[float, float]] = {
    "N": (0.0, 500.0),
    "nitrogen_mgkg": (0.0, 500.0),
    "P": (0.0, 500.0),
    "phosphorus_mgkg": (0.0, 500.0),
    "K": (0.0, 500.0),
    "potassium_mgkg": (0.0, 500.0),
    "Soil_pH": (0.0, 14.0),
    "ph": (0.0, 14.0),
    "Temp": (-30.0, 70.0),
    "temperature_c": (-30.0, 70.0),
    "Humidity": (0.0, 100.0),
    "humidity_pct": (0.0, 100.0),
    "Moisture": (0.0, 100.0),
    "Rainfall": (0.0, 5000.0),
    "rainfall_mm": (0.0, 5000.0),
}


def clamp_sensor_features(
    features: Mapping[str, Any], feature_order: Sequence[str]
) -> Tuple[Dict[str, Any], List[str]]:
    sanitized = dict(features)
    warnings: List[str] = []

    for name in feature_order:
        bounds = SENSOR_BOUNDS.get(name)
        if bounds is None or name not in features:
            continue

        value = float(features[name])
        lower, upper = bounds
        clamped_value = min(max(value, lower), upper)
        sanitized[name] = clamped_value
        if clamped_value != value:
            warnings.append(
                f"{name}={value:g} is outside the supported sensor range "
                f"[{lower:g}, {upper:g}] and was clamped to {clamped_value:g}."
            )

    return sanitized, warnings


def detect_distribution_anomalies(
    features: Mapping[str, Any],
    feature_order: Sequence[str],
    model: Any,
    scaler: Any,
    z_score_threshold: float = 3.0,
) -> List[str]:
    fitted_scaler = scaler
    model_steps = getattr(model, "named_steps", {})
    preprocessor = model_steps.get("preprocessor") if hasattr(model_steps, "get") else None
    if fitted_scaler is None and preprocessor is not None:
        preprocessing_steps = getattr(preprocessor, "named_steps", {})
        if hasattr(preprocessing_steps, "get"):
            fitted_scaler = preprocessing_steps.get("scaler")

    means = getattr(fitted_scaler, "mean_", None)
    scales = getattr(fitted_scaler, "scale_", None)
    if means is None or scales is None or len(means) != len(feature_order):
        return []

    warnings: List[str] = []
    anomalous_features = []
    for index, name in enumerate(feature_order):
        scale = float(scales[index])
        if not np.isfinite(scale) or scale <= 0:
            continue
        value = float(features[name])
        z_score = (value - float(means[index])) / scale
        if abs(z_score) > z_score_threshold:
            anomalous_features.append(name)
            warnings.append(
                f"{name}={value:g} is outside the model's typical training "
                f"distribution (z-score {z_score:.1f})."
            )

    if len(anomalous_features) > 1:
        warnings.append(
            "Multiple sensor features are jointly outside the model's typical "
            "range; treat this prediction as low reliability."
        )
    return warnings
