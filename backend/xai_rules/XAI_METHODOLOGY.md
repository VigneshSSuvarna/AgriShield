# AgriShield — Explainable AI Methodology

## 1. Introduction

AgriShield integrates Explainable Artificial Intelligence (XAI) with machine learning and symbolic Boolean logic to improve the transparency and interpretability of agricultural recommendations.

The explainability framework consists of:

- SHAP-based feature attribution.
- Global feature importance analysis.
- Symbolic Boolean rule verification.
- Truth table generation.
- Counterfactual remediation explanations.

## 2. Machine Learning Architecture

The crop recommendation system uses a soft-voting ensemble consisting of three machine learning algorithms:

- Random Forest
- XGBoost
- LightGBM

The ensemble combines the predicted class probabilities of these classifiers to generate crop recommendations.

The model supports 22 crop classes using seven agricultural input features.

## 3. Dataset and Experimental Configuration

| Parameter | Configuration |
|---|---|
| Dataset | Kaggle Crop Recommendation |
| Total crop records | 2,200 |
| Training records | 1,760 |
| Testing records | 440 |
| Training proportion | 80% |
| Testing proportion | 20% |
| Number of features | 7 |
| Number of crop classes | 22 |
| Random seed | 42 |
| Splitting method | Stratified random split |
| SHAP background samples | 30 |
| Explained test samples | 440 |
| SHAP algorithm | Exact SHAP |
| SHAP version | 0.54.1 |
| Matplotlib version | 3.11.2 |
| Graph resolution | 300 DPI |
| Execution time | 1,327.4 seconds |

The background samples were selected from the training partition. Global explanations were generated for all records in the held-out testing partition.

The trained preprocessing pipeline was retained during probability prediction.

## 4. SHAP Methodology

SHAP stands for SHapley Additive exPlanations.

SHAP is based on cooperative game theory and assigns an attribution value to each input feature according to its contribution to a model output.

For an input sample x and crop class c:

    f_c(x) = φ₀,c + Σ φᵢ,c

Where:

- f_c(x) represents the predicted probability of crop class c.
- φ₀,c represents the baseline model output.
- φᵢ,c represents the SHAP contribution of feature i.

The model contains seven input features. Exact SHAP considers the feature coalition space containing 2⁷ = 128 possible subsets.

Positive SHAP values increase the selected class probability relative to the baseline, while negative values decrease it.

## 5. Global Feature Importance

Global feature importance is calculated using the mean absolute SHAP value across all 440 test samples and 22 crop classes.

For feature j:

    I_j = (1 / (440 × 22)) × Σₛ Σ꜀ |φₛ,ⱼ,꜀|

Absolute values are used to measure attribution magnitude without cancellation between positive and negative contributions.

### Experimental Results

| Rank | Feature | Mean Absolute SHAP |
|---|---|---:|
| 1 | Humidity | 0.032613 |
| 2 | Rainfall | 0.028856 |
| 3 | Phosphorus | 0.025427 |
| 4 | Potassium | 0.021569 |
| 5 | Nitrogen | 0.019217 |
| 6 | Temperature | 0.006672 |
| 7 | Soil pH | 0.004357 |

Humidity demonstrated the highest average attribution, followed by rainfall and phosphorus.

Temperature and soil pH exhibited comparatively lower average attribution magnitudes within the evaluated model and dataset.

These results describe model behaviour rather than causal relationships or universal agronomic importance.

## 6. Global SHAP Bar Plot

![Global SHAP Feature Importance](plots/shap_summary_bar.png)

**Figure 1:** Multiclass global SHAP feature importance across 440 held-out samples and 22 crop classes.

Each coloured segment represents the mean absolute SHAP attribution for a particular crop class.

The total stacked bar length is the sum of the class-wise mean absolute attributions. The numerical feature ranking in the JSON report divides this sum by the number of classes.

The visualization identifies humidity, rainfall and phosphorus as the dominant model features.

## 7. SHAP Beeswarm Plot

![SHAP Beeswarm Plot](plots/shap_summary_beeswarm.png)

**Figure 2:** Distribution of signed SHAP contributions to the predicted crop class for each test sample.

Each point represents an individual sample's feature attribution.

- Pink indicates relatively high feature values.
- Blue indicates relatively low feature values.
- Positive horizontal positions indicate positive contributions.
- Negative horizontal positions indicate negative contributions.

Humidity and rainfall exhibit comparatively broad attribution distributions.

The plot combines attributions to different predicted crop classes. Consequently, its direction must not be interpreted as a universal relationship for a single crop.

## 8. Mathematical Verification

SHAP additivity was verified by reconstructing the model probability using the baseline and individual feature contributions.

The maximum absolute reconstruction error was:

    1.2212453270876722 × 10⁻¹⁵

The acceptance tolerance was:

    1 × 10⁻⁵

The observed reconstruction error was below the specified tolerance.

This confirms numerical consistency between the model output and the calculated SHAP attributions. It does not independently establish prediction accuracy or agronomic correctness.

## 9. Symbolic Boolean Logic Integration

AgriShield implements ten agronomic rules using symbolic logic.

The rule engine evaluates sensor thresholds and confirmation predicates using logical conjunction, disjunction, negation and implication.

Nine Boolean confirmation predicates produce a state space containing:

    2⁹ = 512 possible combinations

The rule engine supports three evaluation outcomes:

- TRUE: All required conditions are satisfied.
- FALSE: At least one required condition is not satisfied.
- UNKNOWN: Required information is missing or invalid, with no confirmed false condition.

Detailed mathematical formulations are provided in BOOLEAN_LOGIC_METHODOLOGY.md.

## 10. Rule-Based and Machine Learning Alignment

The machine learning component produces probabilistic crop recommendations.

The symbolic rule engine independently evaluates agronomic conditions and provides deterministic advisory flags.

SHAP explains the contribution of model features, while symbolic logic explains whether specified agricultural conditions are satisfied.

The rule engine does not automatically override model probabilities.

A positive crop prediction does not independently confirm a disease, fertilizer requirement or treatment authorization.

## 11. Counterfactual Explanations

Counterfactual remediation identifies unmet or unknown predicates associated with individual rules.

The system reports:

- Unmet conditions.
- Unknown conditions.
- Number of confirmed unmet conditions.
- Suggested verification or remediation steps.

These explanations improve transparency by showing why a rule was not satisfied.

They are not guaranteed causal interventions or automatically optimized agricultural treatments.

## 12. Reproducibility

The experiment uses a fixed random seed of 42, stratified data splitting and 30 training background samples.

The dataset SHA-256 checksum is:

    0f8e060038f465a12936b95403d325603580cadc2129748bf40c1c0e02053f78

The generated JSON report records the background and explanation sample indices, feature rankings, software versions, execution time and maximum additivity error.

The experiment can be reproduced from the repository root using:

    python -m backend.xai_rules.global_shap_analysis --samples 440

Generated artifacts:

- plots/shap_summary_bar.png
- plots/shap_summary_beeswarm.png
- plots/global_shap_report.json

## 13. Limitations

- SHAP explanations depend on the trained model and selected background distribution.
- The background contains 30 training samples rather than the entire training dataset.
- Feature attribution does not establish causation.
- The beeswarm plot combines different predicted crop classes.
- Global importance can conceal class-specific behaviour.
- The evaluation is limited to the available crop recommendation dataset.
- The analysis does not establish performance under real-world agricultural conditions.
- Agronomic rules require appropriate domain validation before practical application.

## 14. Conclusion

The implemented XAI framework improves the transparency of AgriShield's crop recommendation system by combining global SHAP feature attribution with symbolic rule explanations.

The experiment successfully explained all 440 held-out crop samples. Humidity, rainfall and phosphorus were identified as the three most influential features.

The maximum SHAP reconstruction error was approximately 1.22 × 10⁻¹⁵, demonstrating numerical consistency.

The combination of probabilistic predictions, feature attribution and deterministic advisory rules provides an interpretable framework for agricultural decision support.

## 15. References

1. Lundberg, S. M., and Lee, S. I. (2017). A Unified Approach to Interpreting Model Predictions. Advances in Neural Information Processing Systems.
2. SHAP Documentation: https://shap.readthedocs.io/
3. Scikit-learn Documentation: https://scikit-learn.org/
4. AgriShield ensemble training implementation and generated artifact manifest.
