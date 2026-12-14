
"""AgriShield Feature 4: explain rules and suggest numeric remediation.

Numerical counterfactuals show how sensor conditions could change.
They are not fertilizer prescriptions or guarantees that the ML
prediction will change.
"""

import math
import operator


OPERATORS = {
    "<": operator.lt,
    ">": operator.gt,
    ">=": operator.ge,
    "<=": operator.le,
}


RULE_CONDITIONS = {
    "R1": [
        ("N", "<", "N_CRITICAL"),
        ("N_REQUIREMENT_CONFIRMED", "flag", True),
    ],
    "R2": [
        ("P", "<", "P_CRITICAL"),
        ("P_REQUIREMENT_CONFIRMED", "flag", True),
    ],
    "R3": [
        ("K", "<", "K_CRITICAL"),
        ("K_REQUIREMENT_CONFIRMED", "flag", True),
    ],
    "R4": [
        ("water_depletion", ">=", "RAW_THRESHOLD"),
        ("IRRIGATION_REQUIRED", "flag", True),
    ],
    "R5": [
        ("Moisture", ">=", "M_WATERLOGGING"),
        ("WATERLOGGING_RISK", "flag", True),
    ],
    "R6": [
        ("Soil_pH", "<", "PH_MIN_CROP"),
        ("ACIDITY_CONFIRMED", "flag", True),
    ],
    "R7": [
        ("Soil_pH", ">", "PH_MAX_CROP"),
        ("ALKALINITY_CONFIRMED", "flag", True),
    ],
    "R8": [
        ("Temp", ">", "T_MAX_CROP"),
        ("Moisture", "<", "M_STRESS_CROP"),
    ],
    "R9": [
        ("Humidity", ">", "H_DISEASE_THRESHOLD"),
        ("Temp", ">=", "T_MIN_PATHOGEN"),
        ("Temp", "<=", "T_MAX_PATHOGEN"),
    ],
    "R10": [
        ("DISEASE_CONFIRMED", "flag", True),
        ("REGISTERED_TREATMENT_AVAILABLE", "flag", True),
    ],
}


def valid_number(value):
    if value is None or isinstance(value, bool):
        raise ValueError("Invalid numeric input")

    number = float(value)

    if not math.isfinite(number):
        raise ValueError("Non-finite numeric input")

    return number


def _as_dict(value):
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return value if isinstance(value, dict) else {}


def check_condition(condition, sensor_data, thresholds):
    feature, operation, target = condition
    current_value = sensor_data.get(feature)

    if operation == "flag":
        if not isinstance(current_value, bool):
            return {
                "feature": feature,
                "status": "UNKNOWN",
                "required": target,
                "message": f"Verify the flag: {feature}",
            }

        satisfied = current_value is target

        return {
            "feature": feature,
            "current_value": current_value,
            "required": target,
            "status": "TRUE" if satisfied else "FALSE",
            "message": (
                "Condition satisfied."
                if satisfied
                else f"Verify the required flag {feature}."
            ),
        }

    try:
        current = valid_number(current_value)
        required = valid_number(thresholds.get(target))
    except (ValueError, TypeError, OverflowError):
        return {
            "feature": feature,
            "status": "UNKNOWN",
            "threshold": target,
            "message": f"Verify {feature} and {target}.",
        }

    satisfied = OPERATORS[operation](current, required)

    return {
        "feature": feature,
        "current_value": current,
        "operator": operation,
        "threshold": target,
        "required_value": required,
        "status": "TRUE" if satisfied else "FALSE",
        "message": (
            "Condition satisfied."
            if satisfied
            else f"Condition requires {feature} {operation} {required}."
        ),
    }


def explain_rule(rule_name, sensor_data, thresholds):
    if rule_name not in RULE_CONDITIONS:
        raise ValueError(f"Unknown rule: {rule_name}")

    sensor_data = _as_dict(sensor_data)
    thresholds = _as_dict(thresholds)

    conditions = [
        check_condition(condition, sensor_data, thresholds)
        for condition in RULE_CONDITIONS[rule_name]
    ]

    unmet = [
        item for item in conditions
        if item["status"] == "FALSE"
    ]

    unknown = [
        item for item in conditions
        if item["status"] == "UNKNOWN"
    ]

    if unmet:
        status = "FALSE"
    elif unknown:
        status = "UNKNOWN"
    else:
        status = "TRUE"

    return {
        "rule": rule_name,
        "status": status,
        "conditions": conditions,
        "unmet_conditions": unmet,
        "unknown_conditions": unknown,
        "required_changes": len(unmet),
        "suggestions": [
            item["message"] for item in unmet + unknown
        ],
    }


def generate_counterfactuals(sensor_data, thresholds):
    """Preserve the original rule-explanation interface."""
    return [
        explain_rule(rule, sensor_data, thresholds)
        for rule in RULE_CONDITIONS
    ]


def generate_actionable_adjustments(
    sensor_data,
    thresholds,
    rule_results=None,
):
    """Find minimal numeric changes that clear active risk conditions.

    Boolean confirmation flags are never automatically changed.
    Weather variables are treated as non-controllable.
    """
    sensor_data = _as_dict(sensor_data)
    thresholds = _as_dict(thresholds)

    if not thresholds:
        return []

    flag_statuses = {}

    for item in rule_results or []:
        if isinstance(item, dict):
            rule = item.get("rule") or item.get("rule_id")
            if rule:
                flag_statuses[rule] = item.get("status")

    candidates = [
        ("R1", "N", "N_CRITICAL", "<"),
        ("R2", "P", "P_CRITICAL", "<"),
        ("R3", "K", "K_CRITICAL", "<"),
        ("R5", "Moisture", "M_WATERLOGGING", ">="),
        ("R6", "Soil_pH", "PH_MIN_CROP", "<"),
        ("R7", "Soil_pH", "PH_MAX_CROP", ">"),
    ]

    results = []

    def add_adjustment(rule_id, feature, target, operator_symbol,
                       note, feasibility="field_verification_required"):
        try:
            current = valid_number(sensor_data.get(feature))
            target = valid_number(target)
        except (ValueError, TypeError, OverflowError):
            return

        if feature == "Moisture" and not 0 <= target <= 100:
            return

        if feature == "Soil_pH" and not 0 <= target <= 14:
            return

        if feature in ("N", "P", "K") and target < 0:
            return

        boundary_key = next(
            (
                threshold_name
                for name, sensor, threshold_name, comparison in candidates
                if name == rule_id and sensor == feature
            ),
            None,
        )

        if boundary_key:
            updated = dict(sensor_data)
            updated[feature] = target

            after = check_condition(
                (feature, operator_symbol, boundary_key),
                updated,
                thresholds,
            )

            cleared = after["status"] == "FALSE"
        else:
            cleared = True

        if not cleared:
            return

        delta = target - current

        results.append({
            "rule_id": rule_id,
            "feature": feature,
            "current_value": round(current, 4),
            "target_value": round(target, 4),
            "delta": round(delta, 4),
            "unit": "%" if feature == "Moisture" else (
                "pH" if feature == "Soil_pH" else "sensor units"
            ),
            "expected_flip": "active numeric risk -> inactive",
            "verified_numeric_flip": True,
            "rule_status": flag_statuses.get(rule_id, "UNKNOWN"),
            "feasibility": feasibility,
            "normalized_distance": round(
                abs(delta) / max(1.0, abs(target)), 5
            ),
            "note": note,
        })

    for rule_id, feature, threshold_name, comparison in candidates:
        try:
            current = valid_number(sensor_data.get(feature))
            boundary = valid_number(thresholds.get(threshold_name))
        except (ValueError, TypeError, OverflowError):
            continue

        active = OPERATORS[comparison](current, boundary)

        if not active:
            continue

        if comparison == ">=":
            target = boundary - 0.01
        else:
            target = boundary

        if feature in ("N", "P", "K"):
            note = (
                "Review nutrient requirements and soil-test results "
                "with an agronomist before making fertilizer changes."
            )
        elif feature == "Soil_pH":
            note = (
                "This is a pH threshold target, not an application "
                "rate. Confirm amendments using a soil test."
            )
        else:
            note = (
                "Review drainage and irrigation practices. "
                "Verify soil moisture before making changes."
            )

        add_adjustment(
            rule_id, feature, target, comparison, note
        )

    # R8: high temperature combined with low soil moisture.
    # Temperature is not an actionable control variable.
    try:
        temperature = valid_number(sensor_data.get("Temp"))
        max_temperature = valid_number(thresholds.get("T_MAX_CROP"))
        moisture = valid_number(sensor_data.get("Moisture"))
        minimum_moisture = valid_number(
            thresholds.get("M_STRESS_CROP")
        )

        if temperature > max_temperature and moisture < minimum_moisture:
            if 0 <= minimum_moisture <= 100:
                add_adjustment(
                    "R8",
                    "Moisture",
                    minimum_moisture,
                    "<",
                    (
                        "Temperature remains outside the crop threshold. "
                        "Assess safe irrigation and soil-moisture "
                        "management locally."
                    ),
                    "weather_constrained",
                )
    except (ValueError, TypeError, OverflowError):
        pass

    # R9: humidity and ambient temperature are not directly
    # controllable field adjustments. Do not fabricate values.
    results.sort(
        key=lambda item: (
            item["normalized_distance"],
            item["rule_id"],
        )
    )

    return results


if __name__ == "__main__":
    sample = {
        "N": 20,
        "P": 15,
        "K": 18,
        "Soil_pH": 4.9,
        "Moisture": 90,
        "Temp": 36,
        "Humidity": 85,
    }

    limits = {
        "N_CRITICAL": 30,
        "P_CRITICAL": 20,
        "K_CRITICAL": 25,
        "M_WATERLOGGING": 80,
        "PH_MIN_CROP": 5.5,
        "PH_MAX_CROP": 7.0,
        "T_MAX_CROP": 34,
        "M_STRESS_CROP": 20,
    }

    print("COUNTERFACTUAL REMEDIATION")
    print("--------------------------")

    for item in generate_actionable_adjustments(sample, limits):
        print(
            item["rule_id"],
            item["feature"],
            item["current_value"],
            "->",
            item["target_value"],
            item["feasibility"],
        )
