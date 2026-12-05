
from typing import Any, List

import numpy as np

from backend.schemas import ShapDriver
from backend.xai_rules.ensemble_shap import EnsembleSHAP


def compute_shap_drivers(
    payload: Any,
    model: Any,
    scaler: Any,
    feature_order: List[str],
    explainer: Any,
    top_k: int = 5,
    class_index: int = 0
) -> List[ShapDriver]:

    row = [
        float(getattr(payload, feat))
        for feat in feature_order
    ]

    # Full ensemble SHAP
    if isinstance(explainer, EnsembleSHAP):

        expected_order = [
            "N", "P", "K", "Temp",
            "Humidity", "Soil_pH", "Rainfall"
        ]

        if feature_order != expected_order:
            raise ValueError("Incorrect ensemble feature order")

        result = explainer.explain(
            row,
            top_k=top_k
        )

        return [
            ShapDriver(
                feature=driver["feature"],
                impact=round(driver["impact"], 4)
            )
            for driver in result["top_drivers"]
        ]

    # Legacy SHAP compatibility
    X = np.array([row], dtype=float)

    if scaler is not None:
        X = scaler.transform(X)

    shap_values = explainer.shap_values(X)

    if isinstance(shap_values, list):
        vals = np.asarray(
            shap_values[class_index]
        )[0]

    else:
        arr = np.asarray(shap_values)

        if arr.ndim == 3:
            vals = arr[0, :, class_index]
        else:
            vals = arr[0]

    drivers = [
        ShapDriver(
            feature=feat,
            impact=round(float(val), 4)
        )
        for feat, val in zip(feature_order, vals)
    ]

    drivers.sort(
        key=lambda d: abs(d.impact),
        reverse=True
    )

    return drivers[:top_k]
