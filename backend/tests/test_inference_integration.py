import json
import math
from pathlib import Path
from unittest.mock import patch

import pytest

from backend.ml_engine.ensemble.predict import (
    get_loaded_ensemble_artifacts,
    predict_sensor_diagnosis,
)
from backend.ml_engine.predict import predict_leaf_disease
from backend.xai_rules.ensemble_shap import FEATURES as SHAP_FEATURES

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_LEAF = REPO_ROOT / "frontend" / "public" / "images" / "corn_common_rust.JPG"

INTEGRATION_SENSOR_INPUT = {
    "N": 12,
    "P": 42,
    "K": 43,
    "pH": 5.1,
    "temperature": 25.5,
    "humidity": 85,
    "moisture": 60,
    "rainfall": 200,
    "N_REQUIREMENT_CONFIRMED": True,
    "ACIDITY_CONFIRMED": True,
    "DISEASE_CONFIRMED": True,
    "REGISTERED_TREATMENT_AVAILABLE": True,
}


def test_end_to_end_sensor_shap_and_rules_integration():
    artifacts = get_loaded_ensemble_artifacts("crop_recommendation")
    result = predict_sensor_diagnosis(
        INTEGRATION_SENSOR_INPUT,
        include_shap=True,
        include_rules=True,
        top_k_shap=5,
    )

    assert result["feature_order"] == SHAP_FEATURES == artifacts["feature_order"]
    assert 0.0 <= result["confidence"] <= 1.0
    assert math.isclose(sum(result["probabilities"].values()), 1.0, abs_tol=1e-3)

    shap_block = result["shap"]
    assert shap_block["available"] is True
    assert shap_block["predicted_class"] == result["predicted_label"]
    assert len(shap_block["top_features"]) == 5
    assert set(shap_block["feature_contributions"].keys()) == set(SHAP_FEATURES)
    assert shap_block["additivity_error"] < 1e-6

    rules = result["rules"]
    assert set(["R1", "R6", "R10"]).issubset(set(rules["active_rules"]))
    assert "R9" in rules["active_rules"]
    assert "R4" in rules["unknown_rules"]
    assert "R5" in rules["blocked_rules"]
    assert len(rules["rule_details"]) == 10

    serialized = json.dumps(result)
    assert isinstance(serialized, str)


def test_shap_failure_handled_transparently_without_fabrication():
    with patch(
        "backend.xai_rules.ensemble_shap.get_ensemble_shap_explainer",
        side_effect=RuntimeError("Simulated SHAP outage"),
    ):
        result = predict_sensor_diagnosis(
            INTEGRATION_SENSOR_INPUT,
            include_shap=True,
            include_rules=True,
        )

    assert result["predicted_label"]
    assert result["shap"]["available"] is False
    assert "Simulated SHAP outage" in result["shap"]["error"]
    assert result["shap"]["top_features"] == []
    assert result["shap"]["feature_contributions"] == {}
    assert len(result["rules"]["rule_details"]) == 10
    json.dumps(result)


def test_leaf_and_sensor_inference_coexist():
    if not SAMPLE_LEAF.is_file():
        pytest.skip("Sample leaf image missing")

    sensor_res = predict_sensor_diagnosis(INTEGRATION_SENSOR_INPUT)
    leaf_res = predict_leaf_disease(SAMPLE_LEAF)

    assert sensor_res["predicted_label"] in sensor_res["probabilities"]
    assert leaf_res["predicted_class"] == "Corn_(maize)___Common_rust_"
    assert len(leaf_res["probabilities"]) == 9
    json.dumps({"sensor": sensor_res, "leaf": leaf_res})
