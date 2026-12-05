# Tabular ML ensemble

The combined dataset contains two separate prediction tasks. Crop recommendation
uses the seven soil/weather features and predicts `crop_label`; rice pest
prediction uses the nine weather/observation features and predicts `pest_name`.
These targets and feature sets must not be mixed.

The data-preparation script writes the original rows without fitting imputers,
scalers, or SMOTE. For each task, the ensemble workflow makes a stratified
80/20 split first. Optuna then tunes Random Forest, XGBoost, and LightGBM with
three-fold macro-F1 cross-validation on the training partition only. Imputation,
scaling, and SMOTE are refitted inside each CV fold; the final scaler and SMOTE
are fitted only on training data. The held-out test data is never resampled.

From the repository root, install `backend/requirements-train.txt`, then run:

```powershell
python -m pip install -r backend\requirements.txt
python backend\ml_engine\training\process_crop_pest.py
python -m backend.ml_engine.ensemble.tune_optuna --task all --trials 20
python -m backend.ml_engine.ensemble.train_ensemble --task all
```

Each task writes its own `ensemble_model.joblib`, `scaler.joblib`,
`best_parameters.json`, per-model Optuna trial CSVs, and `evaluation_report.json`
under `models/ensemble/<task>/`. An `artifact_manifest.json` records the
contract version, processed-data SHA-256, ordered features, class-ID mapping,
training-only feature statistics, preprocessing settings, dependency versions,
and SHA-256 hashes for the model artifacts. The report includes individual and
ensemble accuracy, macro precision/recall/F1, classification reports, and
confusion matrices.

To regenerate a comparative evaluation of the saved artifacts on the exact same
held-out split for each task, run:

```powershell
python -m backend.ml_engine.ensemble.benchmark_comparison --task all
```

This verifies the processed-data hash and saved test predictions, then writes
overall and per-class metric tables, confusion-matrix CSVs, test predictions,
misclassified edge cases, three 300-DPI figures per task, and the report section
to `data/reports/model_comparison/`.

Inference verifies the manifest, artifact hashes, dependency versions, model
feature order, class mapping, and standalone scaler before predicting. Inputs
outside the training 1st-99th percentile range are returned with explicit
distribution warnings; missing, non-finite, or incorrectly named features are
rejected. Re-run tuning and training whenever the dataset or feature contract
changes.

For inference:

```python
from backend.ml_engine.ensemble.predict import predict

result = predict(
    "crop_recommendation",
    {
        "nitrogen_mgkg": 90,
        "phosphorus_mgkg": 42,
        "potassium_mgkg": 43,
        "temperature_c": 20.9,
        "humidity_pct": 82,
        "ph": 6.5,
        "rainfall_mm": 203,
    },
)
```

`predict` returns the predicted class, probability confidence (0-1), and
percentage confidence. The existing image-based `backend/ml_engine/predict.py`
is not changed.
