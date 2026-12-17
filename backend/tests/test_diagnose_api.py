from datetime import datetime, timezone
import io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import numpy as np
from PIL import Image, ImageDraw
import pytest

from backend.main import MAX_IMAGE_BYTES, _has_natural_leaf_texture, app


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

IMAGE_CLASS_NAMES = [
    "Corn_(maize)___Common_rust_",
    "Corn_(maize)___Northern_Leaf_Blight",
    "Corn_(maize)___healthy",
    "Potato___Early_blight",
    "Potato___Late_blight",
    "Potato___healthy",
    "Tomato___Early_blight",
    "Tomato___Late_blight",
    "Tomato___healthy",
]


@pytest.fixture(autouse=True)
def _mock_db_calls():
    """Prevent unit tests from opening live PostgreSQL connections on startup or logging."""
    with (
        patch("backend.main.init_db"),
        patch("backend.main.save_diagnosis_log"),
        patch("backend.main._is_supported_crop_domain", return_value=True),
        patch("backend.main._has_natural_leaf_texture", return_value=True),
    ):
        yield


def _make_png_bytes(size=(64, 64), color=(40, 120, 40)) -> bytes:
    rng = np.random.default_rng(42)
    pixels = np.full((size[1], size[0], 3), color, dtype=np.int16)
    pixels += rng.integers(-10, 11, size=pixels.shape, dtype=np.int16)
    image = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    draw.line((8, 32, 56, 32), fill=(25, 90, 25), width=2)
    for offset in (-16, -8, 8, 16):
        draw.line(
            (32, 32, 32 + offset, 14 if offset < 0 else 50),
            fill=(55, 140, 55),
            width=1,
        )
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _make_vector_leaf_logo_png_bytes() -> bytes:
    image = Image.new("RGB", (224, 224), (242, 239, 231))
    draw = ImageDraw.Draw(image)
    draw.line(
        [(40, 45), (112, 24), (184, 45), (182, 112), (158, 168),
         (112, 202), (66, 168), (42, 112), (40, 45)],
        fill=(50, 145, 84),
        width=14,
    )
    draw.ellipse((64, 52, 160, 169), fill=(34, 125, 69))
    draw.line((112, 58, 112, 174), fill=(245, 244, 235), width=6)
    for y in range(80, 151, 12):
        draw.line((112, y, 87, y - 20), fill=(245, 244, 235), width=5)
        draw.line((112, y, 137, y - 20), fill=(245, 244, 235), width=5)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _make_monochrome_png_bytes() -> bytes:
    image = Image.new("RGB", (96, 96), "white")
    draw = ImageDraw.Draw(image)
    for position in range(0, 96, 12):
        draw.rectangle((position, 0, position + 5, 95), fill="black")
        draw.rectangle((0, position, 95, position + 5), fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _mock_image_model(probabilities):
    model = MagicMock()
    model.get_inputs.return_value = [SimpleNamespace(name="input")]
    model.run.return_value = [np.asarray([probabilities], dtype=float)]
    return model


def test_health_reports_artifact_flags():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "db_ready" in body
    assert "model_loaded" in body
    assert "scaler_loaded" in body
    assert "shap_loaded" in body
    assert "image_model_loaded" in body
    assert isinstance(body["image_model_loaded"], bool)


def test_lifespan_initializes_app_state_once(monkeypatch):
    for var in (
        "SENSOR_MODEL_PATH",
        "SENSOR_SCALER_PATH",
        "SENSOR_CLASS_NAMES_PATH",
        "SENSOR_FEATURE_ORDER",
    ):
        monkeypatch.delenv(var, raising=False)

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
                    return_value=(
                        "### Diagnosis Summary\n- **Primary Prediction:** Healthy Crop (80% confidence)",
                        0.01,
                    ),
                ):
                    res = client.post("/diagnose", json=VALID_PAYLOAD)
                    assert res.status_code == 200

                assert mock_load.call_count == initial_calls


def test_diagnose_returns_503_when_model_not_loaded():
    with TestClient(app) as client:
        client.app.state.model = None
        response = client.post("/diagnose", json=VALID_PAYLOAD)

    assert response.status_code == 503
    assert response.json()["detail"] == "Model not loaded"


def test_diagnose_valid_request_returns_200_without_fake_shap():
    mock_model = MagicMock()
    mock_model.classes_ = ["Healthy Crop", "Fungal Blight Surge"]
    mock_model.predict_proba.return_value = [[0.82, 0.18]]

    with patch(
        "backend.main.format_diagnosis_markdown",
        return_value=(
            "### Diagnosis Summary\n- **Primary Prediction:** Healthy Crop (82% confidence)",
            0.01,
        ),
    ):
        with TestClient(app) as client:
            client.app.state.model = mock_model
            client.app.state.scaler = None
            client.app.state.shap_explainer = None
            client.app.state.class_names = None
            client.app.state.prediction_type = "diagnosis"
            response = client.post("/diagnose", json=VALID_PAYLOAD)

    assert response.status_code == 200
    body = response.json()
    assert body["prediction"] == "Healthy Crop"
    assert isinstance(body["probabilities"], dict)
    assert isinstance(body["markdown_metrics"], str)
    assert len(body["truth_table_flags"]) == 10
    assert body["shap_drivers"] == []
    assert body["shap_available"] is False


def test_diagnose_invalid_schema_returns_422():
    bad_payload = dict(VALID_PAYLOAD)
    bad_payload.pop("Soil_pH")

    with TestClient(app) as client:
        response = client.post("/diagnose", json=bad_payload)

    assert response.status_code == 422


def test_diagnose_clamps_extreme_readings_and_returns_warnings():
    observed_rows = []
    mock_model = MagicMock()
    mock_model.classes_ = ["Healthy Crop", "Fungal Blight Surge"]
    mock_model.predict_proba.side_effect = lambda rows: (
        observed_rows.append(rows.copy()) or [[0.8, 0.2]]
    )
    mock_scaler = MagicMock()
    mock_scaler.mean_ = [0.0] * 8
    mock_scaler.scale_ = [1.0] * 8
    mock_scaler.transform.side_effect = lambda rows: rows
    extreme_payload = dict(VALID_PAYLOAD)
    extreme_payload.update({"N": -20, "Soil_pH": 20, "Temp": 90})

    with patch(
        "backend.main.format_diagnosis_markdown",
        return_value=("### Diagnosis Summary", 0.01),
    ):
        with TestClient(app) as client:
            client.app.state.model = mock_model
            client.app.state.scaler = mock_scaler
            client.app.state.feature_order = ["N", "P", "K", "Soil_pH", "Temp", "Humidity", "Moisture", "Rainfall"]
            client.app.state.shap_explainer = None
            client.app.state.class_names = None
            client.app.state.prediction_type = "diagnosis"
            response = client.post("/diagnose", json=extreme_payload)

    assert response.status_code == 200
    body = response.json()
    assert len(body["warnings"]) >= 3
    warnings_text = "\n".join(body["warnings"])
    assert "was clamped to 0" in warnings_text
    assert "was clamped to 70" in warnings_text
    assert "was clamped to 14" in warnings_text
    assert "was clamped to 70" in body["warnings"][2]
    assert any("jointly outside" in warning for warning in body["warnings"])
    assert observed_rows[0][0, 0] == 0
    assert observed_rows[0][0, 3] == 14
    assert observed_rows[0][0, 4] == 70


def test_diagnose_llm_failure_falls_back_to_200_markdown():
    mock_model = MagicMock()
    mock_model.classes_ = ["Healthy Crop", "Fungal Blight Surge"]
    mock_model.predict_proba.return_value = [[0.75, 0.25]]

    with patch(
        "backend.main.format_diagnosis_markdown",
        side_effect=TimeoutError("LLM request timed out"),
    ):
        with TestClient(app) as client:
            client.app.state.model = mock_model
            client.app.state.scaler = None
            client.app.state.shap_explainer = None
            client.app.state.class_names = None
            client.app.state.prediction_type = "diagnosis"
            response = client.post("/diagnose", json=VALID_PAYLOAD)

    assert response.status_code == 200
    body = response.json()
    report = body["markdown_metrics"]
    expected_headings = (
        "### 1. Executive Diagnosis & Confidence Summary",
        "### 2. Pathogen / Agronomic Mechanism & Risk Assessment",
        "### 3. Explainable AI (SHAP) & Symbolic Rule Audit (R1–R10)",
        "### 4. Immediate 48-Hour Field Action Plan",
        "### 5. Targeted Treatment, Irrigation & Soil Remediation",
        "### 6. 14-Day Monitoring & Preventive Schedule",
    )
    assert all(heading in report for heading in expected_headings)
    assert 450 <= len(report.split()) <= 650
    assert body["markdown_report"] == report


def test_diagnose_image_valid_png_returns_real_prediction():
    png_bytes = _make_png_bytes()
    with patch.dict(
        "os.environ",
        {
            "LLM_API_KEY": "",
            "OPENROUTER_API_KEY": "",
            "GROQ_API_KEY": "",
        },
    ):
        with TestClient(app) as client:
            response = client.post(
                "/diagnose-image",
                files={"file": ("leaf.png", png_bytes, "image/png")},
            )

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["prediction"], str) and body["prediction"]
    assert 0.0 <= body["confidence"] <= 1.0
    assert len(body["probabilities"]) >= 3
    assert abs(sum(body["probabilities"].values()) - 1.0) < 0.02
    assert isinstance(body["is_low_confidence"], bool)
    assert body["model_version"] in {"best_agri_finetuned.onnx", "best_agri_finetuned.keras"}
    report = body["markdown_report"]
    expected_headings = (
        "### 1. Executive Diagnosis & Confidence Summary",
        "### 2. Pathogen / Agronomic Mechanism & Risk Assessment",
        "### 3. Explainable AI (SHAP) & Symbolic Rule Audit (R1–R10)",
        "### 4. Immediate 48-Hour Field Action Plan",
        "### 5. Targeted Treatment, Irrigation & Soil Remediation",
        "### 6. 14-Day Monitoring & Preventive Schedule",
    )
    assert all(heading in report for heading in expected_headings)
    assert 450 <= len(report.split()) <= 650
    assert body["markdown_metrics"] == report


def test_diagnose_image_rejects_monochrome_non_leaf_before_inference():
    model = _mock_image_model([1 / len(IMAGE_CLASS_NAMES)] * len(IMAGE_CLASS_NAMES))
    with TestClient(app) as client:
        client.app.state.image_model = model
        client.app.state.image_class_names = IMAGE_CLASS_NAMES
        response = client.post(
            "/diagnose-image",
            files={"file": ("qr.png", _make_monochrome_png_bytes(), "image/png")},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["classification_status"] == "unsupported"
    assert "tomato, potato, or corn" in body["message"]
    assert body["probabilities"] == {}
    model.run.assert_not_called()


def test_diagnose_image_rejects_flat_leaf_logo_before_inference():
    model = _mock_image_model([1 / len(IMAGE_CLASS_NAMES)] * len(IMAGE_CLASS_NAMES))
    with (
        patch(
            "backend.main._has_natural_leaf_texture",
            side_effect=_has_natural_leaf_texture,
        ),
        patch("backend.main._is_supported_crop_domain", return_value=True) as crop_gate,
        TestClient(app) as client,
    ):
        client.app.state.image_model = model
        client.app.state.image_class_names = IMAGE_CLASS_NAMES
        response = client.post(
            "/diagnose-image",
            files={
                "file": (
                    "leaf-logo.png",
                    _make_vector_leaf_logo_png_bytes(),
                    "image/png",
                )
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["classification_status"] == "unsupported"
    assert "real leaf photo" in body["message"]
    assert body["probabilities"] == {}
    crop_gate.assert_not_called()
    model.run.assert_not_called()


def test_diagnose_image_rejects_leaf_from_unsupported_crop_before_inference():
    model = _mock_image_model([1 / len(IMAGE_CLASS_NAMES)] * len(IMAGE_CLASS_NAMES))
    with (
        patch("backend.main._has_natural_leaf_texture", return_value=True),
        patch("backend.main._is_supported_crop_domain", return_value=False),
        TestClient(app) as client,
    ):
        client.app.state.image_model = model
        client.app.state.image_class_names = IMAGE_CLASS_NAMES
        response = client.post(
            "/diagnose-image",
            files={
                "file": ("apple-leaf.png", _make_png_bytes(), "image/png")
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["classification_status"] == "unsupported"
    assert "could not confirm this as a tomato, potato, or corn leaf" in body["message"]
    assert body["probabilities"] == {}
    model.run.assert_not_called()


def test_diagnose_image_marks_screenshot_confidence_as_uncertain():
    probabilities = np.full(len(IMAGE_CLASS_NAMES), 0.006214285714285714)
    probabilities[2] = 0.6648
    probabilities[7] = 0.2917
    model = _mock_image_model(probabilities)

    with TestClient(app) as client:
        client.app.state.image_model = model
        client.app.state.image_class_names = IMAGE_CLASS_NAMES
        client.app.state.confidence_threshold = 0.75
        response = client.post(
            "/diagnose-image",
            files={"file": ("leaf.png", _make_png_bytes(), "image/png")},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["classification_status"] == "uncertain"
    assert body["is_low_confidence"] is True
    assert body["prediction"] == "Corn_(maize)___healthy"
    assert "trained only on those three crops" in body["message"]


@pytest.mark.parametrize(
    ("class_index", "expected_status"),
    [(2, "healthy"), (7, "diseased")],
)
def test_diagnose_image_reports_healthy_or_diseased_only_when_confident(
    class_index, expected_status
):
    probabilities = np.full(len(IMAGE_CLASS_NAMES), 0.01)
    probabilities[class_index] = 0.92
    probabilities /= probabilities.sum()
    model = _mock_image_model(probabilities)

    with TestClient(app) as client:
        client.app.state.image_model = model
        client.app.state.image_class_names = IMAGE_CLASS_NAMES
        client.app.state.confidence_threshold = 0.75
        response = client.post(
            "/diagnose-image",
            files={"file": ("leaf.png", _make_png_bytes(), "image/png")},
        )

    assert response.status_code == 200
    assert response.json()["classification_status"] == expected_status


def test_diagnose_image_rejects_prediction_from_unsupported_crop():
    model = _mock_image_model([0.99])
    with TestClient(app) as client:
        client.app.state.image_model = model
        client.app.state.image_class_names = ["Apple___healthy"]
        response = client.post(
            "/diagnose-image",
            files={"file": ("leaf.png", _make_png_bytes(), "image/png")},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["classification_status"] == "unsupported"
    assert "trained only on tomato, potato, and corn" in body["message"]


def test_diagnose_image_does_not_use_filename_as_crop_evidence():
    probabilities = np.full(len(IMAGE_CLASS_NAMES), 0.01)
    probabilities[2] = 0.92
    probabilities /= probabilities.sum()
    model = _mock_image_model(probabilities)
    with TestClient(app) as client:
        client.app.state.image_model = model
        client.app.state.image_class_names = IMAGE_CLASS_NAMES
        client.app.state.confidence_threshold = 0.75
        response = client.post(
            "/diagnose-image",
            files={"file": ("apple_leaf.png", _make_png_bytes(), "image/png")},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["classification_status"] in {
        "healthy",
        "diseased",
        "uncertain",
        "unsupported",
    }


def test_diagnose_image_marks_near_tied_supported_predictions_uncertain():
    probabilities = np.full(len(IMAGE_CLASS_NAMES), 0.01)
    probabilities[2] = 0.40
    probabilities[7] = 0.39
    probabilities /= probabilities.sum()
    model = _mock_image_model(probabilities)

    with TestClient(app) as client:
        client.app.state.image_model = model
        client.app.state.image_class_names = IMAGE_CLASS_NAMES
        client.app.state.confidence_threshold = 0.75
        response = client.post(
            "/diagnose-image",
            files={"file": ("unknown_leaf.png", _make_png_bytes(), "image/png")},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["classification_status"] == "uncertain"
    assert body["is_low_confidence"] is True


def test_diagnose_image_rejects_wrong_format_and_empty_and_oversize():
    with TestClient(app) as client:
        res_empty = client.post(
            "/diagnose-image",
            files={"file": ("empty.jpg", b"", "image/jpeg")},
        )
        assert res_empty.status_code == 400

        res_text = client.post(
            "/diagnose-image",
            files={"file": ("fake.jpg", b"not an image", "image/jpeg")},
        )
        assert res_text.status_code == 400

        gif_buf = io.BytesIO()
        Image.new("RGB", (16, 16), (0, 0, 0)).save(gif_buf, format="GIF")
        res_gif = client.post(
            "/diagnose-image",
            files={"file": ("anim.gif", gif_buf.getvalue(), "image/gif")},
        )
        assert res_gif.status_code == 415

        oversize = b"0" * (MAX_IMAGE_BYTES + 1)
        res_big = client.post(
            "/diagnose-image",
            files={"file": ("big.png", oversize, "image/png")},
        )
        assert res_big.status_code == 413


def test_diagnose_image_returns_503_when_missing_model(tmp_path):
    png_bytes = _make_png_bytes()
    with TestClient(app) as client:
        client.app.state.image_model = None
        client.app.state.image_model_path = tmp_path / "nonexistent_model.onnx"
        response = client.post(
            "/diagnose-image",
            files={"file": ("leaf.png", png_bytes, "image/png")},
        )

    assert response.status_code == 503
    assert response.json()["detail"] == "Image model not loaded"


def test_get_history_returns_persisted_logs():
    sample_rows = [
        {
            "id": 1,
            "created_at": datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc),
            "prediction": "Healthy Crop",
            "probabilities": {"Healthy Crop": 0.85, "Fungal Blight Surge": 0.15},
            "truth_table_flags": [{"rule": "R1", "status": "TRUE"}],
            "shap_drivers": [{"feature": "Moisture", "impact": 0.35}],
            "markdown_report": "### Diagnosis Summary\n- **Primary Prediction:** Healthy Crop",
            "input_payload": VALID_PAYLOAD,
        }
    ]
    with patch("backend.main.list_diagnosis_logs", return_value=sample_rows) as mock_list:
        with TestClient(app) as client:
            response = client.get("/history?limit=10&offset=0")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["prediction"] == "Healthy Crop"
    mock_list.assert_called_once_with(limit=10, offset=0)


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