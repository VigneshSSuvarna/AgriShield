import io
import statistics
import time
from fastapi.testclient import TestClient
from PIL import Image

from backend.llm_formatter.llm_client import format_diagnosis_markdown
from backend.main import app
from backend.ml_engine.predict import predict_sensor_diagnosis
from backend.schemas import DiagnoseRequest
from backend.shap_explainer import compute_shap_drivers
from backend.xai_rules.truth_table import build_truth_table_flags
from psycopg import OperationalError

def _stats(samples_ms):
    ordered = sorted(samples_ms)
    p50 = statistics.median(ordered)
    p95_idx = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
    return {
        "mean_ms": round(statistics.mean(ordered), 2),
        "p50_ms": round(p50, 2),
        "p95_ms": round(ordered[p95_idx], 2),
    }


def _make_sample_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (224, 224), (45, 130, 50)).save(buf, format="PNG")
    return buf.getvalue()


def run_benchmark(runs: int = 20):
    sample = {
        "N": 45.0,
        "P": 30.0,
        "K": 35.0,
        "Soil_pH": 6.4,
        "Temp": 27.0,
        "Humidity": 72.0,
        "Moisture": 42.0,
        "Rainfall": 110.0,
    }
    req = DiagnoseRequest(**sample)
    png_bytes = _make_sample_png()

    stage_times = {
        "ml_ensemble": [],
        "shap_attribution": [],
        "boolean_rules": [],
        "llm_formatting": [],
        "e2e_post_diagnose": [],
        "diagnose_image": [],
        "get_history": [],
    }

    with TestClient(app) as client:
        client.post("/diagnose", json=sample)
        client.post(
            "/diagnose-image",
            files={"file": ("leaf.png", png_bytes, "image/png")},
        )

        for _ in range(runs):
            t0 = time.perf_counter()
            pred, probs = predict_sensor_diagnosis(
                payload=req,
                model=app.state.model,
                scaler=app.state.scaler,
                feature_order=app.state.feature_order,
                class_names=app.state.class_names,
            )
            stage_times["ml_ensemble"].append((time.perf_counter() - t0) * 1000)

            t0 = time.perf_counter()
            drivers = (
                compute_shap_drivers(
                    payload=req,
                    model=app.state.model,
                    scaler=app.state.scaler,
                    feature_order=app.state.feature_order,
                    explainer=app.state.shap_explainer,
                    top_k=5,
                )
                if app.state.shap_explainer is not None
                else []
            )
            stage_times["shap_attribution"].append((time.perf_counter() - t0) * 1000)

            t0 = time.perf_counter()
            flags = build_truth_table_flags(payload=req, prediction=pred, thresholds=None)
            stage_times["boolean_rules"].append((time.perf_counter() - t0) * 1000)

            contract = {
                "prediction": pred,
                "probabilities": probs,
                "truth_table_flags": [{"rule": f.rule, "status": f.status} for f in flags],
                "shap_drivers": [{"feature": d.feature, "impact": d.impact} for d in drivers],
            }
            t0 = time.perf_counter()
            format_diagnosis_markdown(contract)
            stage_times["llm_formatting"].append((time.perf_counter() - t0) * 1000)

            t0 = time.perf_counter()
            client.post("/diagnose", json=sample)
            stage_times["e2e_post_diagnose"].append((time.perf_counter() - t0) * 1000)

            t0 = time.perf_counter()
            client.post(
                "/diagnose-image",
                files={"file": ("leaf.png", png_bytes, "image/png")},
            )
            stage_times["diagnose_image"].append((time.perf_counter() - t0) * 1000)

            t0 = time.perf_counter()
            client.get("/history?limit=20")
            stage_times["get_history"].append((time.perf_counter() - t0) * 1000)

    lines = [
        "| Pipeline Stage | Mean (ms) | p50 (ms) | p95 (ms) |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for name, vals in stage_times.items():
        s = _stats(vals)
        lines.append(f"| {name} | {s['mean_ms']} | {s['p50_ms']} | {s['p95_ms']} |")
    table = "\n".join(lines)
    print(table)
    return table


if __name__ == "__main__":
    output_table = run_benchmark(runs=20)
    with open("backend/tests/benchmark_output.txt", "w", encoding="utf-8") as f:
        f.write(output_table + "\n")
