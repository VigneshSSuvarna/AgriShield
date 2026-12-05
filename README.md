# AgriShield

AgriShield is a crop leaf disease detection and agronomic decision-support web application built with **React 19 + Vite + Tailwind CSS v3** on the frontend and **FastAPI** on the backend.

It identifies crop leaf conditions from a photograph across **3 crops (Tomato, Potato, Corn)** and **9 classes**, and optionally combines image diagnosis with field sensor readings, explainable agronomic rules (`R1`–`R10`), SHAP feature attribution, and structured Markdown reports.

---

## Supported Crops & Classes

Defined in `models/class_names.json`:

| Crop | Classes |
| --- | --- |
| **Corn (Maize)** | `Corn_(maize)___Common_rust_`, `Corn_(maize)___Northern_Leaf_Blight`, `Corn_(maize)___healthy` |
| **Potato** | `Potato___Early_blight`, `Potato___Late_blight`, `Potato___healthy` |
| **Tomato** | `Tomato___Early_blight`, `Tomato___Late_blight`, `Tomato___healthy` |

---

## How It Works

### 1. Leaf Image Detection (`POST /diagnose-image`)
- **Frontend (`frontend/src/pages/Detection.jsx`, `frontend/src/services/api.js`):**
  - Supports **Take a Photo** (`capture="environment"`) and **Upload Image**.
  - Validates **JPG/PNG** files up to **10 MB** client-side, displays an image preview, and sends the file via `multipart/form-data` with a 30-second timeout and `AbortController` cancellation.
  - Checks `GET /health` on startup to verify backend reachability and whether the image model is loaded.
- **Backend (`backend/main.py`):**
  - Loads `models/best_agri_finetuned.keras` (fine-tuned MobileNetV2) and `models/class_names.json` once at startup using Keras 3 (`KERAS_BACKEND=torch`).
  - Decodes and verifies the uploaded image with Pillow (rejects empty, corrupted, non-JPG/PNG, or >10 MB uploads with `400`/`415`/`413`).
  - Preprocesses identically to training: RGB conversion, bilinear resize to `224x224`, and scaling `[0, 255]` to `[-1, 1]`.
  - Supports only tomato, potato, and corn leaves. Monochrome/non-leaf-like images are rejected before classification; predictions below the 75% minimum confidence are shown as uncertain, not healthy or diseased.
  - Returns `{ prediction, confidence, probabilities, is_low_confidence, classification_status, model_version, message }`, where `classification_status` is `healthy`, `diseased`, `uncertain`, or `unsupported`.
  - The classifier is closed-set: confidence and image-color screening cannot guarantee that every visually similar, unsupported crop is identified correctly. A separate crop-verification model trained with non-target examples is needed for stronger species-level rejection.

### 2. Optional Field Sensor & XAI Pipeline (`POST /diagnose`)
- Users can expand **"Add field sensor readings"** on the detection screen to supply `N`, `P`, `K`, `Soil_pH`, `Temp`, `Humidity`, `Moisture`, and `Rainfall` (validated against `backend/schemas.py`).
- When a trained sensor model (`backend/models/sensor_model.joblib`) is present:
  - `backend/ml_engine/predict.py` runs inference using `DEFAULT_FEATURE_ORDER` (`N, P, K, Soil_pH, Temp, Humidity, Moisture, Rainfall`) and optional `sensor_scaler.joblib`.
  - `backend/xai_rules/truth_table.py` evaluates agronomic rules `R1`–`R10` (`TRUE` / `FALSE` / `UNKNOWN`).
  - `backend/shap_explainer.py` computes top SHAP feature drivers (if `shap` is installed and explainer succeeds; otherwise `shap_available: false` and `shap_drivers: []`).
  - `backend/llm_formatter/llm_client.py` formats a Markdown diagnosis report using an OpenAI-compatible LLM (`LLM_API_KEY`) or falls back deterministically to `assemble_markdown_report`.
- If `sensor_model.joblib` is not present, `/diagnose` returns HTTP `503` (`"Model not loaded"`), while image-only detection continues to work normally.

### 3. Results & Disease Library
- **Results (`frontend/src/pages/Results.jsx`):** Displays the uploaded leaf photo, health status (`Healthy` / `Diseased` / `Uncertain`), confidence gauge, top-3 class probabilities, symptoms, management recommendations, cause, and (when sensor data is returned) SHAP drivers, the interactive Truth Table Matrix Viewer, and the Markdown Metric Report Card. A separate **"View Sample Diagnosis Report"** mode is available for demonstration without calling the AI model.
- **Disease Library (`frontend/src/pages/DiseaseInfo.jsx`, `frontend/src/data/diseases.js`):** Searchable, crop-filterable field guide for all 9 supported classes.

---

## Project Structure

```text
AgriShield/
├── backend/
│   ├── main.py                     # FastAPI app, /health, /diagnose-image, /diagnose
│   ├── schemas.py                  # Pydantic request/response schemas
│   ├── shap_explainer.py           # SHAP feature attribution helper
│   ├── llm_formatter/              # LLM + deterministic Markdown report formatter
│   ├── ml_engine/
│   │   ├── predict.py              # Sensor diagnosis inference helper
│   │   ├── ensemble/               # Sensor/pest ensemble training & prediction
│   │   ├── training/               # Dataset prep & CNN training/evaluation scripts
│   │   └── diagnostics/            # Dataset inspection & error analysis scripts
│   ├── xai_rules/                  # R1-R10 agronomic truth-table rules
│   ├── tests/                      # API, XAI truth-table, and LLM fallback tests
│   ├── requirements.txt            # Runtime API dependencies
│   └── requirements-train.txt      # Training & diagnostic dependencies (-r requirements.txt)
├── data/
│   ├── processed/                  # Split metadata and processed crop/pest CSV
│   └── reports/                    # Dataset inspection report (dataset_report.txt)
├── frontend/
│   ├── src/
│   │   ├── App.jsx                 # Page state, health check, detection orchestration
│   │   ├── services/api.js         # Axios client for /health, /diagnose-image, /diagnose
│   │   ├── components/             # Navbar, MarkdownReport, TruthTableCard, BotanicalIcons
│   │   ├── pages/                  # Home, Detection, Results, DiseaseInfo
│   │   └── data/diseases.js        # Disease descriptions, symptoms, management
│   └── .env.example                # VITE_API_URL template
└── models/
    ├── best_agri_finetuned.keras   # Trained MobileNetV2 leaf-disease classifier
    └── class_names.json            # Ordered 9 class labels
```

---

## Setup & Running Locally

### Prerequisites
- **Python 3.10+** (tested on Python 3.13 with `keras`, `torch`, `h5py`, `pillow`, `fastapi`, `uvicorn`, `joblib`, `numpy`, `scikit-learn`)
- **Node.js 18+** and `npm`

### 1. Backend
From the repository root (`AgriShield/`):

```bash
pip install -r backend/requirements.txt
# Optional, for training/diagnostic scripts only:
# pip install -r backend/requirements-train.txt
```

Optional environment configuration (`backend/.env`, see `backend/.env.example`):
- `LLM_API_KEY` — API key for Groq or OpenRouter (optional; falls back to deterministic Markdown if unset)
- `IMAGE_CONFIDENCE_THRESHOLD` — confidence threshold for image predictions; values below `0.75` are raised to the minimum supported threshold
- `SENSOR_MODEL_PATH` / `SENSOR_SCALER_PATH` — paths to optional sensor `.joblib` artifacts

Start the API server:

```bash
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend
From `frontend/`:

```bash
cd frontend
npm install
cp .env.example .env   # sets VITE_API_URL=http://localhost:8000
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Returns `{ status, model_loaded, scaler_loaded, shap_loaded, image_model_loaded }` |
| `POST` | `/diagnose-image` | `multipart/form-data` (`file` field, JPG/PNG, max 10 MB) -> leaf disease prediction & probabilities |
| `POST` | `/diagnose` | JSON sensor payload -> sensor prediction, R1–R10 truth-table flags, SHAP drivers, Markdown report (returns `503` if `sensor_model.joblib` is not loaded) |

---

## Verification & Tests

Run backend tests from the repository root:

```bash
python -m pytest backend
```

Build and lint the frontend:

```bash
cd frontend
npm run build
npm run lint
```

---

## Known Limitations
- **Closed-set image classifier:** `best_agri_finetuned.keras` is trained on 9 leaf classes (`Tomato`, `Potato`, `Corn`) without a dedicated "non-leaf" or "blurry" rejection class, so out-of-distribution or heavily blurred photos may still receive a high-confidence prediction.
- **Optional sensor model:** `backend/models/sensor_model.joblib` and `backend/models/sensor_scaler.joblib` are not bundled in the repository; `/diagnose` returns `503 Model not loaded` until trained sensor artifacts are provided.

---

## Troubleshooting: Backend not reachable

1. **Run `uvicorn` from the repository root (`AgriShield/`):**
   Do not start `uvicorn` from inside `backend/`. Run `uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000` from the repo root, or use `run_backend.bat` (Windows) / `./run_backend.sh` (Mac/Linux).
2. **Verify the health endpoint:**
   Open [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) in your browser. A healthy backend returns HTTP `200` with `"image_model_loaded": true`.
3. **Deployed frontend (Vercel):**
   In your Vercel project settings, set `VITE_API_URL` to your deployed backend URL (for example, your Render service URL) and redeploy so the frontend does not fall back to `http://127.0.0.1:8000`.

# AgriShield — Explainable Crop Health & Pest Expert System

AgriShield is a full-stack agronomic decision-support platform combining a **Soft-Voting ML Ensemble** (Random Forest, XGBoost, LightGBM), a **MobileNetV2 Leaf Disease Classifier**, **SHAP feature attributions**, a **10-rule Boolean Agronomic Truth-Table Engine**, **LLM-synthesized Markdown reporting**, and **PostgreSQL diagnostic history**.

- **Frontend (Vercel):** `https://agri-shield-black.vercel.app`
- **Backend API (Render):** `https://agrishield-ifci.onrender.com`

---

## System Architecture & Data Flow

```mermaid
flowchart LR
    UI[React + Vite Frontend] -->|POST /diagnose JSON| API[FastAPI Backend]
    UI -->|POST /diagnose-image JPG/PNG| API
    UI -->|GET /history| API

    API --> PRE[Input Validation & StandardScaler]
    PRE --> ML[Soft-Voting Ensemble: RF + XGB + LGBM]
    PRE --> SHAP[SHAP Feature Explainer]
    PRE --> RULES[10-Rule Boolean Truth Table Engine]

    ML --> CONTRACT[Structured Diagnosis Contract]
    SHAP --> CONTRACT
    RULES --> CONTRACT

    CONTRACT --> LLM[LLM Formatter: prompt_templates.py + Fallback]
    LLM --> DB[(Aiven PostgreSQL: diagnosis_logs)]
    LLM --> UI
    DB --> UI

    API -->|224x224 Normalized Tensor| CNN[MobileNetV2 Leaf Model]
    CNN --> DB
    CNN --> UI

    # AgriShield — Crop Health & Pest Expert System

AgriShield combines tabular sensor ensemble diagnosis, leaf disease image classification (ONNX Runtime), SHAP feature attribution, Boolean agronomic truth-table validation, LLM-formatted Markdown reports with deterministic fallback, and persistent diagnostic history logging in PostgreSQL.

- **Frontend:** `https://agri-shield-black.vercel.app`
- **Backend API:** `https://agrishield-ifci.onrender.com`

---

## System Architecture & Data Flow

```text
+-----------------------------------+
|      Frontend (React + Vite)      |
|  [https://agri-shield-black.vercel.app](https://agri-shield-black.vercel.app)
+-----------------+-----------------+
                  |
       +----------+----------+
       |                     |
       v                     v
POST /diagnose       POST /diagnose-image     GET /history & GET /health
       |                     |                     |
       +----------+----------+---------------------+
                  |
                  v
+-------------------------------------------------------------------+
|                  FastAPI Backend (backend/main.py)                |
|  - Lifespan loads sensor model/scaler & initializes DB            |
|  - Lazy-loads SHAP & best_agri_finetuned.onnx (onnxruntime CPU)  |
+----+--------------------+--------------------+--------------------+
     |                    |                    |
     v                    v                    v
[Sensor Pipeline]   [Image Pipeline]     [LLM & Fallback]
- predict.py        - JPG/PNG check      - prompt_templates.py
- shap_explainer    - (1,224,224,3)      - llm_client.py
- truth_table.py      norm [-1, 1]       - Deterministic Markdown
                    - ONNX inference       fallback (<0.5s)
     |                    |                    |
     +--------------------+--------------------+
                          |
                          v
           +------------------------------+
           | Aiven PostgreSQL (db.py)     |
           | diagnosis_logs table         |
           +------------------------------+