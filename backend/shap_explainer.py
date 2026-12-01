from typing import Any, List
import numpy as np

from backend.schemas import ShapDriver


def compute_shap_drivers(
    payload: Any,
    model: Any,
    scaler: Any,
    feature_order: List[str],
    explainer: Any,
    top_k: int = 5,
    class_index: int = 0,
) -> List[ShapDriver]:
    """Compute top-k SHAP feature drivers sorted by absolute impact."""
    row = [float(getattr(payload, feat)) for feat in feature_order]
    X = np.array([row], dtype=float)
    if scaler is not None:
        X = scaler.transform(X)

    shap_values = explainer.shap_values(X)

    if isinstance(shap_values, list):
        idx = min(max(class_index, 0), len(shap_values) - 1)
        vals = np.asarray(shap_values[idx])[0]
    else:
        arr = np.asarray(shap_values)
        if arr.ndim == 3:
            idx = min(max(class_index, 0), arr.shape[-1] - 1)
            vals = arr[0, :, idx]
        else:
            vals = arr[0]

    drivers = [
        ShapDriver(feature=feat, impact=round(float(val), 4))
        for feat, val in zip(feature_order, vals)
    ]
    drivers.sort(key=lambda d: abs(d.impact), reverse=True)
    return drivers[:top_k]