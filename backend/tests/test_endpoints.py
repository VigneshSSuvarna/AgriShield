from __future__ import annotations

from datetime import datetime, timezone
import io
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from backend.main import LEAF_DISEASE_CONTEXT, REPO_ROOT, app


def _sample_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(34, 139, 34)).save(buf, format="PNG")
    return buf.getvalue()


def test_health_and_history_endpoints():
    fake_row = {
        "id": 1,
        "created_at": datetime.now(timezone.utc),
        "prediction": "tomato",
        "probabilities": {"tomato": 0.8},
        "truth_table_flags": [{"rule": "R1", "status": "FALSE"}],
        "shap_drivers": [{"feature": "Moisture", "value": 45.0, "impact": 0.2}],
        "markdown_report": "### Diagnosis Summary\nPredicted target: **tomato**.",
        "input_payload": {"N": 80},
    }

    with (
        patch("backend.db.init_db"),
        patch("backend.main.list_diagnosis_logs", return_value=[fake_row]),
        patch("backend.main.get_diagnosis_log", side_effect=lambda idx: fake_row if idx == 1 else None),
    ):
        with TestClient(app) as client:
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            hist = client.get("/history?limit=5&offset=0")
            assert hist.status_code == 200
            assert len(hist.json()["items"]) == 1

            found = client.get("/history/1")
            assert found.status_code == 200
            assert found.json()["id"] == 1

            missing = client.get("/history/999999")
            assert missing.status_code == 404
            assert missing.json()["detail"] == "Diagnosis log not found."


def test_leaf_context_covers_every_supported_classifier_label():
    required_fields = {
        "crop",
        "disease",
        "causal_agent",
        "visual_symptoms",
        "favorable_conditions",
        "immediate_actions",
        "treatment_protocol",
        "preventive_practices",
    }

    assert len(LEAF_DISEASE_CONTEXT) == 9
    for context in LEAF_DISEASE_CONTEXT.values():
        assert required_fields <= context.keys()


def test_delete_history_fails_closed_when_admin_token_is_unconfigured():
    with (
        patch.dict("os.environ", {"HISTORY_ADMIN_TOKEN": ""}),
        patch("backend.main.clear_diagnosis_logs") as clear_logs,
        TestClient(app) as client,
    ):
        client.app.state.db_ready = True
        response = client.delete("/history")

    assert response.status_code == 503
    clear_logs.assert_not_called()


def test_delete_history_requires_and_accepts_admin_token():
    with (
        patch.dict("os.environ", {"HISTORY_ADMIN_TOKEN": "test-history-token"}),
        patch("backend.main.clear_diagnosis_logs") as clear_logs,
        TestClient(app) as client,
    ):
        client.app.state.db_ready = True
        unauthorized = client.delete("/history")
        authorized = client.delete(
            "/history",
            headers={"X-Admin-Token": "test-history-token"},
        )

    assert unauthorized.status_code == 403
    assert authorized.status_code == 200
    clear_logs.assert_called_once_with()


def test_diagnose_and_diagnose_image():
    saved_row = {
        "id": 2,
        "created_at": datetime.now(timezone.utc),
        "prediction": "Tomato___Early_blight",
        "probabilities": {"Tomato___Early_blight": 0.9},
        "truth_table_flags": [],
        "shap_drivers": [],
        "markdown_report": "### Diagnosis Summary",
        "input_payload": {},
    }

    with (
        patch("backend.db.init_db"),
        patch("backend.db.save_diagnosis_log", return_value=saved_row),
        patch("backend.main.format_diagnosis_markdown", return_value=("### Diagnosis Summary", 0.01)),
        patch("backend.main._has_natural_leaf_texture", return_value=True),
        patch("backend.main._is_supported_crop_domain", return_value=True),
    ):
        with TestClient(app) as client:
            res = client.post(
                "/diagnose",
                json={
                    "N": 85,
                    "P": 40,
                    "K": 45,
                    "Soil_pH": 6.5,
                    "Temp": 25.0,
                    "Humidity": 70.0,
                    "Moisture": 45.0,
                    "Rainfall": 120.0,
                },
            )
            assert res.status_code == 200
            assert "markdown_metrics" in res.json()
            assert res.json()["markdown_report"] == res.json()["markdown_metrics"]

            sample_img = REPO_ROOT / "frontend" / "public" / "images" / "tomato_early_blight.JPG"
            img_bytes = sample_img.read_bytes() if sample_img.exists() else _sample_png_bytes()
            img_res = client.post(
                "/diagnose-image",
                files={"file": ("tomato_early_blight.jpg", img_bytes, "image/jpeg")},
            )
            assert img_res.status_code == 200
            img_body = img_res.json()
            assert "prediction" in img_body
            assert "confidence" in img_body
            assert "probabilities" in img_body
            assert "is_low_confidence" in img_body
            assert "model_version" in img_body
            assert img_body["markdown_report"] == img_body["markdown_metrics"]
            assert img_body["classification_status"] in {
                "healthy",
                "diseased",
                "unsupported",
                "uncertain",
            }
            assert isinstance(img_body["gradcam_available"], bool)

            bad_res = client.post(
                "/diagnose-image",
                files={"file": ("empty.jpg", b"", "image/jpeg")},
            )
            assert bad_res.status_code in (400, 413, 415, 422)
