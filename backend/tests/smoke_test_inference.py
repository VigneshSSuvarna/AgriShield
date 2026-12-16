"""Standalone end-to-end smoke test using real trained AgriShield artifacts.

Run from repository root:
    python backend/tests/smoke_test_inference.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import time

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.ml_engine.ensemble.predict import (  # noqa: E402
    clear_model_cache,
    get_loaded_ensemble_artifacts,
    predict_sensor_diagnosis,
)
from backend.ml_engine.predict import (  # noqa: E402
    clear_leaf_model_cache,
    predict_leaf_disease,
)


def _find_sample_leaf() -> Path:
    images_dir = REPO_ROOT / "frontend" / "public" / "images"
    preferred = images_dir / "corn_common_rust.JPG"
    if preferred.is_file():
        return preferred
    for path in sorted(images_dir.glob("*")):
        if path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            return path
    raise FileNotFoundError(f"No sample leaf image found in {images_dir}")


def main() -> int:
    checks: list[tuple[str, bool, str]] = []

    def record(name: str, passed: bool, detail: str) -> None:
        checks.append((name, passed, detail))
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {name}: {detail}")

    try:
        clear_model_cache()
        clear_leaf_model_cache()

        # 1. Load real ensemble artifacts
        t0 = time.perf_counter()
        artifacts = get_loaded_ensemble_artifacts("crop_recommendation")
        load_ms = (time.perf_counter() - t0) * 1000.0
        record(
            "Load Ensemble Artifacts",
            len(artifacts["class_labels"]) == 22
            and set(artifacts["estimators"]) == {"random_forest", "xgboost", "lightgbm"},
            f"22 classes, 3 base estimators + VotingClassifier loaded in {load_ms:.2f} ms",
        )

        # 2. Valid sensor prediction + SHAP + truth-table rules
        valid_input = {
            "N": 90,
            "P": 42,
            "K": 43,
            "pH": 6.5,
            "temperature": 25.5,
            "humidity": 80,
            "moisture": 60,
            "rainfall": 200,
        }
        t1 = time.perf_counter()
        valid_res = predict_sensor_diagnosis(
            valid_input, include_shap=True, include_rules=True
        )
        valid_ms = (time.perf_counter() - t1) * 1000.0

        t2 = time.perf_counter()
        warm_res = predict_sensor_diagnosis(valid_input)
        warm_ms = (time.perf_counter() - t2) * 1000.0

        prob_sum = sum(valid_res["probabilities"].values())
        record(
            "Valid Sensor Prediction",
            0.0 <= valid_res["confidence"] <= 1.0
            and math.isclose(prob_sum, 1.0, abs_tol=1e-3)
            and warm_ms < 1000.0,
            f"pred={valid_res['predicted_label']} conf={valid_res['confidence']:.4f} "
            f"sum={prob_sum:.4f} warm={warm_ms:.2f} ms (full XAI={valid_ms:.2f} ms)",
        )

        # 3. Out-of-range sensor prediction
        extreme_input = {
            "N": -15,
            "P": 42,
            "K": 43,
            "pH": 18.0,
            "temperature": 85.0,
            "humidity": 80,
            "moisture": 60,
            "rainfall": 200,
        }
        extreme_res = predict_sensor_diagnosis(extreme_input)
        record(
            "Out-of-Range Validation & Clamping",
            extreme_res["validation"]["is_valid"] is False
            and len(extreme_res["validation"]["clamped_features"]) >= 3
            and len(extreme_res["validation"]["anomalies"]) > 0,
            f"clamped={extreme_res['validation']['clamped_features']} "
            f"warnings={len(extreme_res['validation']['warnings'])}",
        )

        # 4. SHAP explanation verification
        shap_info = valid_res.get("shap", {})
        record(
            "SHAP Explanations",
            shap_info.get("available") is True
            and shap_info.get("predicted_class") == valid_res["predicted_label"]
            and len(shap_info.get("top_features", [])) > 0
            and shap_info.get("additivity_error", 1.0) < 1e-6,
            f"top={shap_info.get('top_features', [{}])[0].get('feature')} "
            f"additivity_err={shap_info.get('additivity_error')}",
        )

        # 5. Symbolic truth-table rules verification
        rules_info = valid_res.get("rules", {})
        record(
            "Truth-Table Rules (R1-R10)",
            len(rules_info.get("rule_details", {})) == 10
            and (
                len(rules_info.get("active_rules", []))
                + len(rules_info.get("blocked_rules", []))
                + len(rules_info.get("unknown_rules", []))
                == 10
            ),
            f"active={rules_info.get('active_rules')} "
            f"blocked={rules_info.get('blocked_rules')} "
            f"unknown={rules_info.get('unknown_rules')}",
        )

        # 6. Leaf image inference on real sample
        sample_leaf = _find_sample_leaf()
        t3 = time.perf_counter()
        leaf_cold = predict_leaf_disease(sample_leaf)
        leaf_cold_ms = (time.perf_counter() - t3) * 1000.0

        t4 = time.perf_counter()
        leaf_warm = predict_leaf_disease(sample_leaf)
        leaf_warm_ms = (time.perf_counter() - t4) * 1000.0

        leaf_prob_sum = sum(leaf_cold["probabilities"].values())
        record(
            "Leaf Disease Prediction",
            len(leaf_cold["probabilities"]) == 9
            and 0.0 <= leaf_cold["confidence"] <= 1.0
            and math.isclose(leaf_prob_sum, 1.0, abs_tol=1e-3),
            f"class={leaf_cold['predicted_class']} conf={leaf_cold['confidence']:.4f} "
            f"engine={leaf_cold['engine']} cold={leaf_cold_ms:.2f} ms warm={leaf_warm_ms:.2f} ms",
        )

        # 7. JSON serialization check
        payload = json.dumps(
            {
                "sensor_valid": valid_res,
                "sensor_extreme": extreme_res,
                "leaf": leaf_warm,
            }
        )
        record("JSON Serialization", len(payload) > 0, f"serialized {len(payload)} bytes")

    except Exception as exc:
        record("Unexpected Exception", False, f"{type(exc).__name__}: {exc}")

    passed_count = sum(1 for _, ok, _ in checks if ok)
    total_count = len(checks)
    print(f"\nSmoke Test Summary: {passed_count}/{total_count} checks passed.")
    return 0 if passed_count == total_count else 1


if __name__ == "__main__":
    raise SystemExit(main())
