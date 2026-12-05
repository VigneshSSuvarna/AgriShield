import argparse
import hashlib
import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from sklearn.model_selection import train_test_split


ROOT = Path(__file__).resolve().parents[2]

MODEL_DIR = ROOT / "models" / "ensemble" / "crop_recommendation"

DATASET_PATH = (
    ROOT / "data" / "processed" / "processed_crop_pest.csv"
)

OUTPUT_DIR = Path(__file__).resolve().parent / "plots"

FEATURES = [
    "nitrogen_mgkg",
    "phosphorus_mgkg",
    "potassium_mgkg",
    "temperature_c",
    "humidity_pct",
    "ph",
    "rainfall_mm"
]

DISPLAY_NAMES = [
    "Nitrogen",
    "Phosphorus",
    "Potassium",
    "Temperature",
    "Humidity",
    "Soil pH",
    "Rainfall"
]

SEED = 42
BACKGROUND_SIZE = 30


def run_analysis(sample_size=100):

    start = time.perf_counter()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading trained ensemble model...", flush=True)

    model = joblib.load(
        MODEL_DIR / "ensemble_model.joblib"
    )

    with open(
        MODEL_DIR / "artifact_manifest.json",
        encoding="utf-8"
    ) as file:
        manifest = json.load(file)

    dataset_hash = hashlib.sha256(
        DATASET_PATH.read_bytes()
    ).hexdigest()

    if dataset_hash != manifest["dataset"]["sha256"]:
        raise ValueError(
            "Dataset differs from the original training dataset."
        )

    if manifest["feature_order"] != FEATURES:
        raise ValueError("Model feature order mismatch.")

    print("Loading crop dataset...", flush=True)

    dataset = pd.read_csv(DATASET_PATH)

    crop_data = dataset.loc[
        dataset["source"] == manifest["source"]
    ].copy()

    X = crop_data[FEATURES].apply(
        pd.to_numeric, errors="coerce"
    )

    label_to_id = {
        label: int(class_id)
        for class_id, label
        in manifest["class_mapping"].items()
    }

    y = crop_data["label"].astype("string").str.strip()

    usable_targets = y.notna() & y.ne("")

    X = X.loc[usable_targets].reset_index(drop=True)

    y = y.loc[usable_targets].astype(str).reset_index(drop=True)

    y = y.map(label_to_id)

    if y.isna().any():
        raise ValueError("Unrecognized crop labels.")

    if len(X) != manifest["dataset"]["task_rows"]:
        raise ValueError("Dataset row count mismatch.")

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y.astype("int64"),
        test_size=manifest["training"]["test_size"],
        random_state=manifest["training"]["random_state"],
        stratify=y
    )

    background = X_train.dropna().sample(
        n=min(BACKGROUND_SIZE, len(X_train.dropna())),
        random_state=SEED
    )

    samples = X_test.sample(
        n=min(sample_size, len(X_test)),
        random_state=SEED
    )

    print("Training rows:", len(X_train))
    print("Testing rows:", len(X_test))
    print("Background samples:", len(background))
    print("Explanation samples:", len(samples))

    def predict_proba(values):
        frame = pd.DataFrame(
            values,
            columns=FEATURES
        )
        return model.predict_proba(frame)

    print("Creating SHAP explainer...", flush=True)

    explainer = shap.Explainer(
        predict_proba,
        background,
        algorithm="exact",
        feature_names=FEATURES
    )

    print("Calculating global SHAP values...", flush=True)

    explanation = explainer(samples)

    probabilities = predict_proba(samples)

    values = explanation.values

    reconstructed = (
        explanation.base_values
        + values.sum(axis=1)
    )

    max_error = float(
        np.max(np.abs(reconstructed - probabilities))
    )

    if max_error > 1e-5:
        raise ValueError("SHAP additivity check failed.")

    # Overall importance across samples and crop classes
    importance = np.mean(
        np.abs(values),
        axis=(0, 2)
    )

    ranking = sorted(
        [
            {
                "feature": feature,
                "mean_absolute_shap": float(score)
            }
            for feature, score in zip(FEATURES, importance)
        ],
        key=lambda item: item["mean_absolute_shap"],
        reverse=True
    )

    display_data = samples.copy()
    display_data.columns = DISPLAY_NAMES

    # Multiclass global importance bar plot
    class_values = [
        values[:, :, i]
        for i in range(values.shape[2])
    ]

    class_names = [
        manifest["class_mapping"][str(class_id)]
        for class_id in model.classes_
    ]

    shap.summary_plot(
        class_values,
        display_data,
        class_names=class_names,
        plot_type="bar",
        plot_size=(14, 12),
        show=False
    )

    plt.title("AgriShield Global SHAP Feature Importance")

    plt.savefig(
        OUTPUT_DIR / "shap_summary_bar.png",
        dpi=300,
        bbox_inches="tight",
        pad_inches=0.3
    )

    plt.close("all")

    # Explain the predicted class for each sample
    predicted_indices = np.argmax(
        probabilities,
        axis=1
    )

    predicted_values = np.stack([
        values[i, :, class_index]
        for i, class_index
        in enumerate(predicted_indices)
    ])

    shap.summary_plot(
        predicted_values,
        display_data,
        plot_type="dot",
        show=False
    )

    plt.title("SHAP Contributions to Predicted Crop")
    plt.tight_layout()

    plt.savefig(
        OUTPUT_DIR / "shap_summary_beeswarm.png",
        dpi=300,
        bbox_inches="tight"
    )

    plt.close("all")

    report = {
        "model": "Soft-Voting Ensemble",
        "algorithm": "Exact SHAP",
        "random_seed": SEED,
        "dataset_sha256": dataset_hash,
        "training_rows": len(X_train),
        "test_rows": len(X_test),
        "background_samples": len(background),
        "explanation_samples": len(samples),
        "background_row_indices": background.index.tolist(),
        "explanation_row_indices": samples.index.tolist(),
        "number_of_classes": len(class_names),
        "feature_ranking": ranking,
        "maximum_additivity_error": max_error,
        "shap_version": shap.__version__,
        "matplotlib_version": matplotlib.__version__,
        "execution_time_seconds": round(
            time.perf_counter() - start, 2
        )
    }

    with open(
        OUTPUT_DIR / "global_shap_report.json",
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(report, file, indent=4)

    print("\nGLOBAL FEATURE IMPORTANCE")
    print("-" * 45)

    for index, item in enumerate(ranking, 1):
        print(
            f"{index}. {item['feature']}: "
            f"{item['mean_absolute_shap']:.6f}"
        )

    print("\nMaximum additivity error:", max_error)
    print("Execution time:", report["execution_time_seconds"])
    print("Results saved to:", OUTPUT_DIR)
    print("Global SHAP analysis completed successfully.")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--samples",
        type=int,
        default=100
    )

    args = parser.parse_args()

    if args.samples < 1:
        parser.error("--samples must be positive")

    run_analysis(args.samples)
