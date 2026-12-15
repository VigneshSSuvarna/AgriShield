
"""AgriShield Feature 6: prompts and deterministic report builder."""

import json
from typing import Any, Dict, List


REPORT_HEADINGS = [
    "Executive Diagnosis & Confidence Summary",
    "Pathogen / Agronomic Mechanism & Risk Assessment",
    "Explainable AI & Symbolic Rule Audit",
    "Immediate 48-Hour Field Action Plan",
    "Targeted Treatment, Irrigation & Soil Remediation",
    "14-Day Monitoring & Preventive Schedule",
]


AGRISHIELD_SYSTEM_PROMPT = """
You are AgriShield's agricultural reporting assistant.

Write an evidence-based Markdown report using only the
information in the supplied JSON.

Use EXACTLY these six section headings:

### 1. Executive Diagnosis & Confidence Summary
### 2. Pathogen / Agronomic Mechanism & Risk Assessment
### 3. Explainable AI & Symbolic Rule Audit
### 4. Immediate 48-Hour Field Action Plan
### 5. Targeted Treatment, Irrigation & Soil Remediation
### 6. 14-Day Monitoring & Preventive Schedule

Instructions:
- State the predicted crop or condition and confidence.
- Explain what is known about the risk using supplied data.
- If disease mechanisms are unknown, say so.
- Explain SHAP as a contribution to model output, not causation.
- Discuss TRUE, FALSE and UNKNOWN rule states accurately.
- Include available counterfactual sensor adjustments.
- Distinguish numeric rule changes from proven ML changes.
- Explain available immediate and preventive actions.
- Include Day 3, Day 7 and Day 14 monitoring reminders.
- Do not invent pathogens, measurements, crop-specific
  thresholds, chemical dosages or treatment guarantees.
- If evidence is missing, say it is unavailable.
- Recommend consulting a qualified local agronomist
  before pesticide or fertilizer application.
- Aim for 450 to 650 words when sufficient data is available.

Return only a complete Markdown report.
"""


def _as_dict(value):
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return value if isinstance(value, dict) else {}


def _items(value):
    if value is None:
        return []

    if isinstance(value, str):
        return [value.strip()] if value.strip() else []

    if isinstance(value, list):
        output = []
        for item in value:
            output.extend(_items(item))
        return output

    if isinstance(value, dict):
        for key in ("items", "steps", "actions", "recommendations"):
            if key in value:
                return _items(value[key])

        description = value.get("description")
        if description:
            return _items(description)

    return []


def _bullets(items, fallback):
    if not items:
        return f"- {fallback}"

    return "\n".join(f"- {item}" for item in items)


def _probability(value):
    try:
        number = float(value)
        if not 0 <= number <= 1:
            return None
        return f"{number * 100:.2f}%"
    except (ValueError, TypeError):
        return None


def build_diagnosis_messages(
    contract_data: Dict[str, Any],
) -> List[Dict[str, str]]:
    """Prepare the same diagnosis context for live LLM formatting."""
    context = {
        "prediction_type": contract_data.get(
            "prediction_type", "diagnosis"
        ),
        "prediction": contract_data.get("prediction"),
        "probabilities": contract_data.get("probabilities", {}),
        "confidence": contract_data.get("confidence"),
        "crop": contract_data.get("crop"),
        "disease": contract_data.get("disease"),
        "shap_drivers": contract_data.get("shap_drivers", []),
        "truth_table_flags": contract_data.get(
            "truth_table_flags", []
        ),
        "counterfactuals": contract_data.get(
            "counterfactuals", []
        ),
        "warnings": contract_data.get("warnings", []),
        "action_plan": contract_data.get("action_plan", {}),
    }

    return [
        {
            "role": "system",
            "content": AGRISHIELD_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": json.dumps(context, default=str),
        },
    ]


def assemble_markdown_report(
    contract_data: Dict[str, Any],
    llm_driver_bullets: str = "",
    report_source: str = "deterministic_fallback",
) -> str:
    """Generate all six sections even without an LLM API key."""

    prediction = str(
        contract_data.get("prediction") or "Unavailable"
    )

    prediction_type = str(
        contract_data.get("prediction_type") or "diagnosis"
    )

    probabilities = _as_dict(
        contract_data.get("probabilities")
    )

    flags = contract_data.get("truth_table_flags") or []
    drivers = contract_data.get("shap_drivers") or []
    counterfactuals = contract_data.get("counterfactuals") or []
    warnings = contract_data.get("warnings") or []

    action_plan = _as_dict(
        contract_data.get("action_plan")
    )

    confidence = _probability(
        probabilities.get(prediction)
    )

    if confidence is None:
        confidence = _probability(
            contract_data.get("confidence")
        )

    if confidence is None:
        probability_values = [
            _probability(value)
            for value in probabilities.values()
        ]
        confidence = next(
            (item for item in probability_values if item),
            "Unavailable",
        )

    if prediction_type == "crop_recommendation":
        prediction_title = "Recommended crop"
        risk_description = (
            "This result recommends a crop based on available "
            "sensor measurements. It does not establish that "
            "a disease is present."
        )
    else:
        prediction_title = "Predicted condition"
        risk_description = (
            "This is a model-generated assessment. The result "
            "should be verified against field observations "
            "before agricultural treatment decisions."
        )

    warning_items = [
        str(item) for item in warnings
        if item is not None
    ]

    if isinstance(flags, dict):
        flags = [
            {"rule": key, "status": value}
            for key, value in flags.items()
        ]

    rule_lines = []

    for item in flags:
        item = _as_dict(item)

        if not item:
            continue

        rule = str(
            item.get("rule") or item.get("rule_id") or "Rule"
        )
        status = str(item.get("status") or "UNKNOWN")
        message = str(item.get("message") or "")

        rule_lines.append(
            f"- **{rule}: {status}.** {message}".strip()
        )

    shap_lines = []

    for item in drivers:
        item = _as_dict(item)

        try:
            impact = float(item.get("impact"))
        except (ValueError, TypeError):
            continue

        feature = str(item.get("feature") or "Sensor")

        direction = (
            "increased" if impact > 0 else
            "decreased" if impact < 0 else
            "did not change"
        )

        shap_lines.append(
            f"- **{feature}: {impact:+.3f}** — "
            f"{direction} the model output score."
        )

    counterfactual_lines = []

    for item in counterfactuals:
        item = _as_dict(item)

        if not item:
            continue

        feature = item.get("feature", "Sensor")
        current = item.get("current_value")
        target = item.get("target_value")
        delta = item.get("delta")
        rule = item.get("rule_id", "Rule")
        note = item.get("note", "")

        if current is None or target is None:
            continue

        counterfactual_lines.append(
            f"- **{rule} / {feature}:** "
            f"{current} → {target} "
            f"(change {delta}). {note}"
        )

    immediate = _items(
        action_plan.get("immediate_actions")
    )

    treatment = _items(
        action_plan.get("treatment_and_soil")
    )

    monitoring = _items(
        action_plan.get("monitoring_schedule")
    )

    prevention = _items(
        action_plan.get("prevention_tips")
    )

    if not monitoring:
        monitoring = [
            "Day 3: Record new symptoms and photograph the crop.",
            "Day 7: Compare symptoms with the original observation.",
            "Day 14: Document progress and seek local advice "
            "if the condition persists or worsens.",
        ]

    warning_section = _bullets(
        warning_items,
        "No additional validation warnings were supplied.",
    )

    rule_section = _bullets(
        rule_lines,
        "No Boolean rule trace was supplied.",
    )

    shap_section = _bullets(
        shap_lines,
        "No SHAP feature contributions were supplied.",
    )

    counterfactual_section = _bullets(
        counterfactual_lines,
        "No verified numeric counterfactual adjustment "
        "was available for this diagnosis.",
    )

    immediate_section = _bullets(
        immediate,
        "Inspect affected plants, verify the crop and "
        "record symptoms before choosing an intervention.",
    )

    treatment_section = _bullets(
        treatment,
        "Use locally verified soil tests, crop guidance and "
        "qualified agricultural advice before treatment.",
    )

    monitoring_section = _bullets(
        monitoring,
        "Continue regular field observations.",
    )

    prevention_section = _bullets(
        prevention,
        "Review crop sanitation, irrigation, crop rotation "
        "and suitable local varieties.",
    )

    markdown = f"""### 1. {REPORT_HEADINGS[0]}

- **{prediction_title}:** {prediction}
- **Prediction confidence:** {confidence}
- **Prediction type:** {prediction_type}

{risk_description}

**Validation notes**

{warning_section}

### 2. {REPORT_HEADINGS[1]}

The result should be interpreted in the context of
crop growth stage, weather, soil conditions and visible
symptoms. Those factors may not all be represented
in the available input data.

A pathogen or agronomic mechanism cannot be confirmed
from the prediction label alone. If symptoms are severe,
spreading or inconsistent with the prediction,
seek a qualified field assessment.

### 3. {REPORT_HEADINGS[2]}

**Model feature contributions**

{shap_section}

**Boolean rule audit**

{rule_section}

**Counterfactual sensor adjustments**

{counterfactual_section}

A counterfactual target indicates how a numerical
rule condition could change. It does not guarantee
a different machine-learning prediction, prove
causation or specify fertilizer application rates.

SHAP values describe contributions to the model output,
not direct agricultural causes.

### 4. {REPORT_HEADINGS[3]}

{immediate_section}

Document the original observations and avoid
unverified treatment decisions. Where several
warnings appear together, obtain local expert advice.

### 5. {REPORT_HEADINGS[4]}

{treatment_section}

Any changes to fertilizer, soil amendments,
irrigation or crop-protection products must be
checked against locally applicable guidance,
soil-test information and registered product labels.

### 6. {REPORT_HEADINGS[5]}

**Follow-up monitoring**

{monitoring_section}

**Long-term prevention**

{prevention_section}

Review the condition regularly rather than assuming
that the first intervention has resolved the problem.
Consult a qualified agronomist or Krishi Vigyan Kendra
when the condition does not improve.

---

*Report source: {report_source}. Generated from supplied
diagnosis information; not a substitute for field verification.*
"""

    return markdown.strip()
