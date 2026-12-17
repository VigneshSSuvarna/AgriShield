"""AgriShield Feature 6: prompts and deterministic report builder."""

import json
from typing import Any, Dict, List


REPORT_HEADINGS = [
    "Executive Diagnosis & Confidence Summary",
    "Pathogen / Agronomic Mechanism & Risk Assessment",
    "Explainable AI (SHAP) & Symbolic Rule Audit (R1–R10)",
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
### 3. Explainable AI (SHAP) & Symbolic Rule Audit (R1–R10)
### 4. Immediate 48-Hour Field Action Plan
### 5. Targeted Treatment, Irrigation & Soil Remediation
### 6. 14-Day Monitoring & Preventive Schedule

Instructions:
- Write approximately 450–650 words across all six sections; finish every section.
- State the predicted crop or condition, confidence, status, and important limitations.
- Explain the supplied causal agent, visual symptoms, and favorable conditions when present.
- Explain SHAP as a contribution to model output, not agricultural causation.
- Audit the available R1–R10 flags accurately; distinguish TRUE, FALSE, and UNKNOWN.
- Include supplied counterfactual targets and their feasibility; do not imply they guarantee an ML change.
- Give a practical first-48-hour plan, targeted treatment and soil/irrigation guidance.
- Include specific Day 3, Day 7, and Day 14 monitoring and prevention actions.
- Use only supplied context; say when measurements, weather, or field verification are unavailable.
- Do not invent pathogens, measurements, crop-specific
  thresholds, chemical dosages or treatment guarantees.
- Recommend consulting a qualified local agronomist
  before pesticide or fertilizer application.

Return only a complete Markdown report.
"""


def _as_dict(value: Any) -> Dict[str, Any]:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return value if isinstance(value, dict) else {}


def _items(value: Any) -> List[str]:
    if value is None:
        return []

    if isinstance(value, str):
        cleaned = value.strip()
        return [cleaned] if cleaned else []

    if isinstance(value, list):
        output: List[str] = []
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


def _bullets(items: List[str], fallback: str) -> str:
    cleaned = [str(item).lstrip("- ").strip() for item in items if str(item).strip()]
    if not cleaned:
        return f"- {fallback}"

    return "\n".join(f"- {item}" for item in cleaned)


def _probability(value: Any) -> str | None:
    try:
        number = float(value)
        if number < 0:
            return None
        if number > 1.0 and number <= 100.0:
            return f"{number:.2f}%"
        if number <= 1.0:
            return f"{number * 100:.2f}%"
        return None
    except (ValueError, TypeError):
        return None


def _extract_sensor_inputs(contract_data: Dict[str, Any]) -> Dict[str, Any]:
    sensor_keys = (
        "N",
        "P",
        "K",
        "Soil_pH",
        "ph",
        "Temp",
        "temperature_c",
        "Humidity",
        "humidity_pct",
        "Moisture",
        "Rainfall",
        "rainfall_mm",
        "water_depletion",
    )
    extracted: Dict[str, Any] = {}
    for key in sensor_keys:
        if key in contract_data and contract_data[key] is not None:
            extracted[key] = contract_data[key]

    nested_inputs = _as_dict(contract_data.get("input_payload"))
    for key in sensor_keys:
        if key not in extracted and key in nested_inputs and nested_inputs[key] is not None:
            extracted[key] = nested_inputs[key]

    return extracted


def build_diagnosis_messages(
    contract_data: Dict[str, Any],
) -> List[Dict[str, str]]:
    """Prepare unified sensor and leaf-image diagnosis context for live LLM formatting."""
    data = _as_dict(contract_data)
    context = {
        "prediction_type": data.get("prediction_type", "diagnosis"),
        "prediction": data.get("prediction"),
        "probabilities": _as_dict(data.get("probabilities")),
        "confidence": data.get("confidence"),
        "classification_status": data.get("classification_status"),
        "model_version": data.get("model_version"),
        "lesion_severity": data.get("lesion_severity"),
        "crop_metadata": data.get("crop_metadata"),
        "disease_context": _as_dict(data.get("disease_context")),
        "crop": data.get("crop"),
        "disease": data.get("disease"),
        "sensor_inputs": _extract_sensor_inputs(data),
        "shap_drivers": data.get("shap_drivers") or [],
        "truth_table_flags": data.get("truth_table_flags") or [],
        "counterfactuals": data.get("counterfactuals") or [],
        "warnings": data.get("warnings") or [],
        "action_plan": _as_dict(data.get("action_plan")),
    }

    return [
        {
            "role": "system",
            "content": AGRISHIELD_SYSTEM_PROMPT.strip(),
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
    """Generate all six standardized Markdown sections even without an LLM API key."""
    data = _as_dict(contract_data)

    prediction = str(data.get("prediction") or "Unavailable")
    prediction_type = str(data.get("prediction_type") or "diagnosis")
    classification_status = str(data.get("classification_status") or "").strip()
    model_version = str(data.get("model_version") or "").strip()
    lesion_severity = data.get("lesion_severity")
    crop_metadata = data.get("crop_metadata")
    sensor_inputs = _extract_sensor_inputs(data)

    probabilities = _as_dict(data.get("probabilities"))
    flags = data.get("truth_table_flags") or []
    drivers = data.get("shap_drivers") or []
    counterfactuals = data.get("counterfactuals") or []
    warnings = data.get("warnings") or []
    action_plan = _as_dict(data.get("action_plan"))
    disease_context = _as_dict(data.get("disease_context"))

    confidence = _probability(probabilities.get(prediction))
    if confidence is None:
        confidence = _probability(data.get("confidence"))
    if confidence is None:
        probability_values = [_probability(value) for value in probabilities.values()]
        confidence = next((item for item in probability_values if item), "Unavailable")

    if prediction_type == "crop_recommendation":
        prediction_title = "Recommended crop"
        risk_description = (
            "This result recommends a crop based on available sensor measurements. "
            "It does not establish that a disease is present."
        )
    elif prediction_type == "image_classification":
        prediction_title = "Predicted leaf classification"
        risk_description = (
            "This result comes from leaf-image classification and should be "
            "verified against field symptoms and local crop guidance before treatment."
        )
    else:
        prediction_title = "Predicted condition"
        risk_description = (
            "This is a model-generated assessment. The result should be verified "
            "against field observations before agricultural treatment decisions."
        )

    summary_bullets = [
        f"**{prediction_title}:** {prediction}",
        f"**Prediction confidence:** {confidence}",
        f"**Prediction type:** {prediction_type}",
    ]
    if classification_status:
        summary_bullets.append(f"**Classification status:** {classification_status}")
    if model_version:
        summary_bullets.append(f"**Model version:** {model_version}")
    if lesion_severity is not None and str(lesion_severity).strip():
        summary_bullets.append(f"**Lesion severity:** {lesion_severity}")
    if crop_metadata:
        if isinstance(crop_metadata, dict):
            crop_metadata = ", ".join(
                f"{key}: {value}"
                for key, value in crop_metadata.items()
                if value is not None
            )
        summary_bullets.append(f"**Crop metadata:** {crop_metadata}")
    if sensor_inputs:
        formatted_sensors = ", ".join(f"{k}={v}" for k, v in sensor_inputs.items())
        summary_bullets.append(f"**Supplied sensor readings:** {formatted_sensors}")

    warning_items = [
        str(item) for item in warnings if item is not None and str(item).strip()
    ][:3]

    if isinstance(flags, dict):
        flags = [{"rule": key, "status": value} for key, value in flags.items()]

    rule_lines: List[str] = []
    for item in flags:
        item_dict = _as_dict(item)
        if not item_dict:
            continue
        rule = str(item_dict.get("rule") or item_dict.get("rule_id") or "Rule")
        status = str(item_dict.get("status") or "UNKNOWN")
        message = str(item_dict.get("message") or "").strip()
        suffix = f" {message}" if message else ""
        rule_lines.append(f"**{rule}: {status}.**{suffix[:120]}")

    shap_lines: List[str] = []
    if llm_driver_bullets and llm_driver_bullets.strip():
        shap_lines.extend(_items(llm_driver_bullets)[:5])
    else:
        for item in drivers[:5]:
            item_dict = _as_dict(item)
            try:
                impact = float(item_dict.get("impact"))
            except (ValueError, TypeError):
                continue

            feature = str(item_dict.get("feature") or "Sensor")
            direction = (
                "increased"
                if impact > 0
                else "decreased"
                if impact < 0
                else "did not change"
            )
            shap_lines.append(
                f"**{feature}: {impact:+.3f}** — {direction} the model output score."
            )

    counterfactual_lines: List[str] = []
    for item in counterfactuals[:3]:
        item_dict = _as_dict(item)
        if not item_dict:
            continue

        feature = item_dict.get("feature", "Sensor")
        current = item_dict.get("current_value")
        target = item_dict.get("target_value")
        delta = item_dict.get("delta")
        unit = str(item_dict.get("unit") or "").strip()
        feasibility = str(item_dict.get("feasibility") or "").strip()
        rule = item_dict.get("rule_id") or item_dict.get("rule") or "Rule"
        note = str(
            item_dict.get("action_summary") or item_dict.get("note") or ""
        ).strip()

        if current is None or target is None:
            continue

        unit_suffix = f" {unit}" if unit else ""
        delta_part = f" (delta {delta}{unit_suffix})" if delta is not None else ""
        feas_part = f" [feasibility: {feasibility}]" if feasibility else ""
        note_part = f" {note}" if note else ""

        counterfactual_lines.append(
            f"**{rule} / {feature}:** {current}{unit_suffix} -> "
            f"{target}{unit_suffix}{delta_part}.{feas_part}{note_part}"
        )

    immediate = (
        _items(action_plan.get("immediate_actions"))
        or _items(disease_context.get("immediate_actions"))
    )[:3]
    has_explicit_immediate = bool(immediate)
    treatment = (
        _items(action_plan.get("treatment_and_soil"))
        or _items(disease_context.get("treatment_protocol"))
    )[:3]
    has_explicit_treatment = bool(treatment)
    monitoring = _items(action_plan.get("monitoring_schedule"))
    has_explicit_monitoring = bool(monitoring)
    prevention = (
        _items(action_plan.get("prevention_tips"))
        or _items(disease_context.get("preventive_practices"))
    )[:3]

    causal_agent = str(disease_context.get("causal_agent") or "").strip()
    visual_symptoms = _items(disease_context.get("visual_symptoms"))[:2]
    favorable_conditions = _items(disease_context.get("favorable_conditions"))[:2]

    if not monitoring:
        monitoring = [
            "Day 3: Record new symptoms and photograph the crop.",
            "Day 7: Compare symptoms with the original observation.",
            "Day 14: Document progress and seek local advice if the condition persists or worsens.",
        ]

    summary_section = _bullets(summary_bullets, "No summary details available.")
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
        "No verified numeric counterfactual adjustment was available for this diagnosis.",
    )
    rule_audit_note = (
        "Counterfactuals are targets, not guaranteed model changes or prescriptions. "
        "SHAP describes scores, not causes. TRUE means met, FALSE not met, and UNKNOWN "
        "means missing evidence. Flags use supplied inputs, not field confirmation; "
        "FALSE or UNKNOWN does not rule out risk."
        if rule_lines
        else "A counterfactual target describes a numeric rule change; it does not guarantee "
        "an ML prediction change, prove causation, or specify an application rate. "
        "SHAP contributions are not causes or pathogen evidence. R1–R10 check their "
        "stated inputs, not laboratory confirmation. TRUE means a condition evaluated "
        "true, FALSE means it did not, and UNKNOWN means evidence was missing; neither "
        "FALSE nor UNKNOWN proves field risk is absent."
    )
    immediate_note = (
        "Record crop stage and symptoms with photos; check recent irrigation, rainfall, "
        "and drainage. Seek local advice if symptoms spread."
        if has_explicit_immediate
        else "Document symptoms and crop stage, photograph affected plants, and inspect "
        "nearby rows. Check recent irrigation, rainfall, drainage, and spray history. "
        "Avoid moving suspect wet foliage; contact a local adviser if symptoms spread."
    )
    if disease_context:
        immediate_note += (
            " Mark affected plants and revisit them during scheduled follow-up checks."
        )
    treatment_note = (
        "Follow registered labels and local guidance; rates and intervals are not inferred. "
        "Check root-zone moisture, and base soil amendments on representative tests."
        if has_explicit_treatment
        else "Check fertilizer, soil amendments, irrigation, and crop-protection decisions "
        "against local guidance, soil tests, and registered labels. Do not infer a rate, "
        "tank mix, re-entry interval, or harvest interval here. Check root-zone moisture "
        "and drainage before irrigation. Base nutrient or pH amendments on a "
        "representative soil test, not a model score. Seek agronomic advice before "
        "applying crop-protection products."
    )
    monitoring_note = (
        "At each review, log symptoms, crop vigor, and moisture. Escalate persistent or "
        "worsening conditions to a local adviser."
        if has_explicit_monitoring
        else "On Day 3, compare photographs and note new symptoms. On Day 7, reassess spread, "
        "crop vigor, moisture, and response to verified actions. On Day 14, document "
        "the trend and seek local review if it persists or worsens. Continue sanitation, "
        "balanced nutrition, suitable spacing, careful irrigation, and crop-appropriate "
        "rotation; do not assume one intervention has resolved the field problem."
    )
    immediate_section = _bullets(
        immediate,
        "Inspect affected plants, verify the crop and record symptoms before choosing an intervention.",
    )
    treatment_section = _bullets(
        treatment,
        "Use locally verified soil tests, crop guidance and qualified agricultural advice before treatment.",
    )
    monitoring_section = _bullets(
        monitoring,
        "Continue regular field observations.",
    )
    prevention_section = _bullets(
        prevention,
        "Review crop sanitation, irrigation, crop rotation and suitable local varieties.",
    )
    symptoms_section = _bullets(
        visual_symptoms,
        "Specific visual symptoms were not supplied; inspect the crop and verify in the field.",
    )
    conditions_section = _bullets(
        favorable_conditions,
        "Weather and field conditions were not supplied, so disease-conducive conditions cannot be assessed.",
    )
    agent_summary = (
        f"Supplied context identifies **{causal_agent}** as a possible causal agent; "
        "verify symptoms and diagnosis locally before targeting it."
        if causal_agent
        else "No causal agent is confirmed from the prediction alone."
    )

    markdown = f"""### 1. {REPORT_HEADINGS[0]}

{summary_section}

{risk_description} A model score is a screening signal, not proof of infection
or a treatment response. Compare it with crop stage and field observations;
repeat uncertain observations and seek local confirmation.

**Validation notes**

{warning_section}

### 2. {REPORT_HEADINGS[1]}

{agent_summary} Verify visible symptoms on representative plants before intervention.

**Symptoms to check**

{symptoms_section}

**Conditions that can increase risk**

{conditions_section}

Weather, cultivar, crop stage, and field history change risk. Missing evidence
was not inferred; seek local confirmation before treatment when uncertain.

### 3. {REPORT_HEADINGS[2]}

**Model feature contributions**

{shap_section}

**Boolean rule audit**

{rule_section}

**Counterfactual sensor adjustments**

{counterfactual_section}

{rule_audit_note}

### 4. {REPORT_HEADINGS[3]}

{immediate_section}

{immediate_note}

### 5. {REPORT_HEADINGS[4]}

{treatment_section}

{treatment_note}

### 6. {REPORT_HEADINGS[5]}

**Follow-up monitoring**

{monitoring_section}

**Long-term prevention**

{prevention_section}

{monitoring_note}

---

*Report source: {report_source}. Generated from supplied
diagnosis information; not a substitute for field verification.*
"""

    return markdown.strip()
