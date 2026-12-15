from __future__ import annotations

import json
from pathlib import Path
import sys
from threading import Lock
import time
from typing import Any, Dict, List, Optional, Tuple

if __package__ in (None, ""):
    _PROJECT_ROOT = Path(__file__).resolve().parents[2]
    if str(_PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(_PROJECT_ROOT))
    __package__ = "backend.ml_engine"

import numpy as np
import pandas as pd
from PIL import Image, UnidentifiedImageError

ALLOWED_THREE_CROP_TOKENS = ("tomato", "potato", "corn", "maize")

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ONNX_MODEL_PATH = REPO_ROOT / "models" / "best_agri_finetuned.onnx"
DEFAULT_KERAS_MODEL_PATH = REPO_ROOT / "models" / "best_agri_finetuned.keras"
DEFAULT_CLASS_NAMES_PATH = REPO_ROOT / "models" / "class_names.json"

IMAGE_SIZE = (224, 224)
EXPECTED_NUM_CLASSES = 9
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}

_LEAF_CACHE_LOCK = Lock()
_ONNX_SESSION_CACHE: Dict[Path, Any] = {}
_KERAS_MODEL_CACHE: Dict[Path, Any] = {}
_CLASS_NAMES_CACHE: Dict[Path, List[str]] = {}


def _filter_three_crop_probabilities(
    probabilities: Dict[str, float],
) -> Dict[str, float]:
    filtered = {
        label: prob
        for label, prob in probabilities.items()
        if any(token in label.lower() for token in ALLOWED_THREE_CROP_TOKENS)
    }
    if not filtered:
        return probabilities

    total = sum(filtered.values())
    if total > 0:
        return {
            label: round(prob / total, 4)
            for label, prob in filtered.items()
        }
    return filtered


def predict_sensor_diagnosis(
    payload: Any,
    model: Any,
    scaler: Any,
    feature_order: List[str],
    class_names: Optional[List[str]] = None,
) -> Tuple[str, Dict[str, float]]:
    row = [float(getattr(payload, feat)) for feat in feature_order]
    X = np.array([row], dtype=float)

    model_features = getattr(model, "feature_names_in_", None)
    if isinstance(model_features, (list, tuple, np.ndarray, pd.Index)):
        if len(model_features) != len(feature_order):
            raise ValueError("Model feature count mismatch")
        X = pd.DataFrame(X, columns=list(model_features))

    has_preprocessor = (
        isinstance(getattr(model, "named_steps", None), dict)
        and "preprocessor" in model.named_steps
    )
    if scaler is not None and not has_preprocessor:
        X = scaler.transform(X)

    if hasattr(model, "predict_proba"):
        raw_probs = np.asarray(model.predict_proba(X)[0], dtype=float).ravel()
        if raw_probs.size == 0 or not np.all(np.isfinite(raw_probs)):
            raise ValueError("Invalid model probabilities")

        if class_names and len(class_names) == len(raw_probs):
            labels = [str(c) for c in class_names]
        elif hasattr(model, "classes_") and len(model.classes_) == len(raw_probs):
            labels = [str(c) for c in model.classes_]
        else:
            labels = [f"Class_{i}" for i in range(len(raw_probs))]

        probabilities = {
            label: round(float(prob), 4)
            for label, prob in zip(labels, raw_probs)
        }
        scoped_probs = _filter_three_crop_probabilities(probabilities)
        best_label = max(scoped_probs, key=lambda k: scoped_probs[k])
        return best_label, scoped_probs

    raw_pred = model.predict(X)
    pred_label = str(raw_pred[0])
    return pred_label, {pred_label: 1.0}


def clear_leaf_model_cache() -> None:
    """Clear cached leaf inference sessions, Keras models, and class lists."""
    with _LEAF_CACHE_LOCK:
        _ONNX_SESSION_CACHE.clear()
        _KERAS_MODEL_CACHE.clear()
        _CLASS_NAMES_CACHE.clear()


def _load_leaf_class_names(class_names_path: Path = DEFAULT_CLASS_NAMES_PATH) -> List[str]:
    resolved = Path(class_names_path).resolve()
    with _LEAF_CACHE_LOCK:
        cached = _CLASS_NAMES_CACHE.get(resolved)
        if cached is not None:
            return list(cached)

        if not resolved.is_file():
            raise FileNotFoundError(f"Class names file not found: {resolved}")
        with resolved.open("r", encoding="utf-8") as file:
            data = json.load(file)
        if not isinstance(data, list) or not all(isinstance(x, str) and x.strip() for x in data):
            raise ValueError(f"Invalid class names format in {resolved}")
        if len(data) != EXPECTED_NUM_CLASSES:
            raise ValueError(
                f"Expected {EXPECTED_NUM_CLASSES} leaf classes in {resolved}, found {len(data)}."
            )
        _CLASS_NAMES_CACHE[resolved] = list(data)
        return list(data)


def _load_onnx_leaf_session(model_path: Path = DEFAULT_ONNX_MODEL_PATH) -> Any:
    resolved = Path(model_path).resolve()
    with _LEAF_CACHE_LOCK:
        cached = _ONNX_SESSION_CACHE.get(resolved)
        if cached is not None:
            return cached

        if not resolved.is_file():
            raise FileNotFoundError(f"ONNX leaf model not found: {resolved}")

        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        session = ort.InferenceSession(
            str(resolved),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        _ONNX_SESSION_CACHE[resolved] = session
        return session


def _load_keras_leaf_model(model_path: Path = DEFAULT_KERAS_MODEL_PATH) -> Any:
    resolved = Path(model_path).resolve()
    with _LEAF_CACHE_LOCK:
        cached = _KERAS_MODEL_CACHE.get(resolved)
        if cached is not None:
            return cached

        if not resolved.is_file():
            raise FileNotFoundError(f"Keras leaf model not found: {resolved}")

        import tensorflow as tf

        model = tf.keras.models.load_model(resolved, compile=False)
        _KERAS_MODEL_CACHE[resolved] = model
        return model


def preprocess_leaf_image(image_path: str | Path) -> np.ndarray:
    """Validate, decode as RGB, resize to 224x224, and normalize to [-1, 1] NHWC."""
    if image_path is None or (isinstance(image_path, str) and not image_path.strip()):
        raise ValueError("image_path must be a non-empty file path.")

    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Leaf image file not found: {path}")

    raw_bytes = path.read_bytes()
    if len(raw_bytes) == 0:
        raise ValueError(f"Leaf image file is empty: {path}")

    try:
        with Image.open(path) as probe:
            img_format = (probe.format or "").upper()
            probe.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValueError(f"Invalid or corrupted leaf image ({path}): {exc}") from exc

    if img_format not in ALLOWED_IMAGE_FORMATS:
        raise ValueError(
            f"Unsupported image format {img_format!r}. Supported: {sorted(ALLOWED_IMAGE_FORMATS)}."
        )

    try:
        with Image.open(path) as img:
            rgb_img = img.convert("RGB")
            resized = rgb_img.resize(IMAGE_SIZE, Image.Resampling.BILINEAR)
            arr = np.asarray(resized, dtype=np.float32)
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValueError(f"Failed to decode leaf image ({path}): {exc}") from exc

    if arr.shape != (224, 224, 3):
        raise ValueError(f"Unexpected preprocessed image shape: {arr.shape}")

    normalized = (arr / 127.5) - 1.0
    batched = np.expand_dims(normalized, axis=0).astype(np.float32)
    if not np.all(np.isfinite(batched)):
        raise ValueError("Preprocessed image tensor contains non-finite values.")
    return batched


def _to_probabilities(raw_output: np.ndarray, expected_classes: int) -> np.ndarray:
    vec = np.asarray(raw_output, dtype=np.float32).ravel()
    if vec.size != expected_classes:
        raise ValueError(
            f"Model output size ({vec.size}) does not match class count ({expected_classes})."
        )
    if not np.all(np.isfinite(vec)):
        raise ValueError("Model returned non-finite output values.")

    if np.all(vec >= 0.0) and np.isclose(np.sum(vec), 1.0, atol=1e-2):
        total = float(np.sum(vec))
        return vec / total if total > 0 else vec

    shifted = vec - np.max(vec)
    exp_vals = np.exp(shifted)
    return exp_vals / (np.sum(exp_vals) or 1.0)


def _adapt_onnx_tensor(batch_nhwc: np.ndarray, input_shape: Any) -> np.ndarray:
    if isinstance(input_shape, (list, tuple)) and len(input_shape) == 4:
        c_first = input_shape[1] == 3 and input_shape[3] != 3
        c_last = input_shape[3] == 3 and input_shape[1] != 3
        if c_first:
            return np.transpose(batch_nhwc, (0, 3, 1, 2)).astype(np.float32)
        if c_last:
            return batch_nhwc.astype(np.float32)
        if not (input_shape[1] in (None, -1, 3, 224) and input_shape[3] in (None, -1, 3, 224)):
            raise ValueError(f"Incompatible ONNX input tensor shape: {input_shape}")
    elif input_shape is not None and len(input_shape) != 4:
        raise ValueError(f"Incompatible ONNX input tensor rank: {input_shape}")
    return batch_nhwc.astype(np.float32)


def predict_leaf_disease(
    image_path: str | Path,
    *,
    onnx_model_path: Path = DEFAULT_ONNX_MODEL_PATH,
    keras_model_path: Path = DEFAULT_KERAS_MODEL_PATH,
    class_names_path: Path = DEFAULT_CLASS_NAMES_PATH,
    prefer_keras: bool = False,
) -> Dict[str, Any]:
    """Classify a crop leaf image into 9 trained disease/health classes."""
    start = time.perf_counter()

    class_names = _load_leaf_class_names(class_names_path)
    batch_nhwc = preprocess_leaf_image(image_path)

    engine_used = None
    raw_output: Optional[np.ndarray] = None
    onnx_error: Optional[Exception] = None

    if not prefer_keras:
        try:
            session = _load_onnx_leaf_session(onnx_model_path)
            input_meta = session.get_inputs()[0]
            feed = _adapt_onnx_tensor(batch_nhwc, getattr(input_meta, "shape", None))
            outputs = session.run(None, {input_meta.name: feed})
            raw_output = np.asarray(outputs[0][0], dtype=np.float32)
            engine_used = "onnxruntime"
        except FileNotFoundError as exc:
            onnx_error = exc
        except ImportError as exc:
            onnx_error = exc
        except Exception as exc:
            if isinstance(exc, ValueError) and "Incompatible ONNX" in str(exc):
                raise
            onnx_error = exc

    if raw_output is None:
        try:
            keras_model = _load_keras_leaf_model(keras_model_path)
            preds = keras_model.predict(batch_nhwc, verbose=0)
            raw_output = np.asarray(preds[0], dtype=np.float32)
            engine_used = "keras"
        except Exception as keras_exc:
            if onnx_error is not None:
                raise RuntimeError(
                    f"Both ONNX Runtime ({onnx_error}) and Keras fallback ({keras_exc}) failed."
                ) from keras_exc
            raise

    probs = _to_probabilities(raw_output, len(class_names))
    class_index = int(np.argmax(probs))
    confidence = float(probs[class_index])
    probabilities = {
        str(label): round(float(prob), 6)
        for label, prob in zip(class_names, probs)
    }

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    return {
        "predicted_class": str(class_names[class_index]),
        "class_index": class_index,
        "confidence": round(confidence, 6),
        "probabilities": probabilities,
        "engine": engine_used,
        "inference_time_ms": round(elapsed_ms, 3),
    }


def _find_default_sample_image() -> Path:
    images_dir = REPO_ROOT / "frontend" / "public" / "images"
    preferred = images_dir / "corn_common_rust.JPG"
    if preferred.is_file():
        return preferred
    for candidate in sorted(images_dir.glob("*")):
        if candidate.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            return candidate
    raise FileNotFoundError(f"No sample leaf images found in {images_dir}")


if __name__ == "__main__":
    target_path = Path(sys.argv[1]) if len(sys.argv) > 1 else _find_default_sample_image()
    result = predict_leaf_disease(target_path)
    print(f"Image: {target_path}")
    print(f"Predicted Class: {result['predicted_class']} (index {result['class_index']})")
    print(f"Confidence: {result['confidence']:.4f} ({result['confidence'] * 100:.2f}%)")
    print(f"Engine: {result['engine']} | Time: {result['inference_time_ms']} ms")
    print(json.dumps(result, indent=2))
