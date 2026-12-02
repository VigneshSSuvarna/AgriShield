import argparse
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = ROOT / "data" / "raw" / "crop_pest"
OUTPUT_PATH = ROOT / "data" / "processed" / "processed_crop_pest.csv"

CROP_FILE = RAW_DIR / "Crop_recommendation.csv"
PEST_FILE = RAW_DIR / "RICE.csv"


def process_crop_data() -> pd.DataFrame:
    crop = pd.read_csv(CROP_FILE)
    renamed = pd.DataFrame({
        "nitrogen_mgkg": crop["N"],
        "phosphorus_mgkg": crop["P"],
        "potassium_mgkg": crop["K"],
        "temperature_c": crop["temperature"],
        "humidity_pct": crop["humidity"],
        "ph": crop["ph"],
        "rainfall_mm": crop["rainfall"],
        "label": crop["label"].astype(str).str.strip().str.lower(),
        "crop_label": crop["label"].astype(str).str.strip().str.lower(),
        "pest_name": "",
        "source": "Kaggle crop recommendation",
    })
    return renamed


def process_pest_data() -> pd.DataFrame:
    pest = pd.read_csv(PEST_FILE)
    pest.columns = [column.strip() for column in pest.columns]

    max_temperature = pd.to_numeric(pest.get("MaxT"), errors="coerce")
    min_temperature = pd.to_numeric(pest.get("MinT"), errors="coerce")
    rh1 = pd.to_numeric(pest.get("RH1(%)"), errors="coerce")
    rh2 = pd.to_numeric(pest.get("RH2(%)"), errors="coerce")

    pest_data = pd.DataFrame({
        "temperature_c": (max_temperature + min_temperature) / 2,
        "humidity_pct": (rh1 + rh2) / 2,
        "rainfall_mm": pd.to_numeric(pest.get("RF(mm)"), errors="coerce"),
        "pest_value": pd.to_numeric(pest.get("Pest Value"), errors="coerce"),
        "wind_speed_kmph": pd.to_numeric(pest.get("WS(kmph)"), errors="coerce"),
        "sunshine_hours": pd.to_numeric(pest.get("SSH(hrs)"), errors="coerce"),
        "evaporation_mm": pd.to_numeric(pest.get("EVP(mm)"), errors="coerce"),
        "observation_year": pd.to_numeric(pest.get("Observation Year"), errors="coerce"),
        "standard_week": pd.to_numeric(pest.get("Standard Week"), errors="coerce"),
        "collection_type": pest.get("Collection Type").fillna("unknown").astype(str).str.strip(),
        "pest_name": pest.get("PEST NAME").fillna("unknown").astype(str).str.strip(),
        "location": pest.get("Location").fillna("unknown").astype(str).str.strip(),
        "label": pest.get("PEST NAME").fillna("unknown").astype(str).str.strip(),
        "crop_label": "",
        "source": "Kaggle rice pest and diseases",
    })

    return pest_data


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Build the combined crop and pest dataset without fitting preprocessing "
            "or resampling before the train/test split."
        )
    )
    parser.parse_args()

    if not CROP_FILE.exists():
        raise FileNotFoundError(
            f"Missing {CROP_FILE}. Download atharvaingle/crop-recommendation-dataset."
        )
    if not PEST_FILE.exists():
        raise FileNotFoundError(
            f"Missing {PEST_FILE}. Download zsinghrahulk/rice-pest-and-diseases."
        )

    crop = process_crop_data()
    pest = process_pest_data()
    combined = pd.concat([crop, pest], ignore_index=True, sort=False)

    common_columns = [
        "label", "crop_label", "pest_name", "source",
        "nitrogen_mgkg", "phosphorus_mgkg", "potassium_mgkg",
        "temperature_c", "humidity_pct", "ph", "rainfall_mm",
        "pest_value", "wind_speed_kmph", "sunshine_hours",
        "evaporation_mm", "observation_year", "standard_week",
        "collection_type", "location",
    ]
    combined = combined[[column for column in common_columns if column in combined.columns]]
    for column in combined.select_dtypes(include=["object", "string"]).columns:
        combined[column] = combined[column].fillna("not_applicable")
        combined[column] = combined[column].replace(r"^\s*$", "not_applicable", regex=True)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(OUTPUT_PATH, index=False)

    print(f"Processed crop rows: {len(crop):,}")
    print(f"Processed pest rows: {len(pest):,}")
    print(f"Combined rows: {len(combined):,}")
    print(f"Saved: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
