import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    roc_auc_score,
    roc_curve,
    auc,
)
from sklearn.preprocessing import label_binarize

from .common import (
    DATA_PATH,
    MODEL_NAMES,
    RANDOM_STATE,
    TASK_SOURCES,
    TEST_SIZE,
    load_task_data,
    sha256_file,
    split_data,
    task_model_dir,
)
from .predict import FEATURES_BY_TASK, _load_model


ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT_DIR = ROOT / "data" / "reports" / "model_comparison"
MODEL_LABELS = {
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM",
    "soft_voting_ensemble": "Soft-Voting Ensemble",
}
MODEL_COLORS = {
    "random_forest": "#0072B2",
    "xgboost": "#E69F00",
    "lightgbm": "#009E73",
    "soft_voting_ensemble": "#CC79A7",
}
MODEL_ORDER = (*MODEL_NAMES, "soft_voting_ensemble")
METRIC_KEYS = (
    "accuracy",
    "precision_macro",
    "recall_macro",
    "f1_macro",
    "precision_weighted",
    "recall_weighted",
    "f1_weighted",
    "roc_auc_ovr_macro",
    "roc_auc_ovr_weighted",
    "roc_auc_micro",
)


def _align_probabilities(estimator: Any, values: Any, class_count: int) -> np.ndarray:
    probabilities = np.asarray(estimator.predict_proba(values), dtype=float)
    class_ids = np.asarray(estimator.classes_, dtype=int)
    if probabilities.ndim != 2 or probabilities.shape[1] != len(class_ids):
        raise ValueError("Estimator returned an unexpected probability shape.")
    if not np.all(np.isfinite(probabilities)):
        raise ValueError("Estimator returned non-finite class probabilities.")

    aligned = np.zeros((len(probabilities), class_count), dtype=float)
    aligned[:, class_ids] = probabilities
    totals = aligned.sum(axis=1, keepdims=True)
    if np.any(totals <= 0):
        raise ValueError("Estimator returned an empty probability distribution.")
    return aligned / totals


def _calculate_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    probabilities: np.ndarray,
    class_labels: List[str],
) -> Tuple[Dict[str, float], List[Dict[str, Any]], np.ndarray]:
    class_ids = np.arange(len(class_labels))
    report = classification_report(
        y_true,
        y_pred,
        labels=class_ids,
        target_names=class_labels,
        output_dict=True,
        zero_division=0,
    )
    y_binary = label_binarize(y_true, classes=class_ids)
    metrics = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_macro": float(report["macro avg"]["precision"]),
        "recall_macro": float(report["macro avg"]["recall"]),
        "f1_macro": float(report["macro avg"]["f1-score"]),
        "precision_weighted": float(report["weighted avg"]["precision"]),
        "recall_weighted": float(report["weighted avg"]["recall"]),
        "f1_weighted": float(report["weighted avg"]["f1-score"]),
        "roc_auc_ovr_macro": float(
            roc_auc_score(
                y_true,
                probabilities,
                labels=class_ids,
                multi_class="ovr",
                average="macro",
            )
        ),
        "roc_auc_ovr_weighted": float(
            roc_auc_score(
                y_true,
                probabilities,
                labels=class_ids,
                multi_class="ovr",
                average="weighted",
            )
        ),
        "roc_auc_micro": float(
            roc_auc_score(y_binary, probabilities, average="micro")
        ),
    }
    per_class = []
    for class_id, label in enumerate(class_labels):
        per_class.append(
            {
                "class": label,
                "support": int(report[label]["support"]),
                "precision": float(report[label]["precision"]),
                "recall": float(report[label]["recall"]),
                "f1_score": float(report[label]["f1-score"]),
                "roc_auc_ovr": float(
                    roc_auc_score(
                        y_binary[:, class_id], probabilities[:, class_id]
                    )
                ),
            }
        )
    matrix = confusion_matrix(y_true, y_pred, labels=class_ids)
    return metrics, per_class, matrix


def _plot_metric_comparison(task_result: Dict[str, Any], output_path: Path) -> None:
    chart_metrics = (
        ("accuracy", "Accuracy"),
        ("precision_macro", "Macro precision"),
        ("recall_macro", "Macro recall"),
        ("f1_macro", "Macro F1"),
        ("roc_auc_ovr_macro", "Macro OVR AUC"),
    )
    x_positions = np.arange(len(chart_metrics))
    bar_width = 0.19
    fig, axis = plt.subplots(figsize=(13, 6.5))

    for model_index, model_name in enumerate(MODEL_ORDER):
        values = [
            task_result["models"][model_name]["metrics"][metric]
            for metric, _ in chart_metrics
        ]
        offsets = x_positions + (model_index - 1.5) * bar_width
        axis.bar(
            offsets,
            values,
            width=bar_width,
            label=MODEL_LABELS[model_name],
            color=MODEL_COLORS[model_name],
            edgecolor="white",
            linewidth=0.6,
        )

    axis.set_xticks(x_positions, [label for _, label in chart_metrics])
    axis.set_ylim(0, 1.04)
    axis.set_ylabel("Score")
    axis.set_title("Held-out test performance by classifier")
    axis.grid(axis="y", color="#D9DEE5", linewidth=0.7, alpha=0.8)
    axis.set_axisbelow(True)
    axis.legend(frameon=False, ncol=2, loc="lower right")
    fig.tight_layout()
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def _plot_roc_curves(
    task_result: Dict[str, Any], output_path: Path
) -> None:
    y_true = np.asarray(task_result["y_test"], dtype=int)
    class_ids = np.arange(len(task_result["class_labels"]))
    y_binary = label_binarize(y_true, classes=class_ids)
    fig, axis = plt.subplots(figsize=(8.5, 7))

    for model_name in MODEL_ORDER:
        probabilities = np.asarray(
            task_result["models"][model_name]["probabilities"], dtype=float
        )
        false_positive_rate, true_positive_rate, _ = roc_curve(
            y_binary.ravel(), probabilities.ravel()
        )
        micro_auc = auc(false_positive_rate, true_positive_rate)
        axis.plot(
            false_positive_rate,
            true_positive_rate,
            color=MODEL_COLORS[model_name],
            linewidth=2.2,
            label=f"{MODEL_LABELS[model_name]} (micro-AUC {micro_auc:.3f})",
        )

    axis.plot([0, 1], [0, 1], linestyle="--", color="#687386", linewidth=1)
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1.02)
    axis.set_xlabel("False positive rate")
    axis.set_ylabel("True positive rate")
    axis.set_title("Micro-average one-vs-rest ROC curves")
    axis.grid(color="#D9DEE5", linewidth=0.7, alpha=0.8)
    axis.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def _plot_confusion_matrices(
    task_result: Dict[str, Any], output_path: Path
) -> None:
    class_labels = task_result["class_labels"]
    class_count = len(class_labels)
    fig, axes = plt.subplots(2, 2, figsize=(19, 17), constrained_layout=True)
    image = None

    for axis, model_name in zip(axes.flat, MODEL_ORDER):
        matrix = np.asarray(
            task_result["models"][model_name]["confusion_matrix"], dtype=float
        )
        row_totals = matrix.sum(axis=1, keepdims=True)
        normalized = np.divide(
            matrix,
            row_totals,
            out=np.zeros_like(matrix),
            where=row_totals != 0,
        )
        image = axis.imshow(normalized, cmap="Blues", vmin=0, vmax=1)
        axis.set_title(MODEL_LABELS[model_name])
        axis.set_xlabel("Predicted class")
        axis.set_ylabel("True class")
        axis.set_xticks(np.arange(class_count), class_labels, rotation=60, ha="right")
        axis.set_yticks(np.arange(class_count), class_labels)
        axis.tick_params(axis="both", labelsize=7 if class_count > 12 else 9)
        for row, column in zip(*np.nonzero(normalized)):
            value = normalized[row, column]
            axis.text(
                column,
                row,
                f"{value:.2f}",
                ha="center",
                va="center",
                fontsize=5 if class_count > 12 else 7,
                color="white" if value > 0.55 else "#17212B",
            )

    if image is not None:
        fig.colorbar(
            image,
            ax=list(axes.flat),
            shrink=0.78,
            label="Proportion of true-class samples",
        )
    fig.suptitle("Row-normalized confusion matrices", fontsize=16)
    fig.savefig(output_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def _evaluate_task(task: str, output_root: Path) -> Dict[str, Any]:
    X, y, feature_order, class_labels = load_task_data(task)
    _, X_test, _, y_test_series = split_data(X, y)
    y_test = y_test_series.to_numpy(dtype=int)
    model, artifact_labels, _ = _load_model(task)
    if artifact_labels != class_labels:
        raise ValueError(f"Saved class labels do not match data for {task!r}.")
    if feature_order != FEATURES_BY_TASK[task]:
        raise ValueError(f"Feature order changed for {task!r}.")

    model_dir = task_model_dir(task)
    manifest_path = model_dir / "artifact_manifest.json"
    with manifest_path.open(encoding="utf-8") as file:
        manifest = json.load(file)
    dataset_hash = sha256_file(DATA_PATH)
    if manifest["dataset"]["sha256"] != dataset_hash:
        raise ValueError(
            f"Processed dataset hash does not match the saved {task} model."
        )
    with (model_dir / "evaluation_report.json").open(encoding="utf-8") as file:
        saved_report = json.load(file)
    if int(saved_report["test_rows"]) != len(y_test):
        raise ValueError(f"Saved test split size does not match {task!r}.")

    preprocessor = model.named_steps["preprocessor"]
    classifier = model.named_steps["classifier"]
    transformed_test = preprocessor.transform(X_test)
    model_outputs: Dict[str, Dict[str, Any]] = {}
    predictions: Dict[str, np.ndarray] = {}

    for model_name, estimator in zip(MODEL_NAMES, classifier.estimators_):
        probabilities = _align_probabilities(
            estimator, transformed_test, len(class_labels)
        )
        predicted = np.asarray(estimator.predict(transformed_test), dtype=int)
        metrics, per_class, matrix = _calculate_metrics(
            y_test, predicted, probabilities, class_labels
        )
        predictions[model_name] = predicted
        model_outputs[model_name] = {
            "metrics": metrics,
            "per_class_metrics": per_class,
            "confusion_matrix": matrix.tolist(),
            "probabilities": probabilities,
        }

    ensemble_probabilities = _align_probabilities(
        classifier, transformed_test, len(class_labels)
    )
    ensemble_predictions = np.asarray(
        classifier.predict(transformed_test), dtype=int
    )
    metrics, per_class, matrix = _calculate_metrics(
        y_test,
        ensemble_predictions,
        ensemble_probabilities,
        class_labels,
    )
    predictions["soft_voting_ensemble"] = ensemble_predictions
    model_outputs["soft_voting_ensemble"] = {
        "metrics": metrics,
        "per_class_metrics": per_class,
        "confusion_matrix": matrix.tolist(),
        "probabilities": ensemble_probabilities,
    }

    for model_name in MODEL_ORDER:
        expected = saved_report["metrics"][model_name]
        observed = model_outputs[model_name]
        if not np.isclose(
            observed["metrics"]["accuracy"], expected["accuracy"], atol=1e-12
        ) or not np.array_equal(
            np.asarray(observed["confusion_matrix"]),
            np.asarray(expected["confusion_matrix"]),
        ):
            raise ValueError(
                f"Reconstructed test predictions differ from the saved {task} "
                f"evaluation for {model_name}."
            )

    task_result: Dict[str, Any] = {
        "task": task,
        "source": TASK_SOURCES[task],
        "dataset_sha256": dataset_hash,
        "random_state": RANDOM_STATE,
        "test_size": TEST_SIZE,
        "train_rows": int(len(X) - len(y_test)),
        "test_rows": int(len(y_test)),
        "feature_order": feature_order,
        "class_labels": class_labels,
        "class_support": {
            label: int(np.sum(y_test == class_id))
            for class_id, label in enumerate(class_labels)
        },
        "y_test": y_test,
        "models": model_outputs,
        "predictions": predictions,
    }
    task_dir = output_root / task
    task_dir.mkdir(parents=True, exist_ok=True)
    _write_task_artifacts(task_result, X_test, y_test, task_dir)
    return task_result


def _write_task_artifacts(
    task_result: Dict[str, Any],
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    task_dir: Path,
) -> None:
    overall_rows = []
    per_class_rows = []
    for model_name in MODEL_ORDER:
        model_result = task_result["models"][model_name]
        overall_rows.append(
            {
                "model": MODEL_LABELS[model_name],
                **model_result["metrics"],
            }
        )
        for class_metrics in model_result["per_class_metrics"]:
            per_class_rows.append(
                {"model": MODEL_LABELS[model_name], **class_metrics}
            )
        matrix = pd.DataFrame(
            model_result["confusion_matrix"],
            index=task_result["class_labels"],
            columns=task_result["class_labels"],
        )
        matrix.to_csv(task_dir / f"confusion_matrix_{model_name}.csv")

    pd.DataFrame(overall_rows).to_csv(
        task_dir / "overall_metrics.csv", index=False, float_format="%.8f"
    )
    pd.DataFrame(per_class_rows).to_csv(
        task_dir / "per_class_metrics.csv", index=False, float_format="%.8f"
    )

    prediction_rows = []
    feature_rows = X_test.reset_index(drop=True).to_dict(orient="records")
    for row_index, (true_class_id, feature_values) in enumerate(
        zip(y_test, feature_rows)
    ):
        row: Dict[str, Any] = {
            "test_row_index": int(X_test.index[row_index]),
            "true_label": task_result["class_labels"][int(true_class_id)],
            **feature_values,
        }
        for model_name in MODEL_ORDER:
            prediction = int(task_result["predictions"][model_name][row_index])
            probabilities = task_result["models"][model_name]["probabilities"][
                row_index
            ]
            top_two = np.partition(probabilities, -2)[-2:]
            row[f"{model_name}_prediction"] = task_result["class_labels"][prediction]
            row[f"{model_name}_confidence"] = float(probabilities[prediction])
            row[f"{model_name}_top_two_margin"] = float(top_two[-1] - top_two[-2])
        prediction_rows.append(row)

    predictions_frame = pd.DataFrame(prediction_rows)
    predictions_frame.to_csv(
        task_dir / "test_predictions.csv", index=False, float_format="%.8f"
    )
    ensemble_column = "soft_voting_ensemble_prediction"
    edge_cases = predictions_frame.loc[
        predictions_frame["true_label"] != predictions_frame[ensemble_column]
    ].sort_values("soft_voting_ensemble_confidence", ascending=False)
    edge_cases.to_csv(
        task_dir / "misclassified_edge_cases.csv",
        index=False,
        float_format="%.8f",
    )

    serializable_result = {
        key: value
        for key, value in task_result.items()
        if key not in {"y_test", "predictions"}
    }
    serializable_result["models"] = {
        model_name: {
            key: value
            for key, value in model_result.items()
            if key != "probabilities"
        }
        for model_name, model_result in task_result["models"].items()
    }
    serializable_result["model_complementarity"] = _complementarity(task_result)
    with (task_dir / "benchmark_results.json").open("w", encoding="utf-8") as file:
        json.dump(serializable_result, file, indent=2)

    _plot_metric_comparison(
        task_result, task_dir / "metric_comparison.png"
    )
    _plot_roc_curves(task_result, task_dir / "roc_curves.png")
    _plot_confusion_matrices(
        task_result, task_dir / "confusion_matrices.png"
    )


def _complementarity(task_result: Dict[str, Any]) -> Dict[str, int]:
    y_true = np.asarray(task_result["y_test"], dtype=int)
    ensemble_correct = task_result["predictions"]["soft_voting_ensemble"] == y_true
    base_correct = np.column_stack(
        [task_result["predictions"][name] == y_true for name in MODEL_NAMES]
    )
    return {
        "ensemble_correct_where_at_least_one_base_model_was_wrong": int(
            np.sum(ensemble_correct & ~np.all(base_correct, axis=1))
        ),
        "ensemble_wrong_where_at_least_one_base_model_was_correct": int(
            np.sum(~ensemble_correct & np.any(base_correct, axis=1))
        ),
        "all_models_wrong": int(
            np.sum(~ensemble_correct & ~np.any(base_correct, axis=1))
        ),
    }


def _percent(value: float) -> str:
    return f"{value * 100:.2f}%"


def _confusion_pairs(task_result: Dict[str, Any]) -> List[Tuple[str, str, int]]:
    matrix = np.asarray(
        task_result["models"]["soft_voting_ensemble"]["confusion_matrix"]
    )
    pairs = [
        (task_result["class_labels"][true_id], task_result["class_labels"][pred_id], int(matrix[true_id, pred_id]))
        for true_id in range(len(task_result["class_labels"]))
        for pred_id in range(len(task_result["class_labels"]))
        if true_id != pred_id and matrix[true_id, pred_id] > 0
    ]
    return sorted(pairs, key=lambda pair: pair[2], reverse=True)


def _task_markdown(task_result: Dict[str, Any], output_root: Path) -> str:
    task = task_result["task"]
    task_dir = output_root / task
    best_base = max(
        MODEL_NAMES,
        key=lambda name: task_result["models"][name]["metrics"]["f1_macro"],
    )
    ensemble_f1 = task_result["models"]["soft_voting_ensemble"]["metrics"]["f1_macro"]
    best_base_f1 = task_result["models"][best_base]["metrics"]["f1_macro"]
    f1_difference = (ensemble_f1 - best_base_f1) * 100
    best_base_auc = max(
        task_result["models"][name]["metrics"]["roc_auc_ovr_macro"]
        for name in MODEL_NAMES
    )
    ensemble_auc = task_result["models"]["soft_voting_ensemble"]["metrics"][
        "roc_auc_ovr_macro"
    ]
    auc_difference = (ensemble_auc - best_base_auc) * 100
    if abs(f1_difference) < 0.005:
        comparison = f"matched {MODEL_LABELS[best_base]} on macro F1"
    elif f1_difference > 0:
        comparison = (
            f"exceeded {MODEL_LABELS[best_base]} on macro F1 by "
            f"{f1_difference:.2f} percentage points"
        )
    else:
        comparison = (
            f"trailed {MODEL_LABELS[best_base]} on macro F1 by "
            f"{abs(f1_difference):.2f} percentage points"
        )
    if abs(auc_difference) < 0.005:
        auc_comparison = "matched the best base model on macro OVR AUC"
    elif auc_difference > 0:
        auc_comparison = (
            f"exceeded the best base model's macro OVR AUC by "
            f"{auc_difference:.2f} percentage points"
        )
    else:
        auc_comparison = (
            f"trailed the best base model's macro OVR AUC by "
            f"{abs(auc_difference):.2f} percentage points"
        )
    complementarity = _complementarity(task_result)
    rescued_cases = complementarity[
        "ensemble_correct_where_at_least_one_base_model_was_wrong"
    ]
    regressed_cases = complementarity[
        "ensemble_wrong_where_at_least_one_base_model_was_correct"
    ]
    regressed_noun = "case" if regressed_cases == 1 else "cases"

    lines = [
        f"## {task.replace('_', ' ').title()}",
        "",
        f"Source: {task_result['source']}. The benchmark used {task_result['train_rows']:,} "
        f"training rows and {task_result['test_rows']:,} held-out test rows across "
        f"{len(task_result['class_labels'])} classes. Every classifier was evaluated "
        "on the same stratified split (random seed 42); no test row was used for fitting.",
        "",
        "### Overall Test Metrics",
        "",
        "| Model | Accuracy | Macro P | Macro R | Macro F1 | Weighted F1 | Macro OVR AUC | Weighted OVR AUC |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for model_name in MODEL_ORDER:
        metrics = task_result["models"][model_name]["metrics"]
        lines.append(
            f"| {MODEL_LABELS[model_name]} | {_percent(metrics['accuracy'])} | "
            f"{_percent(metrics['precision_macro'])} | {_percent(metrics['recall_macro'])} | "
            f"{_percent(metrics['f1_macro'])} | {_percent(metrics['f1_weighted'])} | "
            f"{_percent(metrics['roc_auc_ovr_macro'])} | "
            f"{_percent(metrics['roc_auc_ovr_weighted'])} |"
        )

    lines.extend(
        [
            "",
            f"The soft-voting model {comparison}. Soft voting averages the base "
            "class-probability estimates, which can reduce dependence on any one "
            "classifier when their errors differ. Here, it corrected "
            f"{rescued_cases} "
            "cases missed by at least one base learner, while it missed "
            f"{regressed_cases} {regressed_noun} correctly classified by at least one "
            "base learner. Those paired "
            "counts describe complementarity, not a guarantee of ensemble superiority. "
            f"It also {auc_comparison}; ROC-AUC measures class ranking across thresholds, "
            "while F1 reflects the final argmax class decisions.",
            "",
            "### Per-Class F1",
            "",
            "| Class | RF | XGBoost | LightGBM | Soft voting | Ensemble OVR AUC | Support |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    per_class_by_model = {
        model_name: {
            item["class"]: item
            for item in task_result["models"][model_name]["per_class_metrics"]
        }
        for model_name in MODEL_ORDER
    }
    for class_label in task_result["class_labels"]:
        ensemble_class = per_class_by_model["soft_voting_ensemble"][class_label]
        lines.append(
            f"| {class_label} | "
            + " | ".join(
                _percent(per_class_by_model[name][class_label]["f1_score"])
                for name in MODEL_NAMES
            )
            + f" | {_percent(ensemble_class['f1_score'])} "
            + f"| {_percent(ensemble_class['roc_auc_ovr'])} "
            + f"| {ensemble_class['support']} |"
        )

    lines.extend(
        [
            "",
            f"![Grouped test metrics]({task}/metric_comparison.png)",
            f"![Micro-average ROC curves]({task}/roc_curves.png)",
            f"![Confusion matrices]({task}/confusion_matrices.png)",
            "",
            "### Error Analysis",
        ]
    )
    error_pairs = _confusion_pairs(task_result)
    if error_pairs:
        lines.append(
            "The most frequent ensemble confusions were "
            + "; ".join(
                f"{true_label} as {pred_label} ({count})"
                for true_label, pred_label, count in error_pairs[:5]
            )
            + "."
        )
        edge_cases = pd.read_csv(task_dir / "misclassified_edge_cases.csv")
        for _, case in edge_cases.head(3).iterrows():
            leading_features = ", ".join(
                f"{name}={float(case[name]):g}"
                for name in task_result["feature_order"][:4]
            )
            lines.append(
                f"- Test row {int(case['test_row_index'])}: actual "
                f"{case['true_label']}, predicted "
                f"{case['soft_voting_ensemble_prediction']} at "
                f"{float(case['soft_voting_ensemble_confidence']):.1%} confidence "
                f"(top-two margin "
                f"{float(case['soft_voting_ensemble_top_two_margin']):.1%}); "
                f"leading features: {leading_features}."
            )
        lines.append(
            "The edge-case CSV ranks ensemble errors by predicted confidence. "
            "High-confidence mistakes merit particular review because the model "
            "does not express uncertainty through its top-class score in those cases."
        )
    else:
        lines.append("No ensemble misclassifications occurred on this test split.")
    lines.extend(
        [
            "",
            "Files: `overall_metrics.csv`, `per_class_metrics.csv`, "
            "`test_predictions.csv`, `misclassified_edge_cases.csv`, "
            "four `confusion_matrix_*.csv` files, and `benchmark_results.json`.",
        ]
    )
    return "\n".join(lines)


def _write_report(results: List[Dict[str, Any]], output_root: Path) -> None:
    sections = [
        "# Results and Comparative Evaluation",
        "",
        "## Evaluation Protocol",
        "",
        "The existing tuned model artifacts were evaluated without refitting. For each "
        "task, the processed source data was split using the repository's fixed "
        "stratified 80/20 split (random seed 42). The saved preprocessing pipeline "
        "transformed the same untouched test rows for Random Forest, XGBoost, LightGBM, "
        "and the soft-voting classifier. Test predictions and confusion matrices are "
        "checked against the saved training evaluation to verify that the split and "
        "artifacts match.",
        "",
        "Accuracy is reported once per model. Precision, recall, and F1 are reported "
        "as macro and support-weighted averages, with per-class precision, recall, "
        "F1, support, and one-vs-rest ROC-AUC. Overall ROC-AUC uses multiclass "
        "one-vs-rest macro and weighted averages; micro-average ROC curves are plotted.",
        "",
        "## Comparative Results",
        "",
    ]
    sections.extend(_task_markdown(result, output_root) for result in results)
    sections.extend(
        [
            "",
            "## Interpretation and Limitations",
            "",
            "Soft voting is a probability-averaging strategy, not an intrinsically "
            "superior classifier. Its benefit depends on base-model diversity and "
            "probability quality: it can recover examples missed by one learner, but "
            "can also dilute a stronger learner when their errors or confidence "
            "estimates are poorly aligned. The task-specific metrics above should guide "
            "model selection rather than assuming the ensemble wins for every target.",
            "",
            "These results estimate performance on held-out rows from the same processed "
            "sources used for training. They do not establish generalization to new "
            "regions, seasons, sensor hardware, or field-collected observations. External "
            "validation and confidence intervals are recommended before making "
            "deployment or publication claims.",
            "",
            "All figures are saved at 300 DPI. The CSV and JSON files preserve full "
            "precision for downstream reporting.",
        ]
    )
    (output_root / "COMPARATIVE_EVALUATION.md").write_text(
        "\n".join(sections) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate saved RF, XGBoost, LightGBM, and soft-voting artifacts "
            "on the same held-out split and generate report tables and figures."
        )
    )
    parser.add_argument(
        "--task",
        choices=("crop_recommendation", "pest_prediction", "all"),
        default="all",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    tasks = (
        ("crop_recommendation", "pest_prediction")
        if args.task == "all"
        else (args.task,)
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    results = [_evaluate_task(task, args.output_dir) for task in tasks]
    _write_report(results, args.output_dir)
    for result in results:
        print(
            f"{result['task']}: {result['test_rows']} test rows, "
            f"{len(result['class_labels'])} classes; outputs: "
            f"{args.output_dir / result['task']}"
        )
    print(f"Evaluation section: {args.output_dir / 'COMPARATIVE_EVALUATION.md'}")


if __name__ == "__main__":
    main()