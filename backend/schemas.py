import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app


class _DummyModel:
    classes_ = ["Healthy Crop", "Fungal Blight Surge"]

    def predict_proba(self, X):
        return [[0.88, 0.12]]


class TestHistoryAPI(unittest.TestCase):
    def setUp(self):
        self.sample_payload = {
            "N": 45.0,
            "P": 30.0,
            "K": 35.0,
            "Soil_pH": 6.4,
            "Temp": 27.0,
            "Humidity": 72.0,
            "Moisture": 42.0,
            "Rainfall": 110.0,
        }
        self.sample_row = {
            "id": 1,
            "created_at": datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc),
            "prediction": "Healthy Crop",
            "probabilities": {"Healthy Crop": 0.88, "Fungal Blight Surge": 0.12},
            "truth_table_flags": [{"rule": "R1", "status": "FALSE"}],
            "shap_drivers": [{"feature": "Moisture", "impact": 0.31}],
            "markdown_report": "### Diagnosis Summary\n- **Primary Prediction:** Healthy Crop (88% confidence)",
            "input_payload": self.sample_payload,
        }

    @patch("backend.main.init_db")
    @patch("backend.main.save_diagnosis_log")
    @patch("backend.main.format_diagnosis_markdown", return_value=("### Diagnosis Summary\n- **Primary Prediction:** Healthy Crop (88% confidence)", 0.12))
    def test_diagnose_persists_log(self, _mock_fmt, mock_save, _mock_init):
        with TestClient(app) as client:
            app.state.model = _DummyModel()
            app.state.scaler = None
            app.state.shap_explainer = None
            app.state.class_names = ["Healthy Crop", "Fungal Blight Surge"]

            res = client.post("/diagnose", json=self.sample_payload)
            self.assertEqual(res.status_code, 200)
            mock_save.assert_called_once()

    @patch("backend.main.init_db")
    @patch("backend.main.list_diagnosis_logs")
    def test_get_history_returns_items(self, mock_list, _mock_init):
        mock_list.return_value = [self.sample_row]
        with TestClient(app) as client:
            res = client.get("/history?limit=10&offset=0")
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual(body["total"], 1)
            self.assertEqual(body["items"][0]["prediction"], "Healthy Crop")
            mock_list.assert_called_once_with(limit=10, offset=0)


if __name__ == "__main__":
    unittest.main()