import hashlib
import json
import math
from pathlib import Path

import pandas as pd
import pytest
from PIL import Image
from sklearn.model_selection import train_test_split


ROOT = Path(__file__).resolve().parents[2]
PLOTS = Path(__file__).resolve().parent / "plots"

DATASET = ROOT / "data" / "processed" / "processed_crop_pest.csv"

MANIFEST = (
    ROOT / "models" / "ensemble"
    / "crop_recommendation" / "artifact_manifest.json"
)

FEATURES = {
    "nitrogen_mgkg",
    "phosphorus_mgkg",
    "potassium_mgkg",
    "temperature_c",
    "humidity_pct",
    "ph",
    "rainfall_mm"
}


@pytest.fixture(scope="module")
def report():
    path = PLOTS / "global_shap_report.json"

    assert path.is_file(), "SHAP report is missing."

    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest():
    return json.loads(
        MANIFEST.read_text(encoding="utf-8")
    )


def test_report_exists():
    assert (PLOTS / "global_shap_report.json").is_file()


def test_dataset_dimensions(report):
    assert report["training_rows"] == 1760
    assert report["test_rows"] == 440
    assert report["number_of_classes"] == 22


def test_full_test_coverage(report):
    assert report["explanation_samples"] == 440
    assert report["explanation_samples"] == report["test_rows"]


def test_background_size(report):
    assert report["background_samples"] == 30


def test_random_seed(report):
    assert report["random_seed"] == 42


def test_shap_algorithm(report):
    assert report["algorithm"] == "Exact SHAP"


def test_feature_names(report):
    ranking = report["feature_ranking"]

    assert len(ranking) == 7

    names = {item["feature"] for item in ranking}

    assert names == FEATURES


def test_feature_importance_values(report):
    for item in report["feature_ranking"]:
        value = item["mean_absolute_shap"]

        assert math.isfinite(value)
        assert value >= 0


def test_feature_ranking_order(report):
    scores = [
        item["mean_absolute_shap"]
        for item in report["feature_ranking"]
    ]

    assert scores == sorted(scores, reverse=True)


def test_shap_additivity(report):
    error = report["maximum_additivity_error"]

    assert math.isfinite(error)
    assert 0 <= error <= 1e-5


def test_unique_sample_indices(report):
    background = report["background_row_indices"]
    samples = report["explanation_row_indices"]

    assert len(background) == 30
    assert len(samples) == 440

    assert len(set(background)) == 30
    assert len(set(samples)) == 440


def test_no_background_test_overlap(report):
    background = set(report["background_row_indices"])
    samples = set(report["explanation_row_indices"])

    assert background.isdisjoint(samples)


def test_original_training_split(report, manifest):
    data = pd.read_csv(DATASET)

    crop_data = data.loc[
        data["source"] == manifest["source"]
    ].copy()

    labels = crop_data["label"].astype("string").str.strip()

    usable = labels.notna() & labels.ne("")

    labels = labels.loc[usable].astype(str).reset_index(drop=True)

    label_to_id = {
        label: int(class_id)
        for class_id, label
        in manifest["class_mapping"].items()
    }

    y = labels.map(label_to_id).astype("int64")

    train_indices, test_indices = train_test_split(
        list(range(len(y))),
        test_size=manifest["training"]["test_size"],
        random_state=manifest["training"]["random_state"],
        stratify=y
    )

    background = set(report["background_row_indices"])
    explained = set(report["explanation_row_indices"])

    assert background.issubset(set(train_indices))
    assert explained == set(test_indices)


def test_dataset_checksum(report, manifest):
    actual_hash = hashlib.sha256(
        DATASET.read_bytes()
    ).hexdigest()

    assert actual_hash == report["dataset_sha256"]
    assert actual_hash == manifest["dataset"]["sha256"]


@pytest.mark.parametrize(
    "filename",
    [
        "shap_summary_bar.png",
        "shap_summary_beeswarm.png"
    ]
)
def test_generated_graphs(filename):
    path = PLOTS / filename

    assert path.is_file()
    assert path.stat().st_size > 0

    with Image.open(path) as image:
        assert image.format == "PNG"
        assert image.width > 0
        assert image.height > 0
        image.verify()


def test_execution_time(report):
    assert math.isfinite(report["execution_time_seconds"])
    assert report["execution_time_seconds"] > 0


def test_methodology_documents():
    folder = Path(__file__).resolve().parent

    documents = [
        "BOOLEAN_LOGIC_METHODOLOGY.md",
        "XAI_METHODOLOGY.md"
    ]

    for filename in documents:
        path = folder / filename

        assert path.is_file()
        assert path.stat().st_size > 0