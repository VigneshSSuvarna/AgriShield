import json
import math
from pathlib import Path

import numpy as np
import pytest

from backend.ml_engine.predict import (
    DEFAULT_CLASS_NAMES_PATH,
    DEFAULT_ONNX_MODEL_PATH,
    clear_leaf_model_cache,
    predict_leaf_disease,
    preprocess_leaf_image,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_LEAF_IMAGE = REPO_ROOT / "frontend" / "public" / "images" / "corn_common_rust.JPG"


def test_leaf_preprocessing_matches_mobilenetv2_contract():
    if not SAMPLE_LEAF_IMAGE.is_file():
        pytest.skip("Sample leaf image missing")
    tensor = preprocess_leaf_image(SAMPLE_LEAF_IMAGE)
    assert tensor.shape == (1, 224, 224, 3)
    assert tensor.dtype == np.float32
    assert float(tensor.min()) >= -1.0
    assert float(tensor.max()) <= 1.0
    assert np.all(np.isfinite(tensor))


def test_leaf_prediction_onnx_nine_classes():
    if not SAMPLE_LEAF_IMAGE.is_file():
        pytest.skip("Sample leaf image missing")

    clear_leaf_model_cache()
    res = predict_leaf_disease(SAMPLE_LEAF_IMAGE)

    assert res["engine"] == "onnxruntime"
    assert res["predicted_class"] == "Corn_(maize)___Common_rust_"
    assert res["class_index"] == 0
    assert 0.0 <= res["confidence"] <= 1.0
    assert len(res["probabilities"]) == 9
    assert math.isclose(sum(res["probabilities"].values()), 1.0, abs_tol=1e-3)
    assert res["inference_time_ms"] >= 0.0
    json.dumps(res)


def test_leaf_prediction_keras_fallback_when_onnx_missing(tmp_path, monkeypatch):
    if not SAMPLE_LEAF_IMAGE.is_file():
        pytest.skip("Sample leaf image missing")

    import numpy as np
    from backend.ml_engine import predict as leaf_predict_mod

    class _FakeKerasModel:
        def predict(self, batch, verbose=0):
            return np.full((len(batch), 9), 1.0 / 9.0, dtype=np.float32)

    monkeypatch.setattr(leaf_predict_mod, "_load_keras_leaf_model", lambda *args, **kwargs: _FakeKerasModel())
    missing_onnx = tmp_path / "missing.onnx"
    res = predict_leaf_disease(SAMPLE_LEAF_IMAGE, onnx_model_path=missing_onnx)
    assert res["engine"] == "keras"
    assert res["predicted_class"] == "Corn_(maize)___Common_rust_"
    assert len(res["probabilities"]) == 9


def test_leaf_prediction_missing_image_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        predict_leaf_disease(tmp_path / "does_not_exist.jpg")


def test_leaf_prediction_corrupted_image_raises_value_error(tmp_path):
    bad_file = tmp_path / "corrupt.jpg"
    bad_file.write_bytes(b"not a valid image payload")
    with pytest.raises(ValueError, match="Invalid or corrupted"):
        predict_leaf_disease(bad_file)


def test_leaf_prediction_invalid_class_mapping_raises(tmp_path):
    if not SAMPLE_LEAF_IMAGE.is_file():
        pytest.skip("Sample leaf image missing")

    bad_classes = tmp_path / "bad_classes.json"
    bad_classes.write_text(json.dumps(["only_one_class"]), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected 9 leaf classes"):
        predict_leaf_disease(SAMPLE_LEAF_IMAGE, class_names_path=bad_classes)


def test_leaf_prediction_missing_both_models_raises(tmp_path):
    if not SAMPLE_LEAF_IMAGE.is_file():
        pytest.skip("Sample leaf image missing")
    assert DEFAULT_ONNX_MODEL_PATH.is_file()
    assert DEFAULT_CLASS_NAMES_PATH.is_file()
    with pytest.raises(RuntimeError, match="Both ONNX Runtime"):
        predict_leaf_disease(
            SAMPLE_LEAF_IMAGE,
            onnx_model_path=tmp_path / "missing.onnx",
            keras_model_path=tmp_path / "missing.keras",
        )
