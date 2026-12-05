import itertools
from typing import Any, Dict, List, Optional

from backend.schemas import TruthTableFlag
from backend.xai_rules.counterfactual import explain_rule

DEFAULT_THRESHOLDS: Dict[str, float] = {
    "N_CRITICAL": 20.0,
    "P_CRITICAL": 20.0,
    "K_CRITICAL": 20.0,
    "RAW_THRESHOLD": 0.50,
    "M_WATERLOGGING": 70.0,
    "PH_MIN_CROP": 5.5,
    "PH_MAX_CROP": 7.0,
    "T_MAX_CROP": 34.0,
    "M_STRESS_CROP": 20.0,
    "H_DISEASE_THRESHOLD": 80.0,
    "T_MIN_PATHOGEN": 20.0,
    "T_MAX_PATHOGEN": 30.0,
}


def _number(data: Dict[str, Any], key: str) -> float:
    """Return a numeric input, or raise ValueError if missing/invalid."""
    value = data.get(key)
    if value is None or isinstance(value, bool):
        raise ValueError(f"Missing or invalid numeric value: {key}")
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Missing or invalid numeric value: {key}")


def _flag(data: Dict[str, Any], key: str) -> bool:
    """Return a Boolean input, or raise ValueError if missing/invalid."""
    value = data.get(key)
    if not isinstance(value, bool):
        raise ValueError(f"Missing or invalid Boolean value: {key}")
    return value


def _evaluate_one(
    rule_name: str, data: Dict[str, Any], thresholds: Dict[str, Any]
) -> bool:
    """Evaluate one named rule. Missing inputs produce UNKNOWN upstream."""
    if rule_name == "R1":
        return _number(data, "N") < _number(thresholds, "N_CRITICAL") and _flag(
            data, "N_REQUIREMENT_CONFIRMED"
        )

    if rule_name == "R2":
        return _number(data, "P") < _number(thresholds, "P_CRITICAL") and _flag(
            data, "P_REQUIREMENT_CONFIRMED"
        )

    if rule_name == "R3":
        return _number(data, "K") < _number(thresholds, "K_CRITICAL") and _flag(
            data, "K_REQUIREMENT_CONFIRMED"
        )

    if rule_name == "R4":
        return _number(data, "water_depletion") >= _number(
            thresholds, "RAW_THRESHOLD"
        ) and _flag(data, "IRRIGATION_REQUIRED")

    if rule_name == "R5":
        return _number(data, "Moisture") >= _number(
            thresholds, "M_WATERLOGGING"
        ) and _flag(data, "WATERLOGGING_RISK")

    if rule_name == "R6":
        return _number(data, "Soil_pH") < _number(
            thresholds, "PH_MIN_CROP"
        ) and _flag(data, "ACIDITY_CONFIRMED")

    if rule_name == "R7":
        return _number(data, "Soil_pH") > _number(
            thresholds, "PH_MAX_CROP"
        ) and _flag(data, "ALKALINITY_CONFIRMED")

    if rule_name == "R8":
        return (
            _number(data, "Temp") > _number(thresholds, "T_MAX_CROP")
            and _number(data, "Moisture") < _number(thresholds, "M_STRESS_CROP")
        )

    if rule_name == "R9":
        temperature = _number(data, "Temp")
        return (
            _number(data, "Humidity") > _number(thresholds, "H_DISEASE_THRESHOLD")
            and _number(thresholds, "T_MIN_PATHOGEN")
            <= temperature
            <= _number(thresholds, "T_MAX_PATHOGEN")
        )

    if rule_name == "R10":
        return _flag(data, "DISEASE_CONFIRMED") and _flag(
            data, "REGISTERED_TREATMENT_AVAILABLE"
        )

    raise KeyError(f"Unknown rule: {rule_name}")


RULE_MESSAGES = {
    "R1": "Possible nitrogen shortage: review soil/plant test and crop-stage need.",
    "R2": "Possible phosphorus shortage: review soil test and crop-stage need.",
    "R3": "Possible potassium shortage: review soil test and crop-stage need.",
    "R4": "Irrigation condition met: check field conditions before irrigating.",
    "R5": "Possible waterlogging: inspect drainage and avoid extra irrigation pending checks.",
    "R6": "Soil acidity condition met: confirm pH and obtain a local lime recommendation.",
    "R7": "Soil alkalinity condition met: confirm soil condition and seek local advice.",
    "R8": "Possible combined heat and water stress: inspect crop and water availability.",
    "R9": "Weather-based disease-risk condition met: scout the crop; this is not disease confirmation.",
    "R10": "Disease and treatment-availability flags are confirmed: review registered options, label and IPM guidance.",
}


def evaluate_rules(
    sensor_data: Dict[str, Any],
    thresholds: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Evaluate R1-R10 with counterfactual remediation."""

    results = []

    for rule_name in [f"R{i}" for i in range(1, 11)]:

        explanation = explain_rule(
            rule_name,
            sensor_data,
            thresholds
        )

        status = explanation["status"]

        if status == "TRUE":
            message = RULE_MESSAGES[rule_name]
        elif status == "FALSE":
            message = "Rule condition not met."
        else:
            message = "Required input or threshold is missing/invalid."

        results.append({
            "rule": rule_name,
            "status": status,
            "message": message,
            "remediation": {
                "required_changes": explanation["required_changes"],
                "unmet_conditions": explanation["unmet_conditions"],
                "unknown_conditions": explanation["unknown_conditions"],
                "suggestions": explanation["suggestions"]
            }
        })

    return results



def build_truth_table_flags(
    payload: Any,
    prediction: str,
    thresholds: Optional[Dict[str, float]] = None,
) -> List[TruthTableFlag]:
    """Convert sensor inputs into validated rule results."""

    sensor_data: Dict[str, Any] = {
        "N": getattr(payload, "N", None),
        "P": getattr(payload, "P", None),
        "K": getattr(payload, "K", None),
        "Soil_pH": getattr(payload, "Soil_pH", None),
        "Temp": getattr(payload, "Temp", None),
        "Humidity": getattr(payload, "Humidity", None),
        "Moisture": getattr(payload, "Moisture", None),
        "water_depletion": getattr(
            payload, "water_depletion", None
        ),

        "N_REQUIREMENT_CONFIRMED": getattr(
            payload, "n_requirement_confirmed", None
        ),
        "P_REQUIREMENT_CONFIRMED": getattr(
            payload, "p_requirement_confirmed", None
        ),
        "K_REQUIREMENT_CONFIRMED": getattr(
            payload, "k_requirement_confirmed", None
        ),
        "IRRIGATION_REQUIRED": getattr(
            payload, "irrigation_required", None
        ),
        "WATERLOGGING_RISK": getattr(
            payload, "waterlogging_risk", None
        ),
        "ACIDITY_CONFIRMED": getattr(
            payload, "acidity_confirmed", None
        ),
        "ALKALINITY_CONFIRMED": getattr(
            payload, "alkalinity_confirmed", None
        ),
        "DISEASE_CONFIRMED": getattr(
            payload, "disease_confirmed", None
        ),
        "REGISTERED_TREATMENT_AVAILABLE": getattr(
            payload, "registered_treatment_available", None
        ),
    }

    active_thresholds = dict(DEFAULT_THRESHOLDS)

    if thresholds:
        active_thresholds.update(thresholds)

    evaluated = evaluate_rules(
        sensor_data,
        active_thresholds
    )

    return [
        TruthTableFlag(
            rule=(
                f"{item['rule']}: "
                f"{RULE_MESSAGES[item['rule']].split(':')[0]}"
            ),
            status=item["status"],
            message=item["message"],
            remediation=item["remediation"],
        )
        for item in evaluated
    ]



def generate_truth_table(
    sensor_data: Dict[str, Any],
    thresholds: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Generate all Boolean combinations."""

    flag_keys = [
        "N_REQUIREMENT_CONFIRMED",
        "P_REQUIREMENT_CONFIRMED",
        "K_REQUIREMENT_CONFIRMED",
        "IRRIGATION_REQUIRED",
        "WATERLOGGING_RISK",
        "ACIDITY_CONFIRMED",
        "ALKALINITY_CONFIRMED",
        "DISEASE_CONFIRMED",
        "REGISTERED_TREATMENT_AVAILABLE",
    ]

    current_flags = [
        sensor_data.get(k) for k in flag_keys
    ]

    has_complete_state = all(
        isinstance(value, bool)
        for value in current_flags
    )

    truth_table_array = []

    for combo in itertools.product(
        [False, True], repeat=len(flag_keys)
    ):
        test_data = dict(sensor_data)

        for k, val in zip(flag_keys, combo):
            test_data[k] = val

        evaluation = evaluate_rules(
            test_data, thresholds
        )

        is_active_state = (
            has_complete_state
            and list(combo) == current_flags
        )

        row: Dict[str, Any] = {
            "combination": {
                k: v for k, v in zip(flag_keys, combo)
            },
            "is_current_state": is_active_state,
        }

        for res in evaluation:
            row[res["rule"]] = res["status"]

        truth_table_array.append(row)

    return truth_table_array
