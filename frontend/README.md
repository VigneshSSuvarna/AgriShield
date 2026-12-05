# AgriShield — Explainable Crop Health & Pest Expert System

AgriShield is a full-stack agronomic decision-support platform scoped to **3 crops (Tomato, Potato, Corn)** and **9 leaf disease/health classes**, combining a **MobileNetV2 Leaf Disease Classifier** (`best_agri_finetuned.keras`), a **Soft-Voting ML Ensemble** (Random Forest, XGBoost, LightGBM), **SHAP feature attribution**, **R1–R10 Boolean agronomic rules with counterfactual remediation**, **LLM-synthesized Markdown reporting**, and **Aiven PostgreSQL diagnostic history**.

- **Frontend (Vercel):** `[https://agri-shield-black.vercel.app](https://agri-shield-black.vercel.app)`
- **Backend API (Render):** `[https://agrishield-ifci.onrender.com](https://agrishield-ifci.onrender.com)`

---

## Supported Crops & Leaf Classes

Defined in `models/class_names.json`:

| Crop | Classes |
| :--- | :--- |
| **Corn (Maize)** | `Corn_(maize)___Common_rust_`, `Corn_(maize)___Northern_Leaf_Blight`, `Corn_(maize)___healthy` |
| **Potato** | `Potato___Early_blight`, `Potato___Late_blight`, `Potato___healthy` |
| **Tomato** | `Tomato___Early_blight`, `Tomato___Late_blight`, `Tomato___healthy` |

---

## System Architecture & Data Flow

```mermaid
flowchart LR
    UI[React + Vite Frontend] -->|POST /diagnose-image JPG/PNG| API[FastAPI Backend]
    UI -->|POST /diagnose JSON| API
    UI -->|GET /history| API

    API --> IMG[Pillow 224x224 RGB [-1, 1] Tensor]
    IMG --> CNN[MobileNetV2 Leaf Classifier]

    API --> PRE[Schema Validation & StandardScaler]
    PRE --> ML[Soft-Voting Ensemble: RF + XGB + LGBM]
    PRE --> SHAP[SHAP Explainer / EnsembleSHAP]
    PRE --> RULES[Truth Table R1-R10 + Counterfactuals]

    ML --> CONTRACT[Diagnosis Contract]
    SHAP --> CONTRACT
    RULES --> CONTRACT

    CONTRACT --> LLM[prompt_templates.py + llm_client.py]
    LLM --> DB[(Aiven PostgreSQL: diagnosis_logs)]
    CNN --> DB
    LLM --> UI
    CNN --> UI
    DB --> UI