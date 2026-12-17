import io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import numpy as np
from PIL import Image, ImageDraw
import pytest

import backend.main as backend_main
from backend.main import app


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

SAMPLE_HEATMAP = [
    [round(((r + c) / 12.0), 3) for c in range(7)]
    for r in range(7)
]


@pytest.fixture(autouse=True)
def _mock_db_and_reset_gradcam():
    with (
        patch("backend.main.init_db"),
        patch("backend.main.save_diagnosis_log"),
        patch("backend.main._has_natural_leaf_texture", return_value=True),
        patch("backend.main._is_supported_crop_domain", return_value=True),
    ):
        backend_main._gradcam_service = None
        yield
        backend_main._gradcam_service = None


def _make_leaf_png_bytes(size=(64, 64), color=(40, 120, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _make_monochrome_png_bytes() -> bytes:
    image = Image.new("RGB", (96, 96), "white")
    draw = ImageDraw.Draw(image)
    for position in range(0, 96, 12):
        draw.rectangle((position, 0, position + 5, 95), fill="black")
        draw.rectangle((0, position, 95, position + 5), fill="black")
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _mock_image_model(probabilities, captured_batches=None):
    model = MagicMock()
    model.get_inputs.return_value = [SimpleNamespace(name="input")]

    def _run(_output_names, inputs):
        if captured_batches is not None:
            captured_batches.append(next(iter(inputs.values())).copy())
        return [np.asarray([probabilities], dtype=float)]

    model.run.side_effect = _run
    return model


def test_diagnose_image_gradcam_disabled_still_predicts(monkeypatch):
    monkeypatch.setenv("ENABLE_GRADCAM", "false")
    probs = [0.01] * len(IMAGE_CLASS_NAMES)
    probs[7] = 0.92
    model = _mock_image_model(probs)

    with patch("backend.main._generate_image_gradcam") as mock_gcam:
        with TestClient(app) as client:
            client.app.state.image_model = model
            client.app.state.image_class_names = IMAGE_CLASS_NAMES
            client.app.state.confidence_threshold = 0.75
            res = client.post(
                "/diagnose-image",
                files={"file": ("leaf.png", _make_leaf_png_bytes(), "image/png")},
            )

    assert res.status_code == 200
    body = res.json()
    assert body["prediction"] == "Tomato___Late_blight"
    assert body["classification_status"] == "diseased"
    assert body["gradcam_available"] is False
    assert body["gradcam"] is None
    assert body["gradcam_message"] == "Grad-CAM is currently disabled."
    mock_gcam.assert_not_called()


def test_diagnose_image_unsupported_skips_gradcam(monkeypatch):
    monkeypatch.setenv("ENABLE_GRADCAM", "true")
    model = _mock_image_model([1 / len(IMAGE_CLASS_NAMES)] * len(IMAGE_CLASS_NAMES))

    with patch("backend.main._generate_image_gradcam") as mock_gcam:
        with TestClient(app) as client:
            client.app.state.image_model = model
            client.app.state.image_class_names = IMAGE_CLASS_NAMES
            res = client.post(
                "/diagnose-image",
                files={"file": ("mono.png", _make_monochrome_png_bytes(), "image/png")},
            )

    assert res.status_code == 200
    body = res.json()
    assert body["classification_status"] == "unsupported"
    assert body["gradcam_available"] is False
    assert body["gradcam"] is None
    assert "unsupported" in body["gradcam_message"].lower()
    mock_gcam.assert_not_called()


def test_diagnose_image_uncertain_skips_gradcam(monkeypatch):
    monkeypatch.setenv("ENABLE_GRADCAM", "true")
    probs = [0.05] * len(IMAGE_CLASS_NAMES)
    probs[2] = 0.60
    model = _mock_image_model(probs)

    with patch("backend.main._generate_image_gradcam") as mock_gcam:
        with TestClient(app) as client:
            client.app.state.image_model = model
            client.app.state.image_class_names = IMAGE_CLASS_NAMES
            client.app.state.confidence_threshold = 0.75
            res = client.post(
                "/diagnose-image",
                files={"file": ("leaf.png", _make_leaf_png_bytes(), "image/png")},
            )

    assert res.status_code == 200
    body = res.json()
    assert body["classification_status"] == "uncertain"
    assert body["gradcam_available"] is False
    assert body["gradcam"] is None
    assert body["gradcam_message"] == "Heatmap unavailable for uncertain predictions."
    mock_gcam.assert_not_called()


def test_diagnose_image_reuses_same_tensor_for_onnx_and_gradcam(monkeypatch):
    monkeypatch.setenv("ENABLE_GRADCAM", "true")
    probs = [0.01] * len(IMAGE_CLASS_NAMES)
    probs[7] = 0.92
    onnx_batches = []
    model = _mock_image_model(probs, captured_batches=onnx_batches)

    gcam_batches = []
    fake_service = MagicMock()

    def _fake_generate(batch):
        gcam_batches.append(batch.copy())
        return {
            "prediction": "Tomato___Late_blight",
            "confidence": 92.0,
            "heatmap": SAMPLE_HEATMAP,
            "heatmap_shape": [7, 7],
            "heatmap_nonzero": True,
            "execution_time": 0.12,
        }

    fake_service.generate_from_batch.side_effect = _fake_generate
    backend_main._gradcam_service = fake_service

    with TestClient(app) as client:
        client.app.state.image_model = model
        client.app.state.image_class_names = IMAGE_CLASS_NAMES
        client.app.state.confidence_threshold = 0.75
        res = client.post(
            "/diagnose-image",
            files={"file": ("leaf.png", _make_leaf_png_bytes(), "image/png")},
        )

    assert res.status_code == 200
    body = res.json()
    assert body["gradcam_available"] is True
    assert body["gradcam"]["prediction"] == "Tomato___Late_blight"
    assert body["gradcam"]["heatmap_shape"] == [7, 7]
    assert body["gradcam"]["heatmap_nonzero"] is True
    assert body["gradcam_message"] is None
    assert len(onnx_batches) == 1
    assert len(gcam_batches) == 1
    assert np.array_equal(onnx_batches[0], gcam_batches[0])


@pytest.mark.parametrize(
    "bad_result",
    [
        {
            "prediction": "Tomato___healthy",
            "confidence": 92.0,
            "heatmap": SAMPLE_HEATMAP,
            "heatmap_shape": [7, 7],
            "heatmap_nonzero": True,
            "execution_time": 0.1,
        },
        {
            "prediction": "Tomato___Late_blight",
            "confidence": 55.0,
            "heatmap": SAMPLE_HEATMAP,
            "heatmap_shape": [7, 7],
            "heatmap_nonzero": True,
            "execution_time": 0.1,
        },
        {
            "prediction": "Tomato___Late_blight",
            "confidence": 92.0,
            "heatmap": [[0.0] * 7 for _ in range(7)],
            "heatmap_shape": [7, 7],
            "heatmap_nonzero": False,
            "execution_time": 0.1,
        },
    ],
)
def test_diagnose_image_gradcam_mismatch_or_empty_falls_back_gracefully(
    monkeypatch, bad_result
):
    monkeypatch.setenv("ENABLE_GRADCAM", "true")
    probs = [0.01] * len(IMAGE_CLASS_NAMES)
    probs[7] = 0.92
    model = _mock_image_model(probs)

    fake_service = MagicMock()
    fake_service.generate_from_batch.return_value = bad_result
    backend_main._gradcam_service = fake_service

    with TestClient(app) as client:
        client.app.state.image_model = model
        client.app.state.image_class_names = IMAGE_CLASS_NAMES
        client.app.state.confidence_threshold = 0.75
        res = client.post(
            "/diagnose-image",
            files={"file": ("leaf.png", _make_leaf_png_bytes(), "image/png")},
        )

    assert res.status_code == 200
    body = res.json()
    assert body["prediction"] == "Tomato___Late_blight"
    assert body["classification_status"] == "diseased"
    assert body["gradcam_available"] is False
    assert body["gradcam"] is None
    assert (
        body["gradcam_message"]
        == "Heatmap unavailable. Disease prediction is still available."
    )


def test_diagnose_image_real_onnx_and_gradcam_end_to_end(monkeypatch):
    sample_image = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "public"
        / "images"
        / "corn_common_rust.JPG"
    )
    if not sample_image.exists():
        pytest.skip("Sample leaf image not found")

    monkeypatch.setenv("ENABLE_GRADCAM", "true")
    with TestClient(app) as client:
        res = client.post(
            "/diagnose-image",
            files={
                "file": (
                    "corn_common_rust.JPG",
                    sample_image.read_bytes(),
                    "image/jpeg",
                )
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["classification_status"] == "diseased"
    assert body["prediction"] == "Corn_(maize)___Common_rust_"
    assert body["gradcam_available"] is True
    assert body["gradcam"] is not None
    assert body["gradcam"]["prediction"] == body["prediction"]
    assert abs(body["gradcam"]["confidence"] / 100.0 - body["confidence"]) <= 0.01
    assert body["gradcam"]["heatmap_shape"] == [7, 7]
    assert body["gradcam"]["heatmap_nonzero"] is True
    assert body["gradcam_message"] is None


def test_diagnose_image_falls_back_to_onnx_gradcam_without_tensorflow(monkeypatch):
    sample_image = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "public"
        / "images"
        / "corn_common_rust.JPG"
    )
    if not sample_image.exists():
        pytest.skip("Sample leaf image not found")

    monkeypatch.delenv("ENABLE_GRADCAM", raising=False)
    monkeypatch.setenv("GRADCAM_BACKEND", "auto")

    orig_find_spec = backend_main.importlib.util.find_spec

    def _no_tf_find_spec(name, *args, **kwargs):
        if name == "tensorflow":
            return None
        return orig_find_spec(name, *args, **kwargs)

    monkeypatch.setattr(backend_main.importlib.util, "find_spec", _no_tf_find_spec)

    with TestClient(app) as client:
        res = client.post(
            "/diagnose-image",
            files={
                "file": (
                    "corn_common_rust.JPG",
                    sample_image.read_bytes(),
                    "image/jpeg",
                )
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["classification_status"] == "diseased"
    assert body["prediction"] == "Corn_(maize)___Common_rust_"
    assert body["gradcam_available"] is True
    assert body["gradcam"] is not None
    assert body["gradcam"]["prediction"] == body["prediction"]
    assert abs(body["gradcam"]["confidence"] / 100.0 - body["confidence"]) <= 0.01
    assert body["gradcam"]["heatmap_shape"] == [7, 7]
    assert body["gradcam"]["heatmap_nonzero"] is True
    assert body["gradcam_message"] is None


def test_onnx_gradcam_matches_tensorflow_gradcam():
    if backend_main.importlib.util.find_spec("tensorflow") is None:
        pytest.skip("TensorFlow not installed in local test environment")
    sample_image = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "public"
        / "images"
        / "corn_common_rust.JPG"
    )
    if not sample_image.exists():
        pytest.skip("Sample leaf image not found")

    from backend.xai_rules.gradcam_service import GradCAMService
    from backend.xai_rules.onnx_gradcam import ONNXGradCAMService

    batch = backend_main._preprocess_leaf_image(sample_image.read_bytes())
    tf_res = GradCAMService().generate_from_batch(batch)
    onnx_res = ONNXGradCAMService().generate_from_batch(batch)

    assert onnx_res["prediction"] == tf_res["prediction"]
    assert abs(onnx_res["confidence"] - tf_res["confidence"]) <= 0.05
    diff = np.max(
        np.abs(
            np.asarray(onnx_res["heatmap"], dtype=np.float32)
            - np.asarray(tf_res["heatmap"], dtype=np.float32)
        )
    )
    assert float(diff) < 1e-3
