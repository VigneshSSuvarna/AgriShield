import time
from pathlib import Path
import numpy as np

try:
    import tensorflow as tf
except ImportError:
    tf = None

from backend.xai_rules.onnx_gradcam import ONNXGradCAMService

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = REPO_ROOT / "models" / "best_agri_finetuned.keras"


class GradCAMService:
    def __init__(self):
        start = time.perf_counter()
        print("Initializing Grad-CAM service...")
        self._onnx_service = None
        self.model = None

        if tf is None:
            self._onnx_service = ONNXGradCAMService()
            return

        if MODEL_PATH.exists():
            self.model = tf.keras.models.load_model(MODEL_PATH, compile=False)
        else:
            self._onnx_service = ONNXGradCAMService()

    def generate_from_batch(self, batch):
        if self._onnx_service is not None or tf is None or self.model is None:
            svc = self._onnx_service or ONNXGradCAMService()
            self._onnx_service = svc
            return svc.generate_from_batch(batch)

        start = time.perf_counter()
        arr = np.asarray(batch, dtype=np.float32)
        if arr.ndim == 3:
            arr = np.expand_dims(arr, axis=0)

        img_tensor = tf.convert_to_tensor(arr, dtype=tf.float32)
        with tf.GradientTape() as tape:
            tape.watch(img_tensor)
            preds = self.model(img_tensor, training=False)
            top_idx = int(tf.argmax(preds[0]).numpy())
            top_score = preds[:, top_idx]

        grads = tape.gradient(top_score, img_tensor)
        if grads is None:
            heatmap = np.zeros((7, 7), dtype=np.float32)
        else:
            sal = tf.reduce_mean(tf.abs(grads), axis=-1)[0].numpy()
            resized = tf.image.resize(
                np.expand_dims(np.expand_dims(sal, axis=0), axis=-1),
                (7, 7),
                method="bilinear",
            )[0, :, :, 0].numpy()
            max_val = float(np.max(resized))
            heatmap = (resized / max_val) if max_val > 0 else np.zeros((7, 7), dtype=np.float32)

        probs_np = preds[0].numpy()
        class_names = [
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
        pred_label = class_names[top_idx] if top_idx < len(class_names) else f"class_{top_idx}"
        conf_pct = float(np.max(probs_np) * 100.0)
        return {
            "prediction": pred_label,
            "confidence": conf_pct,
            "heatmap": heatmap.tolist(),
            "heatmap_shape": list(heatmap.shape),
            "heatmap_nonzero": bool(np.any(heatmap > 0)),
            "execution_time": time.perf_counter() - start,
        }
