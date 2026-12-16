import json
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Mapping, Sequence

import joblib
import numpy as np
import pandas as pd
import shap


ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "models" / "ensemble" / "crop_recommendation"
DATASET_PATH = ROOT / "data" / "processed" / "processed_crop_pest.csv"

FEATURES = [
    "nitrogen_mgkg",
    "phosphorus_mgkg",
    "potassium_mgkg",
    "temperature_c",
    "humidity_pct",
    "ph",
    "rainfall_mm",
]

FEATURE_ALIASES: Dict[str, tuple[str, ...]] = {
    "nitrogen_mgkg": ("nitrogen_mgkg", "N", "n", "nitrogen"),
    "phosphorus_mgkg": ("phosphorus_mgkg", "P", "p", "phosphorus"),
    "potassium_mgkg": ("potassium_mgkg", "K", "k", "potassium"),
    "temperature_c": ("temperature_c", "temperature", "Temp", "temp"),
    "humidity_pct": ("humidity_pct", "humidity", "Humidity"),
    "ph": ("ph", "pH", "Soil_pH", "soil_ph"),
    "rainfall_mm": ("rainfall_mm", "rainfall", "Rainfall"),
}

_SHAP_CACHE_LOCK = Lock()
_SHAP_CACHE: Dict[tuple[int, int], "EnsembleSHAP"] = {}


def _extract_feature_vector(sensor_values: Any) -> List[float]:
    if isinstance(sensor_values, Mapping):
        vector: List[float] = []
        for feat in FEATURES:
            found = None
            for alias in FEATURE_ALIASES[feat]:
                if alias in sensor_values and sensor_values[alias] is not None:
                    found = sensor_values[alias]
                    break
            if found is None or isinstance(found, bool):
                raise ValueError(f"Missing or invalid SHAP input feature: {feat}")
            val = float(found)
            if not np.isfinite(val):
                raise ValueError(f"Non-finite SHAP input feature: {feat}")
            vector.append(val)
        return vector

    if isinstance(sensor_values, Sequence) and not isinstance(sensor_values, (str, bytes)):
        if len(sensor_values) != len(FEATURES):
            raise ValueError(
                f"Expected {len(FEATURES)} features in order {FEATURES}, got {len(sensor_values)}."
            )
        vector = [float(v) for v in sensor_values]
        if not all(np.isfinite(v) for v in vector):
            raise ValueError("SHAP input vector contains non-finite values.")
        return vector

    raise TypeError("sensor_values must be a sequence or mapping of sensor readings.")


def _extract_class_impacts_and_base(
    explanation: Any, class_index: int, n_features: int
) -> tuple[np.ndarray, float]:
    values = getattr(explanation, "values", explanation)
    base_values = getattr(explanation, "base_values", 0.0)

    if isinstance(values, list):
        arr = np.asarray(values[class_index], dtype=float)
        impacts = arr[0] if arr.ndim >= 2 else arr
    else:
        arr = np.asarray(values, dtype=float)
        if arr.ndim == 3:
            impacts = arr[0, :, class_index]
        elif arr.ndim == 2:
            if arr.shape[0] == 1 and arr.shape[1] == n_features:
                impacts = arr[0]
            elif arr.shape[0] == n_features:
                impacts = arr[:, class_index]
            else:
                impacts = arr[0]
        elif arr.ndim == 1 and arr.shape[0] == n_features:
            impacts = arr
        else:
            raise ValueError(f"Unsupported SHAP output shape: {arr.shape}")

    if isinstance(base_values, list):
        b_arr = np.asarray(base_values[class_index], dtype=float).ravel()
        base_value = float(b_arr[0])
    else:
        b_arr = np.asarray(base_values, dtype=float)
        if b_arr.ndim == 2:
            base_value = float(
                b_arr[0, class_index] if b_arr.shape[1] > class_index else b_arr[0, 0]
            )
        elif b_arr.ndim == 1:
            base_value = float(b_arr[class_index] if b_arr.size > class_index else b_arr[0])
        else:
            base_value = float(b_arr)

    impacts_1d = np.asarray(impacts, dtype=float).ravel()
    if impacts_1d.shape[0] != n_features or not np.all(np.isfinite(impacts_1d)):
        raise RuntimeError("SHAP produced invalid feature contribution values.")
    if not np.isfinite(base_value):
        raise RuntimeError("SHAP produced a non-finite base value.")

    return impacts_1d, base_value


class EnsembleSHAP:
    def __init__(self, background_size: int = 30, model: Any = None) -> None:
        self.model = (
            model
            if model is not None
            else joblib.load(MODEL_DIR / "ensemble_model.joblib")
        )
        with open(MODEL_DIR / "artifact_manifest.json", encoding="utf-8") as file:
            manifest = json.load(file)

        self.class_mapping: Dict[str, str] = manifest["class_mapping"]

        dataset = pd.read_csv(DATASET_PATH)
        crop_data = dataset[dataset["source"] == "Kaggle crop recommendation"]
        background = crop_data[FEATURES].dropna()
        background = background.sample(
            n=min(background_size, len(background)),
            random_state=42,
        )

        self.explainer = shap.Explainer(
            self.predict_proba,
            background,
            algorithm="exact",
            feature_names=FEATURES,
        )

    def predict_proba(self, values: Any) -> np.ndarray:
        frame = pd.DataFrame(values, columns=FEATURES)
        return self.model.predict_proba(frame)

    def explain(self, sensor_values: Any, top_k: int = 3) -> Dict[str, Any]:
        vector = _extract_feature_vector(sensor_values)
        frame = pd.DataFrame([vector], columns=FEATURES)

        probabilities = np.asarray(self.predict_proba(frame)[0], dtype=float).ravel()
        class_index = int(np.argmax(probabilities))

        classes = getattr(self.model, "classes_", None)
        if classes is not None and len(classes) == len(probabilities):
            class_id = classes[class_index]
        else:
            class_id = class_index
        prediction = str(self.class_mapping.get(str(class_id), str(class_id)))

        explanation = self.explainer(frame)
        impacts, base_value = _extract_class_impacts_and_base(
            explanation, class_index, len(FEATURES)
        )

        drivers: List[Dict[str, Any]] = []
        feature_contributions: Dict[str, float] = {}
        for feature, value, impact in zip(FEATURES, vector, impacts):
            impact_val = float(impact)
            feature_contributions[feature] = round(impact_val, 6)
            drivers.append(
                {
                    "feature": feature,
                    "value": float(value),
                    "impact": impact_val,
                }
            )

        drivers.sort(key=lambda item: abs(item["impact"]), reverse=True)
        reconstructed = float(base_value + float(np.sum(impacts)))
        target_prob = float(probabilities[class_index])

        return {
            "prediction": prediction,
            "class_index": class_index,
            "confidence": target_prob,
            "base_value": float(base_value),
            "top_drivers": drivers[: max(1, int(top_k))],
            "all_drivers": drivers,
            "feature_contributions": feature_contributions,
            "reconstructed_probability": reconstructed,
            "additivity_error": float(abs(reconstructed - target_prob)),
        }


def get_ensemble_shap_explainer(
    model: Any = None, background_size: int = 30
) -> EnsembleSHAP:
    """Return a cached thread-safe EnsembleSHAP explainer instance."""
    cache_key = (id(model) if model is not None else 0, int(background_size))
    with _SHAP_CACHE_LOCK:
        cached = _SHAP_CACHE.get(cache_key)
        if cached is not None:
            return cached
        explainer = EnsembleSHAP(background_size=background_size, model=model)
        _SHAP_CACHE[cache_key] = explainer
        return explainer


def clear_ensemble_shap_cache() -> None:
    with _SHAP_CACHE_LOCK:
        _SHAP_CACHE.clear()


if __name__ == "__main__":
    engine = EnsembleSHAP()
    sample = [90, 42, 43, 25, 80, 6.5, 200]
    result = engine.explain(sample)
    print(json.dumps(result, indent=4))
