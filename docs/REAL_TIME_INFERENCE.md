# AgriShield — Real-Time Inference & Truth-Table Runtime Guide

## 1. Runtime Architecture

AgriShield combines three runtime inference and explainability pipelines in Python:

1. **Tabular Crop & Pest Soft-Voting Ensemble (`backend/ml_engine/ensemble/predict.py`):**
   - Loads pre-trained scikit-learn `Pipeline` (`SimpleImputer(strategy="median")` + `StandardScaler` + `VotingClassifier(voting="soft")` wrapping `RandomForestClassifier`, `XGBClassifier`, and `LGBMClassifier`).
   - Validates and clamps sensor inputs via `backend/ml_engine/input_validation.py`, checks 1st–99th percentile training distribution bounds from `artifact_manifest.json`, and returns calibrated probabilities across all trained classes.
   - Optionally computes **SHAP** attributions (`backend/xai_rules/ensemble_shap.py`) and **three-valued Boolean rule evaluations** (`backend/xai_rules/truth_table.py`).

2. **Leaf Disease Image Classifier (`backend/ml_engine/predict.py`):**
   - Primary runtime: **ONNX Runtime** (`CPUExecutionProvider`, single-threaded session options) running `models/best_agri_finetuned.onnx`.
   - Automatic fallback: **TensorFlow/Keras** running `models/best_agri_finetuned.keras` when ONNX Runtime or the `.onnx` artifact is unavailable.
   - Classifies leaf photographs into the 9 trained Tomato, Potato, and Corn classes defined in `models/class_names.json`.

3. **Three-Valued Symbolic Truth-Table Evaluator (`backend/xai_rules/truth_table.py`):**
   - Implements rules `R1`–`R10` using Kleene three-valued Boolean logic (`TRUE`, `FALSE`, `UNKNOWN`) as documented in `backend/xai_rules/BOOLEAN_LOGIC_METHODOLOGY.md`.
   - Classifies rules into `active_rules` (`TRUE`), `blocked_rules` (`FALSE`), and `unknown_rules` (`UNKNOWN`) with per-condition status and counterfactual explanations.

---

## 2. Model Artifact Locations

| Artifact | Path | Purpose |
| --- | --- | --- |
| Crop Ensemble Pipeline | `models/ensemble/crop_recommendation/ensemble_model.joblib` | Imputer + scaler + soft-voting RF/XGB/LGBM (22 crops) |
| Crop Standalone Scaler | `models/ensemble/crop_recommendation/scaler.joblib` | Verified against pipeline scaler |
| Crop Class Labels | `models/ensemble/crop_recommendation/class_names.json` | Ordered 22 crop labels |
| Crop Contract Manifest | `models/ensemble/crop_recommendation/artifact_manifest.json` | SHA-256 hashes, feature statistics, package contract |
| Pest Ensemble Artifacts | `models/ensemble/pest_prediction/` | 9-feature, 11-class pest ensemble artifacts |
| Leaf Classifier (ONNX) | `models/best_agri_finetuned.onnx` | Primary MobileNetV2 9-class leaf disease model |
| Leaf Classifier (Keras) | `models/best_agri_finetuned.keras` | Fallback Keras model |
| Leaf Class Names | `models/class_names.json` | Ordered 9 leaf class labels |
| SHAP Background Data | `data/processed/processed_crop_pest.csv` | Reference background distribution (seed 42) |

---

## 3. Installation Instructions

All runtime inference dependencies are listed in `backend/requirements.txt` (verified in `.venv_model314` on Python 3.14.2):

- `numpy==2.5.4`, `pandas==3.1.1`, `scikit-learn==1.9.1`
- `xgboost==3.4.1`, `lightgbm==4.7.0`, `joblib==1.6.0`
- `onnxruntime==1.32.0`, `pillow==13.0.0`, `shap==0.54.1`, `pytest==9.2.0`
- Optional Keras fallback / TF Grad-CAM: `tensorflow==2.22.0rc0`, `keras==3.16.0`

Install runtime dependencies from the repository root:

```powershell
python -m pip install -r backend\requirements.txt
```

---

## 4. Sensor Inference Usage (`backend/ml_engine/ensemble/predict.py`)

```python
from backend.ml_engine.ensemble.predict import predict_sensor_diagnosis

result = predict_sensor_diagnosis(
    {
        "N": 90,
        "P": 42,
        "K": 43,
        "pH": 6.5,
        "temperature": 25.5,
        "humidity": 80,
        "moisture": 60,
        "rainfall": 200,
    },
    include_shap=True,
    include_rules=True,
)
```

Direct CLI check:

```powershell
python backend/ml_engine/ensemble/predict.py
```

### Sensor Input Schema

- Required model features (`crop_recommendation`, exact order):
  `nitrogen_mgkg` (`N`), `phosphorus_mgkg` (`P`), `potassium_mgkg` (`K`), `temperature_c` (`temperature` / `Temp`), `humidity_pct` (`humidity` / `Humidity`), `ph` (`pH` / `Soil_pH`), `rainfall_mm` (`rainfall` / `Rainfall`).
- Optional rule inputs: `moisture` / `Moisture`, `water_depletion`, and Boolean flags `N_REQUIREMENT_CONFIRMED`, `P_REQUIREMENT_CONFIRMED`, `K_REQUIREMENT_CONFIRMED`, `IRRIGATION_REQUIRED`, `WATERLOGGING_RISK`, `ACIDITY_CONFIRMED`, `ALKALINITY_CONFIRMED`, `DISEASE_CONFIRMED`, `REGISTERED_TREATMENT_AVAILABLE`.
- Missing required values, `None`, `bool`, `NaN`, and `inf` raise `ValueError` (never silently replaced with `0`).

### Sensor Output Schema

```json
{
  "task": "crop_recommendation",
  "predicted_label": "jute",
  "confidence": 0.800426,
  "probabilities": {"jute": 0.800426, "rice": 0.196594},
  "original_inputs": {},
  "validated_inputs": {},
  "validation": {
    "is_valid": true,
    "clamped_features": [],
    "anomalies": [],
    "warnings": []
  },
  "feature_order": ["nitrogen_mgkg", "phosphorus_mgkg", "potassium_mgkg", "temperature_c", "humidity_pct", "ph", "rainfall_mm"],
  "shap": {
    "available": true,
    "predicted_class": "jute",
    "base_value": 0.067158,
    "top_features": [],
    "feature_contributions": {},
    "additivity_error": 4.44e-16
  },
  "rules": {
    "active_rules": [],
    "blocked_rules": [],
    "unknown_rules": [],
    "rule_details": {},
    "summary": {"total_rules": 10, "active_count": 0, "blocked_count": 8, "unknown_count": 2}
  },
  "inference_time_ms": 15.26
}
```

---

## 5. Leaf Image Inference Usage (`backend/ml_engine/predict.py`)

```python
from backend.ml_engine.predict import predict_leaf_disease

result = predict_leaf_disease("frontend/public/images/corn_common_rust.JPG")
```

Direct CLI check:

```powershell
python backend/ml_engine/predict.py "frontend/public/images/corn_common_rust.JPG"
```

### Preprocessing Requirements

Matches `backend/ml_engine/training/finetune_model.py` and `evaluate_model.py`:
1. Validate file presence, non-empty bytes, image integrity (`Image.verify()`), and format (`JPEG`, `PNG`, `WEBP`).
2. Convert to `RGB` channel order.
3. Resize to `224 x 224` using bilinear resampling.
4. Normalize pixel values `[0, 255]` to `[-1.0, 1.0]` (`(arr / 127.5) - 1.0`, `float32`).
5. Add batch dimension `(1, 224, 224, 3)` (automatically transposed to `(1, 3, 224, 224)` only if an ONNX input requires NCHW).
6. Apply softmax only if the raw output vector is logits rather than probabilities.

### Supported 9 Leaf Classes (`models/class_names.json`)

0. `Corn_(maize)___Common_rust_`
1. `Corn_(maize)___Northern_Leaf_Blight`
2. `Corn_(maize)___healthy`
3. `Potato___Early_blight`
4. `Potato___Late_blight`
5. `Potato___healthy`
6. `Tomato___Early_blight`
7. `Tomato___Late_blight`
8. `Tomato___healthy`

---

## 6. Model Caching Behavior

- **Ensemble (`_MODEL_CACHE_LOCK` / `_MODEL_CACHE`):** Validates SHA-256 artifact checksums, schema order, scaler parity, and package compatibility once per task, then serves subsequent calls from memory.
- **Leaf Classifier (`_LEAF_CACHE_LOCK`):** Caches the ONNX `InferenceSession`, optional Keras model, and validated class list once per resolved artifact path.
- **SHAP (`_SHAP_CACHE_LOCK`):** Caches `EnsembleSHAP` (`shap.Explainer(..., algorithm="exact")`) keyed by model instance and background sample size.

---

## 7. SHAP Integration

- `EnsembleSHAP` (`backend/xai_rules/ensemble_shap.py`) receives the exact 7 validated features in canonical `CROP_FEATURES` order.
- Explains the model's predicted class index (`argmax(predict_proba)`), supports 3D/2D/list SHAP output shapes, converts all NumPy scalars to native Python floats, and reports `additivity_error` (`< 1e-15` observed).
- If SHAP fails, `predict_sensor_diagnosis(..., include_shap=True)` sets `shap.available = False` with the error message and never fabricates attribution values.

---

## 8. Three-Valued Boolean Logic & Rules `R1`–`R10`

Implemented in `backend/xai_rules/truth_table.py` per `backend/xai_rules/BOOLEAN_LOGIC_METHODOLOGY.md`:

- **States:** `TRUE`, `FALSE`, `UNKNOWN`.
- **Kleene Operators:**
  - `logic_and`: `FALSE AND UNKNOWN = FALSE`, `TRUE AND UNKNOWN = UNKNOWN`, `TRUE AND TRUE = TRUE`.
  - `logic_or`: `TRUE OR UNKNOWN = TRUE`, `FALSE OR UNKNOWN = UNKNOWN`, `FALSE OR FALSE = FALSE`.
  - `logic_not`: `NOT TRUE = FALSE`, `NOT FALSE = TRUE`, `NOT UNKNOWN = UNKNOWN`.
- `to_three_valued()` rejects Python truthiness so strings such as `"UNKNOWN"` or `None` never coerce to `True` or `False`.
- **Rule Summary (`R1`–`R10`):**
  - `R1`: `(N < N_CRITICAL) ∧ N_REQUIREMENT_CONFIRMED`
  - `R2`: `(P < P_CRITICAL) ∧ P_REQUIREMENT_CONFIRMED`
  - `R3`: `(K < K_CRITICAL) ∧ K_REQUIREMENT_CONFIRMED`
  - `R4`: `(water_depletion ≥ RAW_THRESHOLD) ∧ IRRIGATION_REQUIRED`
  - `R5`: `(Moisture ≥ M_WATERLOGGING) ∧ WATERLOGGING_RISK`
  - `R6`: `(Soil_pH < PH_MIN_CROP) ∧ ACIDITY_CONFIRMED`
  - `R7`: `(Soil_pH > PH_MAX_CROP) ∧ ALKALINITY_CONFIRMED`
  - `R8`: `(Temp > T_MAX_CROP) ∧ (Moisture < M_STRESS_CROP)`
  - `R9`: `(Humidity > H_DISEASE_THRESHOLD) ∧ (T_MIN_PATHOGEN ≤ Temp ≤ T_MAX_PATHOGEN)`
  - `R10`: `DISEASE_CONFIRMED ∧ REGISTERED_TREATMENT_AVAILABLE`
- Runtime calls use `evaluate_all_rules()` (fast single-state classification into `active_rules`, `blocked_rules`, `unknown_rules`), kept separate from `generate_truth_table()` (all `2^9 = 512` combinations).

---

## 9. Testing Commands & Measured Timings

```powershell
python backend/ml_engine/ensemble/predict.py
python backend/ml_engine/predict.py "frontend/public/images/corn_common_rust.JPG"
pytest backend/tests/test_truth_table.py backend/tests/test_ensemble_predict.py backend/tests/test_leaf_predict.py backend/tests/test_inference_integration.py -v
python backend/tests/smoke_test_inference.py
pytest backend/tests/ -v
```

Measured local timings (`.venv_model314`, CPU):
- **Ensemble cold-start load + inference:** `352.161 ms` (artifact load `336.51 ms`)
- **Ensemble warm inference (prediction + validation):** `15.045 ms`–`15.26 ms`
- **Combined prediction + SHAP + truth-table (`R1`–`R10`):** `2212.348 ms`–`2218.45 ms` (includes initial SHAP explainer construction)
- **Leaf ONNX inference:** cold `172.54 ms`–`279.389 ms`, warm `38.80 ms`

---

## 10. Known Limitations & Troubleshooting

- **Crop vs. Disease Scope:** `crop_recommendation` predicts 22 crops (`apple`..`watermelon`), while the leaf CNN classifies 9 classes across Tomato, Potato, and Corn.
- **Training-Only Packages:** `optuna` and `imbalanced-learn` are required only for training (`backend/requirements-train.txt`), not runtime inference (`backend/requirements.txt`).
- **Pre-existing API Test Note:** `backend/tests/test_diagnose_api.py::test_diagnose_clamps_extreme_readings_and_returns_warnings` fails locally when `backend/.env` overrides `SENSOR_FEATURE_ORDER` to 7 features while the test fixture supplies an 8-feature mock scaler.
