import itertools
from typing import Any, Dict, List, Optional

from backend.schemas import TruthTableFlag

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
    sensor_data: Dict[str, Any], thresholds: Dict[str, Any]
) -> List[Dict[str, str]]:
    """Evaluate R1-R10."""
    results = []

    for rule_name in [f"R{i}" for i in range(1, 11)]:
        try:
            is_true = _evaluate_one(rule_name, sensor_data, thresholds)
            status = "TRUE" if is_true else "FALSE"
            message = RULE_MESSAGES[rule_name] if is_true else "Rule condition not met."
        except (ValueError, KeyError):
            status = "UNKNOWN"
            message = "Required input or threshold is missing/invalid."

        results.append({
            "rule": rule_name,
            "status": status,
            "message": message,
        })

    return results


def build_truth_table_flags(
    payload: Any,
    prediction: str,
    thresholds: Optional[Dict[str, float]] = None,
) -> List[TruthTableFlag]:
    """Convert a validated sensor/action payload into TruthTableFlag items."""
    planned = {
        action.strip().lower() for action in getattr(payload, "planned_actions", [])
    }
    water_depletion = getattr(payload, "water_depletion", None)
    if water_depletion is None:
        moisture = float(getattr(payload, "Moisture", 0.0))
        water_depletion = round(max(0.0, min(1.0, (100.0 - moisture) / 100.0)), 4)

    disease_confirmed = bool(
        getattr(payload, "disease_confirmed", False)
        or (prediction and "healthy" not in prediction.lower())
    )

    sensor_data: Dict[str, Any] = {
        "N": float(getattr(payload, "N")),
        "P": float(getattr(payload, "P")),
        "K": float(getattr(payload, "K")),
        "Soil_pH": float(getattr(payload, "Soil_pH")),
        "Temp": float(getattr(payload, "Temp")),
        "Humidity": float(getattr(payload, "Humidity")),
        "Moisture": float(getattr(payload, "Moisture")),
        "water_depletion": float(water_depletion),
        "N_REQUIREMENT_CONFIRMED": bool(
            getattr(payload, "n_requirement_confirmed", None)
            if getattr(payload, "n_requirement_confirmed", None) is not None
            else ("apply_nitrogen" in planned or "apply nitrogen/urea" in planned)
        ),
        "P_REQUIREMENT_CONFIRMED": bool(
            getattr(payload, "p_requirement_confirmed", None)
            if getattr(payload, "p_requirement_confirmed", None) is not None
            else ("apply_phosphorus" in planned)
        ),
        "K_REQUIREMENT_CONFIRMED": bool(
            getattr(payload, "k_requirement_confirmed", None)
            if getattr(payload, "k_requirement_confirmed", None) is not None
            else ("apply_potassium" in planned)
        ),
        "IRRIGATION_REQUIRED": bool(
            getattr(payload, "irrigation_required", None)
            if getattr(payload, "irrigation_required", None) is not None
            else ("irrigate" in planned or "irrigate field" in planned)
        ),
        "WATERLOGGING_RISK": bool(
            getattr(payload, "waterlogging_risk", None)
            if getattr(payload, "waterlogging_risk", None) is not None
            else ("check_drainage" in planned)
        ),
        "ACIDITY_CONFIRMED": bool(
            getattr(payload, "acidity_confirmed", None)
            if getattr(payload, "acidity_confirmed", None) is not None
            else ("apply_lime" in planned)
        ),
        "ALKALINITY_CONFIRMED": bool(
            getattr(payload, "alkalinity_confirmed", None)
            if getattr(payload, "alkalinity_confirmed", None) is not None
            else ("correct_alkalinity" in planned)
        ),
        "DISEASE_CONFIRMED": disease_confirmed,
        "REGISTERED_TREATMENT_AVAILABLE": bool(
            getattr(payload, "registered_treatment_available", None)
            if getattr(payload, "registered_treatment_available", None) is not None
            else ("spray_pesticide" in planned or "apply_fungicide" in planned)
        ),
    }

    active_thresholds = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        active_thresholds.update(thresholds)

    evaluated = evaluate_rules(sensor_data, active_thresholds)
    return [
        TruthTableFlag(
            rule=f"{item['rule']}: {RULE_MESSAGES[item['rule']].split(':')[0]}"
            if item["rule"] in RULE_MESSAGES
            else item["rule"],
            status=item["status"],
            message=item["message"],
        )
        for item in evaluated
    ]


def generate_truth_table(
    sensor_data: Dict[str, Any], thresholds: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """Generates a full 2^n truth-table array across independent Boolean flags."""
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

    current_flags = [bool(sensor_data.get(k, False)) for k in flag_keys]
    truth_table_array = []

    for combo in itertools.product([False, True], repeat=len(flag_keys)):
        test_data = dict(sensor_data)
        for k, val in zip(flag_keys, combo):
            test_data[k] = val

        evaluation = evaluate_rules(test_data, thresholds)
        is_active_state = list(combo) == current_flags

        row: Dict[str, Any] = {
            "combination": {k: v for k, v in zip(flag_keys, combo)},
            "is_current_state": is_active_state,
        }
        for res in evaluation:
            row[res["rule"]] = res["status"]

        truth_table_array.append(row)

    return truth_table_array