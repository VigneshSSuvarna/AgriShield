from __future__ import annotations

import hashlib
import importlib.metadata
from pathlib import Path
import sys
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier

if TYPE_CHECKING:
    import optuna
else:
    try:
        import optuna
    except ImportError:  # pragma: no cover
        class _OptunaShim:
            Trial = Any

        optuna = _OptunaShim()  # type: ignore[assignment]


ROOT = Path(__file__).resolve().parents[3]
DATA_PATH = ROOT / "data" / "processed" / "processed_crop_pest.csv"
MODEL_ROOT = ROOT / "models" / "ensemble"
RANDOM_STATE = 42
TEST_SIZE = 0.2
CV_SPLITS = 3
CONTRACT_VERSION = "1.0.0"

CROP_FEATURES = [
    "nitrogen_mgkg",
    "phosphorus_mgkg",
    "potassium_mgkg",
    "temperature_c",
    "humidity_pct",
    "ph",
    "rainfall_mm",
]
PEST_FEATURES = [
    "temperature_c",
    "humidity_pct",
    "rainfall_mm",
    "pest_value",
    "wind_speed_kmph",
    "sunshine_hours",
    "evaporation_mm",
    "observation_year",
    "standard_week",
]
TASK_SOURCES = {
    "crop_recommendation": "Kaggle crop recommendation",
    "pest_prediction": "Kaggle rice pest and diseases",
}
MODEL_NAMES = ("random_forest", "xgboost", "lightgbm")


def load_task_data(
    task: str,
) -> tuple[pd.DataFrame, pd.Series, list[str], list[str]]:
    if task not in TASK_SOURCES:
        raise ValueError(f"Unknown task {task!r}; choose one of {tuple(TASK_SOURCES)}.")
    if not DATA_PATH.is_file():
        raise FileNotFoundError(
            f"Processed data is missing: {DATA_PATH}. "
            "Run backend/ml_engine/training/process_crop_pest.py first."
        )

    data = pd.read_csv(DATA_PATH)
    required_columns = {"source", "label"}
    missing_columns = required_columns.difference(data.columns)
    if missing_columns:
        raise ValueError(
            f"{DATA_PATH} is missing required columns: {sorted(missing_columns)}."
        )

    task_data = data.loc[data["source"] == TASK_SOURCES[task]].copy()
    if task_data.empty:
        raise ValueError(
            f"No rows found for {task!r} in {DATA_PATH}. "
            "Regenerate the processed dataset from the original CSV files."
        )

    feature_columns = CROP_FEATURES if task == "crop_recommendation" else PEST_FEATURES
    missing_features = set(feature_columns).difference(task_data.columns)
    if missing_features:
        raise ValueError(
            f"{DATA_PATH} is missing features for {task!r}: "
            f"{sorted(missing_features)}."
        )

    X = task_data[feature_columns].apply(pd.to_numeric, errors="coerce")
    y = task_data["label"].astype("string").str.strip()
    usable_targets = y.notna() & y.ne("")
    X = X.loc[usable_targets].reset_index(drop=True)
    y = y.loc[usable_targets].astype(str).reset_index(drop=True)

    if y.nunique() < 2:
        raise ValueError(f"{task!r} needs at least two target classes.")
    if int(y.value_counts().min()) < CV_SPLITS:
        raise ValueError(
            f"{task!r} needs at least {CV_SPLITS} examples in every class "
            "for stratified cross-validation."
        )
    class_labels = sorted(y.unique().tolist())
    label_to_id = {label: index for index, label in enumerate(class_labels)}
    y = y.map(label_to_id).astype("int64")
    return X, y, feature_columns, class_labels


def split_data(
    X: pd.DataFrame, y: pd.Series
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    return train_test_split(
        X,
        y,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=y,
    )


def suggest_parameters(
    trial: optuna.Trial, model_name: str
) -> dict[str, Any]:
    if model_name == "random_forest":
        return {
            "n_estimators": trial.suggest_int("n_estimators", 100, 300, step=50),
            "max_depth": trial.suggest_categorical(
                "max_depth", [None, 8, 12, 16, 24]
            ),
            "min_samples_split": trial.suggest_int("min_samples_split", 2, 10),
            "min_samples_leaf": trial.suggest_int("min_samples_leaf", 1, 4),
            "max_features": trial.suggest_categorical("max_features", ["sqrt", 0.8]),
        }
    if model_name == "xgboost":
        return {
            "n_estimators": trial.suggest_int("n_estimators", 100, 300, step=50),
            "max_depth": trial.suggest_int("max_depth", 3, 10),
            "learning_rate": trial.suggest_float(
                "learning_rate", 0.02, 0.3, log=True
            ),
            "subsample": trial.suggest_float("subsample", 0.7, 1.0),
            "colsample_bytree": trial.suggest_float(
                "colsample_bytree", 0.7, 1.0
            ),
        }
    if model_name == "lightgbm":
        return {
            "n_estimators": trial.suggest_int("n_estimators", 100, 300, step=50),
            "num_leaves": trial.suggest_int("num_leaves", 15, 63),
            "learning_rate": trial.suggest_float(
                "learning_rate", 0.02, 0.3, log=True
            ),
            "min_child_samples": trial.suggest_int("min_child_samples", 10, 40),
        }
    raise ValueError(f"Unknown model {model_name!r}.")


def build_estimator(model_name: str, parameters: dict[str, Any] | None = None):
    parameters = dict(parameters or {})
    if model_name == "random_forest":
        return RandomForestClassifier(
            random_state=RANDOM_STATE,
            n_jobs=1,
            class_weight="balanced",
            **parameters,
        )
    if model_name == "xgboost":
        return XGBClassifier(
            objective="multi:softprob",
            eval_metric="mlogloss",
            tree_method="hist",
            random_state=RANDOM_STATE,
            n_jobs=1,
            verbosity=0,
            **parameters,
        )
    if model_name == "lightgbm":
        return LGBMClassifier(
            objective="multiclass",
            random_state=RANDOM_STATE,
            n_jobs=1,
            verbosity=-1,
            **parameters,
        )
    raise ValueError(f"Unknown model {model_name!r}.")


def make_cv_pipeline(model_name: str, parameters: dict[str, Any]):
    from imblearn.over_sampling import SMOTE
    from imblearn.pipeline import Pipeline as ImbalancedPipeline

    return ImbalancedPipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("smote", SMOTE(random_state=RANDOM_STATE, k_neighbors=5)),
            ("classifier", build_estimator(model_name, parameters)),
        ]
    )


def tune_one_model(
    model_name: str,
    X_train: pd.DataFrame,
    y_train: pd.Series,
    n_trials: int,
):
    if not hasattr(optuna, "create_study"):
        raise ImportError("optuna is required for hyperparameter tuning.")
    if n_trials < 1:
        raise ValueError("n_trials must be at least 1.")

    cv = StratifiedKFold(
        n_splits=CV_SPLITS,
        shuffle=True,
        random_state=RANDOM_STATE,
    )
    study = optuna.create_study(
        direction="maximize",
        sampler=optuna.samplers.TPESampler(seed=RANDOM_STATE),
        study_name=model_name,
    )

    def objective(trial: optuna.Trial) -> float:
        parameters = suggest_parameters(trial, model_name)
        pipeline = make_cv_pipeline(model_name, parameters)
        scores = cross_val_score(
            pipeline,
            X_train,
            y_train,
            cv=cv,
            scoring="f1_macro",
            n_jobs=1,
            error_score="raise",
        )
        return float(np.mean(scores))

    study.optimize(objective, n_trials=n_trials, n_jobs=1)
    return study.best_params, study


def build_preprocessor() -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )


def build_soft_voting(
    best_parameters: dict[str, dict[str, Any]]
) -> VotingClassifier:
    missing_models = set(MODEL_NAMES).difference(best_parameters)
    if missing_models:
        raise ValueError(
            f"Missing tuned parameters for models: {sorted(missing_models)}."
        )
    return VotingClassifier(
        estimators=[
            (name, build_estimator(name, best_parameters[name]))
            for name in MODEL_NAMES
        ],
        voting="soft",
    )


def task_model_dir(task: str) -> Path:
    if task not in TASK_SOURCES:
        raise ValueError(f"Unknown task {task!r}; choose one of {tuple(TASK_SOURCES)}.")
    return MODEL_ROOT / task


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def training_feature_statistics(X_train: pd.DataFrame) -> dict[str, dict[str, float]]:
    statistics = {}
    for column in X_train.columns:
        values = pd.to_numeric(X_train[column], errors="coerce").dropna().to_numpy()
        if values.size == 0:
            raise ValueError(
                f"Feature {column!r} has no non-missing values in training data."
            )
        percentiles = np.percentile(values, [1, 99])
        statistics[column] = {
            "minimum": float(np.min(values)),
            "maximum": float(np.max(values)),
            "percentile_01": float(percentiles[0]),
            "percentile_99": float(percentiles[1]),
            "median": float(np.median(values)),
            "mean": float(np.mean(values)),
            "standard_deviation": float(np.std(values)),
        }
    return statistics


def runtime_versions() -> dict[str, Any]:
    packages = (
        "numpy",
        "pandas",
        "scikit-learn",
        "imbalanced-learn",
        "joblib",
        "xgboost",
        "lightgbm",
        "optuna",
    )
    versions: dict[str, Any] = {}
    for package in packages:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    return {
        "python": sys.version.split()[0],
        "packages": versions,
    }


def json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, np.generic):
        return json_safe(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value
