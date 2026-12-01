import argparse
import json

from .common import (
    MODEL_NAMES,
    json_safe,
    load_task_data,
    split_data,
    task_model_dir,
    tune_one_model,
)


def tune_task(task: str, n_trials: int) -> None:
    X, y, _, _ = load_task_data(task)
    X_train, _, y_train, _ = split_data(X, y)
    output_dir = task_model_dir(task)
    output_dir.mkdir(parents=True, exist_ok=True)

    best_parameters = {}
    for model_name in MODEL_NAMES:
        print(f"Tuning {model_name} for {task} ({n_trials} trials)...", flush=True)
        parameters, study = tune_one_model(
            model_name, X_train, y_train, n_trials
        )
        best_parameters[model_name] = parameters
        study.trials_dataframe(
            attrs=("number", "value", "params", "state")
        ).to_csv(output_dir / f"{model_name}_optuna_trials.csv", index=False)
        print(
            f"Best {model_name} macro F1: {study.best_value:.4f}; "
            f"parameters: {parameters}",
            flush=True,
        )

    with (output_dir / "best_parameters.json").open("w", encoding="utf-8") as file:
        json.dump(json_safe(best_parameters), file, indent=2)
    print(f"Saved tuning results to {output_dir}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tune Random Forest, XGBoost, and LightGBM with Optuna."
    )
    parser.add_argument(
        "--task",
        choices=("crop_recommendation", "pest_prediction", "all"),
        default="all",
    )
    parser.add_argument("--trials", type=int, default=20)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be at least 1.")

    tasks = (
        ("crop_recommendation", "pest_prediction")
        if args.task == "all"
        else (args.task,)
    )
    for task in tasks:
        tune_task(task, args.trials)


if __name__ == "__main__":
    main()
