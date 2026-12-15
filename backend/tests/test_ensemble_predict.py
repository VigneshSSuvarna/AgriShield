import json
import math

import pytest

from backend.ml_engine.ensemble.predict import (
    clear_model_cache,
    get_loaded_ensemble_artifacts,
    predict_sensor_diagnosis,
)

SAMPLE_INPUT = {
    "N": 90,
    "P": 42,
    "K": 43,
    "pH": 6.5,
    "temperature": 25.5,
    "humidity": 80,
    "moisture": 60,
    "rainfall": 200,
}


def test_ensemble_artifacts_load_and_cache():
    clear_model_cache()
    first = get_loaded_ensemble_artifacts("crop_recommendation")
    second = get_loaded_ensemble_artifacts("crop_recommendation")

    assert first is second
    assert first["model"] is second["model"]
    assert first["scaler"] is second["scaler"]
    assert set(first["estimators"].keys()) == {"random_forest", "xgboost", "lightgbm"}
    assert len(first["class_labels"]) == 22
    assert first["feature_order"] == [
        "nitrogen_mgkg",
        "phosphorus_mgkg",
        "potassium_mgkg",
        "temperature_c",
        "humidity_pct",
        "ph",
        "rainfall_mm",
    ]


def test_valid_sensor_prediction_structure_and_probabilities():
    res = predict_sensor_diagnosis(SAMPLE_INPUT)

    assert isinstance(res["predicted_label"], str)
    assert res["predicted_label"] in res["probabilities"]
    assert 0.0 <= res["confidence"] <= 1.0
    assert len(res["probabilities"]) == 22
    assert math.isclose(sum(res["probabilities"].values()), 1.0, abs_tol=1e-3)
    assert res["validation"]["is_valid"] is True
    assert res["validation"]["clamped_features"] == []
    assert res["inference_time_ms"] >= 0.0
    json.dumps(res)


def test_warm_inference_is_fast():
    _ = predict_sensor_diagnosis(SAMPLE_INPUT)
    warm = predict_sensor_diagnosis(SAMPLE_INPUT)
    assert warm["inference_time_ms"] < 1000.0


def test_missing_sensor_features_raise_value_error():
    incomplete = dict(SAMPLE_INPUT)
    del incomplete["N"]
    with pytest.raises(ValueError, match="Missing required sensor feature"):
        predict_sensor_diagnosis(incomplete)


@pytest.mark.parametrize("bad_value", [None, "abc", True, float("nan"), float("inf"), float("-inf")])
def test_invalid_numeric_values_rejected(bad_value):
    bad_input = dict(SAMPLE_INPUT)
    bad_input["N"] = bad_value
    with pytest.raises(ValueError):
        predict_sensor_diagnosis(bad_input)


def test_out_of_range_values_clamped_and_anomalies_flagged():
    extreme = dict(SAMPLE_INPUT)
    extreme.update({"N": -25, "pH": 19.0, "temperature": 85.0})

    res = predict_sensor_diagnosis(extreme)

    assert res["original_inputs"]["nitrogen_mgkg"] == -25.0
    assert res["original_inputs"]["ph"] == 19.0
    assert res["original_inputs"]["temperature_c"] == 85.0

    assert res["validated_inputs"]["nitrogen_mgkg"] == 0.0
    assert res["validated_inputs"]["ph"] == 14.0
    assert res["validated_inputs"]["temperature_c"] == 70.0

    assert res["validation"]["is_valid"] is False
    assert set(res["validation"]["clamped_features"]) >= {
        "nitrogen_mgkg",
        "ph",
        "temperature_c",
    }
    assert len(res["validation"]["anomalies"]) > 0
    assert len(res["validation"]["warnings"]) >= 3
