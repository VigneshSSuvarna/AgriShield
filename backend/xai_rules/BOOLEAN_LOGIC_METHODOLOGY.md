# Mathematical Formulation of Boolean Logic

**Project:** AgriShield – Crop Health and Pest Expert System
**Module:** Explainable AI and Symbolic Reasoning
**Responsibility:** Member 2
**Phase:** Week 6

## 1. Introduction

AgriShield integrates machine learning with symbolic reasoning to provide interpretable agricultural decision support. The machine learning ensemble generates probabilistic crop recommendations, while the Boolean rule engine evaluates predefined agronomic conditions independently.

The symbolic reasoning module is implemented in `truth_table.py` and `counterfactual.py`.

## 2. Mathematical Notation

Let the agronomic input vector be:

X = (N, P, K, pH, T, H, M, D)

Where:

| Symbol | Description |
|---|---|
| N | Nitrogen |
| P | Phosphorus |
| K | Potassium |
| pH | Soil pH |
| T | Temperature |
| H | Humidity |
| M | Soil moisture |
| D | Water depletion fraction |

The rule engine uses nine Boolean confirmation variables.

| Variable | Meaning |
|---|---|
| B1 | Nitrogen requirement confirmed |
| B2 | Phosphorus requirement confirmed |
| B3 | Potassium requirement confirmed |
| B4 | Irrigation required |
| B5 | Waterlogging risk |
| B6 | Acidity confirmed |
| B7 | Alkalinity confirmed |
| B8 | Disease confirmed |
| B9 | Registered treatment available |

## 3. Logical Operators

| Operator | Meaning |
|---|---|
| ∧ | Logical AND |
| ∨ | Logical OR |
| ¬ | Logical NOT |
| ⟹ | Logical implication |
| ≥ | Greater than or equal to |
| ≤ | Less than or equal to |

The current rule implementation primarily uses conjunctions and numerical comparisons. Implication represents the relationship between a satisfied rule and its corresponding advisory message.

## 4. Mathematical Formulation of Agronomic Rules

| Rule | Boolean expression using default thresholds | Interpretation |
|---|---|---|
| R1 | (N < 20) ∧ B1 | Possible nitrogen shortage |
| R2 | (P < 20) ∧ B2 | Possible phosphorus shortage |
| R3 | (K < 20) ∧ B3 | Possible potassium shortage |
| R4 | (D ≥ 0.50) ∧ B4 | Irrigation condition |
| R5 | (M ≥ 70) ∧ B5 | Possible waterlogging |
| R6 | (pH < 5.5) ∧ B6 | Soil acidity condition |
| R7 | (pH > 7.0) ∧ B7 | Soil alkalinity condition |
| R8 | (T > 34) ∧ (M < 20) | Combined heat and water stress |
| R9 | (H > 80) ∧ (T ≥ 20) ∧ (T ≤ 30) | Weather-based disease risk |
| R10 | B8 ∧ B9 | Disease and treatment availability confirmed |

These values represent configurable software defaults rather than universally validated agronomic thresholds. Crop-specific and regional recommendations require independent verification.

## 5. Truth Table State Space

Let B = (B1, B2, ..., B9) represent the Boolean confirmation vector.

Each Boolean variable has two possible values: TRUE and FALSE.

For n Boolean variables, the total number of possible combinations is:

S = 2ⁿ

Since n = 9:

S = 2⁹ = 512

Therefore, the system generates 512 Boolean combinations while keeping numerical sensor readings and thresholds fixed.

Each combination is evaluated against all ten agronomic rules, resulting in 5,120 individual rule evaluations.

## 6. Three-Valued Rule Evaluation

The system extends classical Boolean evaluation by supporting an UNKNOWN state for missing or invalid inputs.

| P | Q | P ∧ Q |
|---|---|---|
| TRUE | TRUE | TRUE |
| TRUE | FALSE | FALSE |
| FALSE | TRUE | FALSE |
| FALSE | FALSE | FALSE |
| TRUE | UNKNOWN | UNKNOWN |
| UNKNOWN | TRUE | UNKNOWN |
| FALSE | UNKNOWN | FALSE |
| UNKNOWN | FALSE | FALSE |
| UNKNOWN | UNKNOWN | UNKNOWN |

The evaluation procedure is:

- FALSE if at least one required condition is false.
- UNKNOWN if no condition is false but at least one condition is missing or invalid.
- TRUE if every required condition is satisfied.

Missing information is not automatically treated as false.

## 7. Active State Identification

The active state represents the current Boolean confirmation vector supplied by the user.

A truth-table row is marked as active when every Boolean variable in that row matches the corresponding current input.

Exactly one active row exists when all nine confirmation variables are valid Boolean values.

If any confirmation variable is missing or invalid, no active row is marked.

Multiple agronomic rules may be satisfied within the same active row.

## 8. Mapping Rules to Diagnostic Outcomes

A satisfied rule activates its associated advisory message:

Ri = TRUE ⟹ Advisory i

A false rule indicates that its activation conditions are not satisfied.

An unknown rule indicates that additional information or verification is required.

A satisfied rule does not independently establish a disease diagnosis or authorize a chemical treatment.

## 9. Counterfactual Reasoning

For each rule Ri, let Ui represent the set of unsatisfied conditions and Mi represent the set of unknown conditions.

The required change count is:

Ci = |Ui|

The counterfactual module reports:

- Unsatisfied conditions.
- Missing or invalid conditions.
- Required condition count.
- Suggestions
