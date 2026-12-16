import itertools
import math
from typing import Any, Dict, Iterable, List, Optional

from backend.schemas import TruthTableFlag
from backend.xai_rules.counterfactual import RULE_CONDITIONS, explain_rule

TRUE = "TRUE"
FALSE = "FALSE"
UNKNOWN = "UNKNOWN"
THREE_VALUED_STATES = frozenset({TRUE, FALSE, UNKNOWN})

BOOLEAN_FLAG_KEYS: List[str] = [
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


def to_three_valued(value: Any) -> str:
    """Strictly map Python booleans or symbolic literals to TRUE/FALSE/UNKNOWN.

    Never uses Python truthiness so UNKNOWN or arbitrary non-boolean values
    cannot silently coerce to True or False.
    """
    if value is True or value == TRUE:
        return TRUE
    if value is False or value == FALSE:
        return FALSE
    return UNKNOWN


def logic_and(left: Any, right: Any) -> str:
    """Three-valued Kleene conjunction (AND)."""
    p = to_three_valued(left)
    q = to_three_valued(right)
    if p == FALSE or q == FALSE:
        return FALSE
    if p == TRUE and q == TRUE:
        return TRUE
    return UNKNOWN


def logic_or(left: Any, right: Any) -> str:
    """Three-valued Kleene disjunction (OR)."""
    p = to_three_valued(left)
    q = to_three_valued(right)
    if p == TRUE or q == TRUE:
        return TRUE
    if p == FALSE and q == FALSE:
        return FALSE
    return UNKNOWN


def logic_not(value: Any) -> str:
    """Three-valued Kleene negation (NOT)."""
    p = to_three_valued(value)
    if p == TRUE:
        return FALSE
    if p == FALSE:
        return TRUE
    return UNKNOWN


def logic_all(values: Iterable[Any]) -> str:
    """Three-valued conjunction across an arbitrary sequence of operands."""
    acc = TRUE
    for val in values:
        acc = logic_and(acc, val)
        if acc == FALSE:
            return FALSE
    return acc


def logic_any(values: Iterable[Any]) -> str:
    """Three-valued disjunction across an arbitrary sequence of operands."""
    acc = FALSE
    for val in values:
        acc = logic_or(acc, val)
        if acc == TRUE:
            return TRUE
    return acc


def _number(data: Dict[str, Any], key: str) -> float:
    """Return a finite numeric input, or raise ValueError if missing/invalid."""
    value = data.get(key)
    if value is None or isinstance(value, bool):
        raise ValueError(f"Missing or invalid numeric value: {key}")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Missing or invalid numeric value: {key}") from exc
    if not math.isfinite(num):
        raise ValueError(f"Non-finite numeric value: {key}")
    return num


def _flag(data: Dict[str, Any], key: str) -> bool:
    """Return a strict Boolean input, or raise ValueError if missing/invalid."""
    value = data.get(key)
    if not isinstance(value, bool):
        raise ValueError(f"Missing or invalid Boolean value: {key}")
    return value


def _eval_numeric_comparison(
    data: Dict[str, Any],
    thresholds: Dict[str, Any],
    data_key: str,
    op_name: str,
    threshold_key: str,
) -> str:
    try:
        lhs = _number(data, data_key)
        rhs = _number(thresholds, threshold_key)
    except ValueError:
        return UNKNOWN
    if op_name == "<":
        return TRUE if lhs < rhs else FALSE
    if op_name == ">":
        return TRUE if lhs > rhs else FALSE
    if op_name == ">=":
        return TRUE if lhs >= rhs else FALSE
    if op_name == "<=":
        return TRUE if lhs <= rhs else FALSE
    raise ValueError(f"Unsupported operator: {op_name}")


def _eval_flag_condition(data: Dict[str, Any], key: str) -> str:
    try:
        return TRUE if _flag(data, key) else FALSE
    except ValueError:
        return UNKNOWN


def _evaluate_one(
    rule_name: str, data: Dict[str, Any], thresholds: Dict[str, Any]
) -> str:
    """Evaluate one named rule (R1-R10) using three-valued Boolean logic."""
    if rule_name not in RULE_CONDITIONS:
        raise KeyError(f"Unknown rule: {rule_name}")

    outcomes: List[str] = []
    for feature, operation, target in RULE_CONDITIONS[rule_name]:
        if operation == "flag":
            outcomes.append(_eval_flag_condition(data, feature))
        else:
            outcomes.append(
                _eval_numeric_comparison(data, thresholds, feature, operation, target)
            )
    return logic_all(outcomes)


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


def _build_rule_explanation(
    rule_name: str, status: str, explanation: Dict[str, Any]
) -> str:
    if status == TRUE:
        return f"{rule_name} is TRUE because all required conditions are satisfied. {RULE_MESSAGES[rule_name]}"

    if status == FALSE:
        unmet = explanation.get("unmet_conditions", [])
        reasons = "; ".join(
            item.get("message", item.get("feature", "unmet condition"))
            for item in unmet
        )
        return (
            f"{rule_name} is FALSE because at least one required condition is not met"
            + (f" ({reasons})." if reasons else ".")
        )

    unknown = explanation.get("unknown_conditions", [])
    missing_names = ", ".join(item.get("feature", "input") for item in unknown)
    return (
        f"{rule_name} is UNKNOWN because required evidence is missing or unconfirmed"
        + (f" ({missing_names})." if missing_names else ".")
    )


def evaluate_rule(
    rule_name: str,
    sensor_data: Dict[str, Any],
    thresholds: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate a single rule (R1-R10) and return structured status + explanation."""
    if rule_name not in RULE_CONDITIONS:
        raise ValueError(f"Unknown rule: {rule_name}")

    active_thresholds = dict(DEFAULT_THRESHOLDS) if thresholds is None else thresholds
    explanation = explain_rule(rule_name, sensor_data, active_thresholds)
    status = _evaluate_one(rule_name, sensor_data, active_thresholds)

    # Keep condition dictionary keyed clearly while preserving condition list metadata
    conditions_map: Dict[str, Dict[str, Any]] = {}
    for cond in explanation.get("conditions", []):
        key = cond.get("feature", "condition")
        if key in conditions_map:
            op = cond.get("operator", "")
            key = f"{key}_{op}" if op else f"{key}_{len(conditions_map)}"
        conditions_map[key] = dict(cond)

    if status == TRUE:
        message = RULE_MESSAGES[rule_name]
    elif status == FALSE:
        message = "Rule condition not met."
    else:
        message = "Required input or threshold is missing/invalid."

    return {
        "rule": rule_name,
        "status": status,
        "message": message,
        "explanation": _build_rule_explanation(rule_name, status, explanation),
        "conditions": conditions_map,
        "unmet_conditions": explanation.get("unmet_conditions", []),
        "unknown_conditions": explanation.get("unknown_conditions", []),
        "required_changes": int(explanation.get("required_changes", 0)),
        "suggestions": list(explanation.get("suggestions", [])),
    }


def evaluate_rules(
    sensor_data: Dict[str, Any],
    thresholds: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Evaluate R1-R10 with counterfactual remediation (existing list contract)."""
    results = []
    for rule_name in [f"R{i}" for i in range(1, 11)]:
        detail = evaluate_rule(rule_name, sensor_data, thresholds)
        results.append(
            {
                "rule": detail["rule"],
                "status": detail["status"],
                "message": detail["message"],
                "remediation": {
                    "required_changes": detail["required_changes"],
                    "unmet_conditions": detail["unmet_conditions"],
                    "unknown_conditions": detail["unknown_conditions"],
                    "suggestions": detail["suggestions"],
                },
            }
        )
    return results


def evaluate_all_rules(
    sensor_data: Dict[str, Any],
    thresholds: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate R1-R10 for a single diagnosis and classify active/blocked/UNKNOWN rules."""
    active_thresholds = dict(DEFAULT_THRESHOLDS)
    if thresholds is not None:
        active_thresholds = thresholds

    active_rules: List[str] = []
    blocked_rules: List[str] = []
    unknown_rules: List[str] = []
    rule_details: Dict[str, Dict[str, Any]] = {}

    for rule_name in [f"R{i}" for i in range(1, 11)]:
        detail = evaluate_rule(rule_name, sensor_data, active_thresholds)
        status = detail["status"]
        if status == TRUE:
            active_rules.append(rule_name)
        elif status == FALSE:
            blocked_rules.append(rule_name)
        else:
            unknown_rules.append(rule_name)

        rule_details[rule_name] = {
            "status": status,
            "conditions": detail["conditions"],
            "explanation": detail["explanation"],
            "message": detail["message"],
            "unmet_conditions": detail["unmet_conditions"],
            "unknown_conditions": detail["unknown_conditions"],
            "required_changes": detail["required_changes"],
            "suggestions": detail["suggestions"],
        }

    return {
        "active_rules": active_rules,
        "blocked_rules": blocked_rules,
        "unknown_rules": unknown_rules,
        "rule_details": rule_details,
        "summary": {
            "total_rules": len(rule_details),
            "active_count": len(active_rules),
            "blocked_count": len(blocked_rules),
            "unknown_count": len(unknown_rules),
        },
    }


def identify_active_rules(evaluation: Any) -> List[str]:
    if isinstance(evaluation, dict) and "active_rules" in evaluation:
        return list(evaluation["active_rules"])
    return [item["rule"] for item in evaluation if item.get("status") == TRUE]


def identify_blocked_rules(evaluation: Any) -> List[str]:
    if isinstance(evaluation, dict) and "blocked_rules" in evaluation:
        return list(evaluation["blocked_rules"])
    return [item["rule"] for item in evaluation if item.get("status") == FALSE]


def identify_unknown_rules(evaluation: Any) -> List[str]:
    if isinstance(evaluation, dict) and "unknown_rules" in evaluation:
        return list(evaluation["unknown_rules"])
    return [item["rule"] for item in evaluation if item.get("status") == UNKNOWN]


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
        "water_depletion": getattr(payload, "water_depletion", None),
        "N_REQUIREMENT_CONFIRMED": getattr(payload, "n_requirement_confirmed", None),
        "P_REQUIREMENT_CONFIRMED": getattr(payload, "p_requirement_confirmed", None),
        "K_REQUIREMENT_CONFIRMED": getattr(payload, "k_requirement_confirmed", None),
        "IRRIGATION_REQUIRED": getattr(payload, "irrigation_required", None),
        "WATERLOGGING_RISK": getattr(payload, "waterlogging_risk", None),
        "ACIDITY_CONFIRMED": getattr(payload, "acidity_confirmed", None),
        "ALKALINITY_CONFIRMED": getattr(payload, "alkalinity_confirmed", None),
        "DISEASE_CONFIRMED": getattr(payload, "disease_confirmed", None),
        "REGISTERED_TREATMENT_AVAILABLE": getattr(
            payload, "registered_treatment_available", None
        ),
    }

    active_thresholds = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        active_thresholds.update(thresholds)

    evaluated = evaluate_rules(sensor_data, active_thresholds)
    return [
        TruthTableFlag(
            rule=(f"{item['rule']}: {RULE_MESSAGES[item['rule']].split(':')[0]}"),
            status=item["status"],
            message=item["message"],
            remediation=item["remediation"],
        )
        for item in evaluated
    ]


def generate_truth_table(
    sensor_data: Dict[str, Any],
    thresholds: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Generate all 2^9 = 512 Boolean combinations across confirmation flags."""
    active_thresholds = dict(DEFAULT_THRESHOLDS) if thresholds is None else thresholds
    current_flags = [sensor_data.get(k) for k in BOOLEAN_FLAG_KEYS]
    has_complete_state = all(isinstance(value, bool) for value in current_flags)

    truth_table_array = []
    for combo in itertools.product([False, True], repeat=len(BOOLEAN_FLAG_KEYS)):
        test_data = dict(sensor_data)
        for k, val in zip(BOOLEAN_FLAG_KEYS, combo):
            test_data[k] = val

        evaluation = evaluate_rules(test_data, active_thresholds)
        is_active_state = has_complete_state and list(combo) == current_flags

        row: Dict[str, Any] = {
            "combination": {k: v for k, v in zip(BOOLEAN_FLAG_KEYS, combo)},
            "is_current_state": is_active_state,
        }
        for res in evaluation:
            row[res["rule"]] = res["status"]

        truth_table_array.append(row)

    return truth_table_array
