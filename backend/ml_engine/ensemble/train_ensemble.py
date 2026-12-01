import argparse
import json
from typing import Any

import joblib
import numpy as np
from imblearn.over_sampling import SMOTE
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.pipeline import Pipeline

from .common import (
    CONTRACT_VERSION,
    CV_SPLITS,
    DATA_PATH,
    MODEL_NAMES,
    RANDOM_STATE,
    TASK_SOURCES,
    TEST_SIZE,
    build_preprocessor,
    build_soft_voting,
    json_safe,
    load_task_data,
    runtime_versions,
    sha256_file,
    split_data,
    task_model_dir,
    training_feature_statistics,
)


def calculate_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    class_labels: list[str],
) -> dict[str, Any]:
    y_true_labels = np.asarray(class_labels, dtype=object)[y_true.astype(int)]
    y_pred_labels = np.asarray(class_labels, dtype=object)[y_pred.astype(int)]
    labels = np.asarray(class_labels, dtype=object)
    precision, recall, f1_score, _ = precision_recall_fscore_support(
        y_true_labels,
        y_pred_labels,
        labels=labels,
        average="macro",
        zero_division=0,
    )
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_macro": float(precision),
        "recall_macro": float(recall),
        "f1_macro": float(f1_score),
        "classification_report": classification_report(
            y_true_labels,
            y_pred_labels,
            labels=labels,
            output_dict=True,
            zero_division=0,
        ),
        "confusion_matrix": confusion_matrix(
            y_true_labels, y_pred_labels, labels=labels
        ).tolist(),
    }


def train_task(task: str) -> None:
    X, y, feature_columns, class_labels = load_task_data(task)
    X_train, X_test, y_train, y_test = split_data(X, y)
    model_dir = task_model_dir(task)
    parameters_path = model_dir / "best_parameters.json"
    if not parameters_path.is_file():
        raise FileNotFoundError(
            f"Tuned parameters are missing: {parameters_path}. "
            "Run backend/ml_engine/ensemble/tune_optuna.py first."
        )
    with parameters_path.open(encoding="utf-8") as file:
        best_parameters = json.load(file)
    if set(best_parameters) != set(MODEL_NAMES):
        raise ValueError(
            f"{parameters_path} must contain tuned parameters for "
            f"{', '.join(MODEL_NAMES)}."
        )

    preprocessor = build_preprocessor()
    X_train_transformed = preprocessor.fit_transform(X_train)
    X_test_transformed = preprocessor.transform(X_test)
    min_class_count = int(y_train.value_counts().min())
    if min_class_count < 2:
        raise ValueError(
            f"Each training class needs at least two examples for SMOTE; "
            f"smallest class has {min_class_count}."
        )
    smote_k_neighbors = min(5, min_class_count - 1)
    smote = SMOTE(random_state=RANDOM_STATE, k_neighbors=smote_k_neighbors)
    X_resampled, y_resampled = smote.fit_resample(
        X_train_transformed, y_train
    )

    ensemble = build_soft_voting(best_parameters)
    ensemble.fit(X_resampled, y_resampled)
    X_test_array = np.asarray(X_test_transformed)
    metrics = {}
    for model_name, estimator in zip(MODEL_NAMES, ensemble.estimators_):
        metrics[model_name] = calculate_metrics(
            y_test.to_numpy(),
            estimator.predict(X_test_array),
            class_labels,
        )
    metrics["soft_voting_ensemble"] = calculate_metrics(
        y_test.to_numpy(),
        ensemble.predict(X_test_array),
        class_labels,
    )

    model = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("classifier", ensemble),
        ]
    )
    model_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_dir / "ensemble_model.joblib", compress=3)
    joblib.dump(
        preprocessor.named_steps["scaler"],
        model_dir / "scaler.joblib",
    )
    report = {
        "artifact_version": CONTRACT_VERSION,
        "task": task,
        "target": "crop label" if task == "crop_recommendation" else "pest name",
        "features": feature_columns,
        "train_rows_before_smote": int(len(y_train)),
        "train_rows_after_smote": int(len(y_resampled)),
        "test_rows": int(len(y_test)),
        "class_labels": class_labels,
        "best_parameters": best_parameters,
        "metrics": metrics,
    }
    with (model_dir / "evaluation_report.json").open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(json_safe(report), file, indent=2)

    artifact_files = [
        model_dir / "ensemble_model.joblib",
        model_dir / "scaler.joblib",
        model_dir / "best_parameters.json",
        model_dir / "evaluation_report.json",
        *sorted(model_dir.glob("*_optuna_trials.csv")),
    ]
    manifest = {
        "contract_version": CONTRACT_VERSION,
        "task": task,
        "target": report["target"],
        "source": TASK_SOURCES[task],
        "dataset": {
            "path": "data/processed/processed_crop_pest.csv",
            "sha256": sha256_file(DATA_PATH),
            "task_rows": int(len(X)),
        },
        "feature_order": feature_columns,
        "class_mapping": {
            str(index): label for index, label in enumerate(class_labels)
        },
        "preprocessing": {
            "imputer": "SimpleImputer(strategy='median')",
            "scaler": "StandardScaler",
            "smote": {
                "random_state": RANDOM_STATE,
                "k_neighbors": smote_k_neighbors,
                "applied_to": "training data only",
            },
        },
        "training": {
            "random_state": RANDOM_STATE,
            "test_size": TEST_SIZE,
            "cross_validation_folds": CV_SPLITS,
            "optimization_metric": "f1_macro",
            "train_rows_before_smote": int(len(y_train)),
            "train_rows_after_smote": int(len(y_resampled)),
            "feature_statistics": training_feature_statistics(X_train),
        },
        "runtime_versions": runtime_versions(),
        "artifacts": {
            path.name: sha256_file(path) for path in artifact_files
        },
    }
    with (model_dir / "artifact_manifest.json").open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(json_safe(manifest), file, indent=2)

    print(f"Trained {task}; test rows: {len(y_test)}", flush=True)
    for model_name, model_metrics in metrics.items():
        print(
            f"  {model_name}: accuracy={model_metrics['accuracy']:.4f}, "
            f"precision={model_metrics['precision_macro']:.4f}, "
            f"recall={model_metrics['recall_macro']:.4f}, "
            f"macro_f1={model_metrics['f1_macro']:.4f}",
            flush=True,
        )
    print(f"Saved model and report to {model_dir}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train and evaluate the tuned soft-voting ensemble."
    )
    parser.add_argument(
        "--task",
        choices=("crop_recommendation", "pest_prediction", "all"),
        default="all",
    )
    args = parser.parse_args()
    tasks = (
        ("crop_recommendation", "pest_prediction")
        if args.task == "all"
        else (args.task,)
    )
    for task in tasks:
        train_task(task)


if __name__ == "__main__":
    main()
