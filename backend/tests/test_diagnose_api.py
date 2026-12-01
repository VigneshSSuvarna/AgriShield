from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from backend.main import app


VALID_PAYLOAD = {
    "N": 15.0,
    "P": 18.0,
    "K": 14.0,
    "Soil_pH": 5.2,
    "Temp": 35.0,
    "Humidity": 85.0,
    "Moisture": 15.0,
    "Rainfall": 120.0,
    "planned_actions": ["irrigate", "apply_nitrogen"],
    "n_requirement_confirmed": True,
    "p_requirement_confirmed": True,
    "k_requirement_confirmed": True,
    "irrigation_required": True,
    "waterlogging_risk": False,
    "acidity_confirmed": True,
    "alkalinity_confirmed": False,
    "registered_treatment_available": True,
}


def test_lifespan_initializes_app_state_once():
    mock_model = MagicMock()
    mock_model.classes_ = ["Healthy Crop", "Fungal Blight Surge"]
    mock_model.predict_proba.return_value = [[0.8, 0.2]]
    mock_scaler = MagicMock()
    mock_scaler.transform.side_effect = lambda x: x

    def _fake_load(path):
        return mock_scaler if "scaler" in str(path).lower() else mock_model

    orig_exists = Path.exists

    def _fake_exists(path_obj):
        if str(path_obj).endswith(".joblib"):
            return True
        return orig_exists(path_obj)

    with patch("backend.main.joblib.load", side_effect=_fake_load) as mock_load:
        with patch.object(Path, "exists", _fake_exists):
            with TestClient(app) as client:
                assert hasattr(client.app.state, "model")
                assert hasattr(client.app.state, "scaler")
                assert hasattr(client.app.state, "feature_order")
                assert hasattr(client.app.state, "shap_explainer")
                initial_calls = mock_load.call_count

                with patch(
                    "backend.main.format_diagnosis_markdown",
                    return_value=("### Diagnosis Summary\n- **Primary Prediction:** Healthy Crop (80% confidence)", 0.01),
                ):
                    res = client.post("/diagnose", json=VALID_PAYLOAD)
                    assert res.status_code == 200

                assert mock_load.call_count == initial_calls


def test_diagnose_valid_request_returns_200():
    with patch(
        "backend.main.format_diagnosis_markdown",
        return_value=("### Diagnosis Summary\n- **Primary Prediction:** Healthy Crop (80% confidence)", 0.01),
    ):
        with TestClient(app) as client:
            response = client.post("/diagnose", json=VALID_PAYLOAD)

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["prediction"], str)
    assert isinstance(body["probabilities"], dict)
    assert isinstance(body["markdown_metrics"], str)
    assert len(body["truth_table_flags"]) == 10
    assert len(body["shap_drivers"]) > 0


def test_diagnose_invalid_schema_returns_422():
    bad_payload = dict(VALID_PAYLOAD)
    bad_payload["Soil_pH"] = 99.0

    with TestClient(app) as client:
        response = client.post("/diagnose", json=bad_payload)

    assert response.status_code == 422


def test_diagnose_llm_failure_falls_back_to_200_markdown():
    with patch(
        "backend.main.format_diagnosis_markdown",
        side_effect=TimeoutError("LLM request timed out"),
    ):
        with TestClient(app) as client:
            response = client.post("/diagnose", json=VALID_PAYLOAD)

    assert response.status_code == 200
    body = response.json()
    assert "### Diagnosis Summary" in body["markdown_metrics"]
    assert "### Agronomic Action Matrix" in body["markdown_metrics"]
    assert "### Key Sensor Drivers (SHAP)" in body["markdown_metrics"]


def test_cors_headers_on_preflight():
    with TestClient(app) as client:
        response = client.options(
            "/diagnose",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )

    assert response.status_code in (200, 204)
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"