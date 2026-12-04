from typing import Any, Dict, List, Optional, Tuple
import numpy as np


def predict_sensor_diagnosis(
    payload: Any,
    model: Any,
    scaler: Any,
    feature_order: List[str],
    class_names: Optional[List[str]] = None,
) -> Tuple[str, Dict[str, float]]:
    """Order sensor features by feature_order, scale, and return (prediction, probabilities)."""
    row = [float(getattr(payload, feat)) for feat in feature_order]
    X = np.array([row], dtype=float)

    if scaler is not None:
        try:
            X = scaler.transform(X)
        except Exception:
            pass

    if hasattr(model, "predict_proba"):
        try:
            proba_out = model.predict_proba(X)
            raw_probs = np.asarray(proba_out[0], dtype=float).ravel()
            if raw_probs.size > 0 and np.all(np.isfinite(raw_probs)):
                if class_names and len(class_names) == len(raw_probs):
                    labels = [str(c) for c in class_names]
                elif hasattr(model, "classes_") and not isinstance(model.classes_, type(model)) and len(model.classes_) == len(raw_probs):
                    labels = [str(c) for c in model.classes_]
                else:
                    labels = [f"Class_{i}" for i in range(len(raw_probs))]

                probabilities = {
                    label: round(float(prob), 4) for label, prob in zip(labels, raw_probs)
                }
                best_idx = int(np.argmax(raw_probs))
                return labels[best_idx], probabilities
        except (TypeError, ValueError, IndexError):
            pass

    raw_pred = model.predict(X)
    pred_item = raw_pred[0] if hasattr(raw_pred, "__getitem__") and len(raw_pred) > 0 else raw_pred
    pred_label = str(pred_item)
    return pred_label, {pred_label: 1.0}