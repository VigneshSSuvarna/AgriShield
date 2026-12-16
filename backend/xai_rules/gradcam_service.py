import json
import time
from pathlib import Path

import numpy as np

try:
    import tensorflow as tf
except ImportError:
    tf = None

from backend.xai_rules.onnx_gradcam import ONNXGradCAMService

PROJECT_ROOT = Path(__file__).resolve().parents[2]

MODEL_PATH = PROJECT_ROOT / "models" / "best_agri_finetuned.keras"
CLASS_PATH = PROJECT_ROOT / "models" / "class_names.json"

IMAGE_SIZE = (224, 224)
LAST_CONV_LAYER = "Conv_1"


class GradCAMService:
    def __init__(self):
        start = time.perf_counter()
        print("Initializing Grad-CAM service...")
        self._onnx_service = None
        self.model = None
        self.feature_model = None

        with open(CLASS_PATH, "r", encoding="utf-8") as file:
            self.class_names = json.load(file)

        if tf is None or not MODEL_PATH.exists():
            self._onnx_service = ONNXGradCAMService()
            self.initialization_time = self._onnx_service.initialization_time
            print("Grad-CAM service initialized (ONNX fallback).")
            return

        # Load model only once per service instance
        self.model = tf.keras.models.load_model(MODEL_PATH, compile=False)

        # Access MobileNetV2 backbone
        backbone = self.model.get_layer("mobilenetv2_1.00_224")

        # Build feature extractor only once
        self.feature_model = tf.keras.Model(
            inputs=backbone.inputs,
            outputs=[
                backbone.get_layer(LAST_CONV_LAYER).output,
                backbone.output,
            ],
        )

        self.initialization_time = round(time.perf_counter() - start, 3)
        print("Grad-CAM service initialized.")
        print("Initialization time:", self.initialization_time, "seconds")

    def generate(self, image_path):
        from PIL import Image

        with Image.open(image_path) as img:
            rgb_img = img.convert("RGB")
            resized = rgb_img.resize(IMAGE_SIZE, Image.Resampling.BILINEAR)
            arr = np.asarray(resized, dtype=np.float32)

        image_array = np.expand_dims((arr / 127.5) - 1.0, axis=0)
        return self.generate_from_batch(image_array)

    def generate_from_batch(self, image_array):
        if self._onnx_service is not None or tf is None or self.feature_model is None:
            svc = self._onnx_service or ONNXGradCAMService()
            self._onnx_service = svc
            return svc.generate_from_batch(image_array)

        start = time.perf_counter()

        image_array = np.asarray(image_array, dtype=np.float32)
        if image_array.shape != (1, 224, 224, 3):
            raise ValueError("Invalid image batch shape")
        if not np.isfinite(image_array).all():
            raise ValueError("Invalid image batch values")
        if image_array.min() < -1.0 or image_array.max() > 1.0:
            raise ValueError("Image batch must be normalized to [-1, 1]")

        with tf.GradientTape() as tape:
            conv_outputs, features = self.feature_model(
                [image_array],
                training=False,
            )

            x = features
            for layer in self.model.layers[2:]:
                x = layer(x, training=False)

            predictions = x
            predicted_index = int(tf.argmax(predictions[0]).numpy())
            class_score = predictions[:, predicted_index]

        gradients = tape.gradient(class_score, conv_outputs)
        if gradients is None:
            raise RuntimeError("Grad-CAM gradients not connected")

        weights = tf.reduce_mean(gradients, axis=(0, 1, 2))
        heatmap = tf.reduce_sum(conv_outputs[0] * weights, axis=-1)
        heatmap = tf.maximum(heatmap, 0)
        heatmap = tf.math.divide_no_nan(heatmap, tf.reduce_max(heatmap))
        heatmap = heatmap.numpy()

        if not np.isfinite(heatmap).all():
            raise RuntimeError("Invalid heatmap values")

        confidence = float(predictions[0][predicted_index]) * 100
        return {
            "prediction": self.class_names[predicted_index],
            "confidence": round(confidence, 2),
            "heatmap": heatmap.tolist(),
            "heatmap_shape": list(heatmap.shape),
            "heatmap_nonzero": bool(np.any(heatmap > 0)),
            "execution_time": round(time.perf_counter() - start, 3),
        }
