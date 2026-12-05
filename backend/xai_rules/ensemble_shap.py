
from pathlib import Path
import json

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
    "rainfall_mm"
]


class EnsembleSHAP:

    def __init__(self, background_size=30, model=None):

        self.model = (
    model if model is not None
    else joblib.load(
        MODEL_DIR / "ensemble_model.joblib"
    )
)
        with open(
            MODEL_DIR / "artifact_manifest.json",
            encoding="utf-8"
        ) as file:
            manifest = json.load(file)

        self.class_mapping = manifest["class_mapping"]

        dataset = pd.read_csv(DATASET_PATH)

        crop_data = dataset[
            dataset["source"] == "Kaggle crop recommendation"
        ]

        background = crop_data[FEATURES].dropna()

        background = background.sample(
            n=min(background_size, len(background)),
            random_state=42
        )

        self.explainer = shap.Explainer(
            self.predict_proba,
            background,
            algorithm="exact",
            feature_names=FEATURES
        )

    def predict_proba(self, values):

        frame = pd.DataFrame(
            values,
            columns=FEATURES
        )

        return self.model.predict_proba(frame)

    def explain(self, sensor_values, top_k=3):

        frame = pd.DataFrame(
            [sensor_values],
            columns=FEATURES
        )

        probabilities = self.predict_proba(frame)[0]

        class_index = int(np.argmax(probabilities))

        class_id = self.model.classes_[class_index]

        prediction = self.class_mapping[str(class_id)]

        explanation = self.explainer(frame)

        impacts = explanation.values[0, :, class_index]

        base_value = float(
            explanation.base_values[0, class_index]
        )

        drivers = []

        for feature, value, impact in zip(
            FEATURES,
            sensor_values,
            impacts
        ):
            drivers.append({
                "feature": feature,
                "value": float(value),
                "impact": float(impact)
            })

        drivers.sort(
            key=lambda item: abs(item["impact"]),
            reverse=True
        )

        reconstructed = base_value + float(np.sum(impacts))

        return {
            "prediction": prediction,
            "confidence": float(probabilities[class_index]),
            "base_value": base_value,
            "top_drivers": drivers[:top_k],
            "all_drivers": drivers,
            "reconstructed_probability": reconstructed,
            "additivity_error": abs(
                reconstructed - probabilities[class_index]
            )
        }


if __name__ == "__main__":

    engine = EnsembleSHAP()

    sample = [90, 42, 43, 25, 80, 6.5, 200]

    result = engine.explain(sample)

    print(json.dumps(result, indent=4))
