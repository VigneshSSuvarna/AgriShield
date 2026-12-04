
import json
from typing import Any, Dict, List

AGRISHIELD_SYSTEM_PROMPT = """
Return ONLY 3 concise Markdown bullet points explaining
the sensor contributions to the predicted class.

Format:
- **<feature> (<impact>):** <concise interpretation>

Positive SHAP values increase the predicted class score.
Negative SHAP values decrease the predicted class score.

For crop recommendation, explain contributions to the
recommended crop, not disease risk.

Do not interpret SHAP values as causal effects,
protective effects, or treatment recommendations.
"""


def build_diagnosis_messages(
    contract_data: Dict[str, Any]
) -> List[Dict[str, str]]:

    payload = {
        "prediction_type": contract_data.get(
            "prediction_type", "diagnosis"
        ),
        "prediction": contract_data.get("prediction"),
        "shap_drivers": contract_data.get("shap_drivers"),
    }

    return [
        {
            "role": "system",
            "content": AGRISHIELD_SYSTEM_PROMPT
        },
        {
            "role": "user",
            "content": json.dumps(
                payload, separators=(",", ":")
            )
        },
    ]


def assemble_markdown_report(
    contract_data: Dict[str, Any],
    llm_driver_bullets: str
) -> str:

    prediction = contract_data.get(
        "prediction", "Unknown"
    )

    prediction_type = contract_data.get(
        "prediction_type", "diagnosis"
    )

    probs = contract_data.get("probabilities", {})
    flags = contract_data.get("truth_table_flags", [])

    if prediction_type == "crop_recommendation":
        heading = "Crop Recommendation Summary"
        prediction_label = "Recommended Crop"
        breakdown_label = "Crop Probability Breakdown"
    else:
        heading = "Diagnosis Summary"
        prediction_label = "Primary Prediction"
        breakdown_label = "Risk Breakdown"

    top_conf = probs.get(
        prediction, max(probs.values(), default=0.0)
    ) * 100

    prob_lines = "\n".join(
        f"  - **{label}:** {score * 100:.2f}%"
        for label, score in probs.items()
    )

    table_rows = "\n".join(
        f"| {item.get('rule', '')} | "
        f"{item.get('status', '')} |"
        for item in flags
    )

    return (
        f"### {heading}\n"
        f"- **{prediction_label}:** "
        f"{prediction} ({top_conf:.2f}% confidence)\n"
        f"- **{breakdown_label}:**\n"
        f"{prob_lines}\n\n"
        f"### Agronomic Action Matrix\n"
        f"| Agronomic Rule | Status |\n"
        f"| :--- | :--- |\n"
        f"{table_rows}\n\n"
        f"Rule conditions are not treatment instructions.\n\n"
        f"### Key Sensor Drivers (SHAP)\n"
        f"{llm_driver_bullets.strip()}\n\n"
        f"SHAP values explain model predictions, "
        f"not causal agricultural effects."
    )
