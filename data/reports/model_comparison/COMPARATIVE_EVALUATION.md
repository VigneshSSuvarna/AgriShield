# Results and Comparative Evaluation

## Evaluation Protocol

The existing tuned model artifacts were evaluated without refitting. For each task, the processed source data was split using the repository's fixed stratified 80/20 split (random seed 42). The saved preprocessing pipeline transformed the same untouched test rows for Random Forest, XGBoost, LightGBM, and the soft-voting classifier. Test predictions and confusion matrices are checked against the saved training evaluation to verify that the split and artifacts match.

Accuracy is reported once per model. Precision, recall, and F1 are reported as macro and support-weighted averages, with per-class precision, recall, F1, support, and one-vs-rest ROC-AUC. Overall ROC-AUC uses multiclass one-vs-rest macro and weighted averages; micro-average ROC curves are plotted.

## Comparative Results

## Crop Recommendation

Source: Kaggle crop recommendation. The benchmark used 1,760 training rows and 440 held-out test rows across 22 classes. Every classifier was evaluated on the same stratified split (random seed 42); no test row was used for fitting.

### Overall Test Metrics

| Model | Accuracy | Macro P | Macro R | Macro F1 | Weighted F1 | Macro OVR AUC | Weighted OVR AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Random Forest | 99.32% | 99.35% | 99.32% | 99.32% | 99.32% | 100.00% | 100.00% |
| XGBoost | 99.55% | 99.59% | 99.55% | 99.55% | 99.55% | 100.00% | 100.00% |
| LightGBM | 98.64% | 98.71% | 98.64% | 98.63% | 98.63% | 100.00% | 100.00% |
| Soft-Voting Ensemble | 99.55% | 99.57% | 99.55% | 99.55% | 99.55% | 100.00% | 100.00% |

The soft-voting model trailed XGBoost on macro F1 by 0.01 percentage points. Soft voting averages the base class-probability estimates, which can reduce dependence on any one classifier when their errors differ. Here, it corrected 6 cases missed by at least one base learner, while it missed 1 case correctly classified by at least one base learner. Those paired counts describe complementarity, not a guarantee of ensemble superiority. It also matched the best base model on macro OVR AUC; ROC-AUC measures class ranking across thresholds, while F1 reflects the final argmax class decisions.

### Per-Class F1

| Class | RF | XGBoost | LightGBM | Soft voting | Ensemble OVR AUC | Support |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| apple | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| banana | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| blackgram | 97.44% | 100.00% | 97.56% | 100.00% | 100.00% | 20 |
| chickpea | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| coconut | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| coffee | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| cotton | 100.00% | 100.00% | 97.56% | 100.00% | 100.00% | 20 |
| grapes | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| jute | 97.56% | 100.00% | 95.00% | 97.56% | 100.00% | 20 |
| kidneybeans | 100.00% | 100.00% | 97.56% | 100.00% | 100.00% | 20 |
| lentil | 97.44% | 97.44% | 94.74% | 97.44% | 100.00% | 20 |
| maize | 97.56% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| mango | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| mothbeans | 97.56% | 95.24% | 95.24% | 97.56% | 100.00% | 20 |
| mungbean | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| muskmelon | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| orange | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| papaya | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| pigeonpeas | 100.00% | 97.44% | 94.74% | 100.00% | 100.00% | 20 |
| pomegranate | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |
| rice | 97.44% | 100.00% | 97.44% | 97.44% | 100.00% | 20 |
| watermelon | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 20 |

![Grouped test metrics](crop_recommendation/metric_comparison.png)
![Micro-average ROC curves](crop_recommendation/roc_curves.png)
![Confusion matrices](crop_recommendation/confusion_matrices.png)

### Error Analysis
The most frequent ensemble confusions were lentil as mothbeans (1); rice as jute (1).
- Test row 838: actual lentil, predicted mothbeans at 72.3% confidence (top-two margin 47.6%); leading features: nitrogen_mgkg=31, phosphorus_mgkg=58, potassium_mgkg=15, temperature_c=28.3189.
- Test row 42: actual rice, predicted jute at 50.5% confidence (top-two margin 1.8%); leading features: nitrogen_mgkg=83, phosphorus_mgkg=60, potassium_mgkg=36, temperature_c=25.597.
The edge-case CSV ranks ensemble errors by predicted confidence. High-confidence mistakes merit particular review because the model does not express uncertainty through its top-class score in those cases.

Files: `overall_metrics.csv`, `per_class_metrics.csv`, `test_predictions.csv`, `misclassified_edge_cases.csv`, four `confusion_matrix_*.csv` files, and `benchmark_results.json`.
## Pest Prediction

Source: Kaggle rice pest and diseases. The benchmark used 15,523 training rows and 3,881 held-out test rows across 11 classes. Every classifier was evaluated on the same stratified split (random seed 42); no test row was used for fitting.

### Overall Test Metrics

| Model | Accuracy | Macro P | Macro R | Macro F1 | Weighted F1 | Macro OVR AUC | Weighted OVR AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Random Forest | 34.17% | 30.12% | 38.83% | 30.33% | 34.41% | 83.97% | 81.03% |
| XGBoost | 35.76% | 32.37% | 41.16% | 32.48% | 36.07% | 84.15% | 81.17% |
| LightGBM | 37.03% | 34.91% | 43.72% | 33.79% | 37.20% | 84.35% | 81.52% |
| Soft-Voting Ensemble | 35.76% | 32.52% | 41.66% | 32.20% | 36.02% | 84.71% | 81.83% |

The soft-voting model trailed LightGBM on macro F1 by 1.59 percentage points. Soft voting averages the base class-probability estimates, which can reduce dependence on any one classifier when their errors differ. Here, it corrected 334 cases missed by at least one base learner, while it missed 343 cases correctly classified by at least one base learner. Those paired counts describe complementarity, not a guarantee of ensemble superiority. It also exceeded the best base model's macro OVR AUC by 0.35 percentage points; ROC-AUC measures class ranking across thresholds, while F1 reflects the final argmax class decisions.

### Per-Class F1

| Class | RF | XGBoost | LightGBM | Soft voting | Ensemble OVR AUC | Support |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Brownplanthopper | 20.03% | 20.65% | 24.41% | 21.13% | 77.36% | 392 |
| Caseworm | 28.32% | 29.47% | 31.06% | 30.01% | 88.96% | 187 |
| Gallmidge | 38.49% | 41.29% | 43.21% | 39.92% | 79.65% | 603 |
| Greenleafhopper | 9.89% | 17.07% | 16.72% | 15.04% | 72.99% | 457 |
| LeafBlast | 63.90% | 65.58% | 66.81% | 65.67% | 96.30% | 418 |
| LeafFolder | 21.96% | 23.44% | 26.63% | 25.26% | 81.38% | 343 |
| Miridbug | 24.90% | 22.31% | 28.99% | 23.44% | 83.40% | 229 |
| NeckBlast | 32.94% | 40.72% | 35.96% | 37.71% | 97.95% | 41 |
| Whitebackedplanthopper | 11.35% | 17.79% | 18.99% | 14.33% | 80.42% | 250 |
| Yellowstemborer | 52.83% | 51.20% | 49.12% | 52.59% | 79.62% | 867 |
| ZigZagleafhopper | 28.99% | 27.77% | 29.81% | 29.05% | 93.72% | 94 |

![Grouped test metrics](pest_prediction/metric_comparison.png)
![Micro-average ROC curves](pest_prediction/roc_curves.png)
![Confusion matrices](pest_prediction/confusion_matrices.png)

### Error Analysis
The most frequent ensemble confusions were LeafFolder as Caseworm (109); Gallmidge as Caseworm (95); Yellowstemborer as LeafBlast (79); Yellowstemborer as LeafFolder (76); Yellowstemborer as ZigZagleafhopper (68).
- Test row 11528: actual LeafBlast, predicted NeckBlast at 91.8% confidence (top-two margin 88.2%); leading features: temperature_c=8.95, humidity_pct=69.95, rainfall_mm=116.9, pest_value=0.
- Test row 11532: actual LeafBlast, predicted NeckBlast at 91.7% confidence (top-two margin 86.7%); leading features: temperature_c=15, humidity_pct=47.55, rainfall_mm=15.2, pest_value=0.
- Test row 11492: actual LeafBlast, predicted NeckBlast at 90.9% confidence (top-two margin 86.1%); leading features: temperature_c=25.3, humidity_pct=30.65, rainfall_mm=0.1, pest_value=0.
The edge-case CSV ranks ensemble errors by predicted confidence. High-confidence mistakes merit particular review because the model does not express uncertainty through its top-class score in those cases.

Files: `overall_metrics.csv`, `per_class_metrics.csv`, `test_predictions.csv`, `misclassified_edge_cases.csv`, four `confusion_matrix_*.csv` files, and `benchmark_results.json`.

## Interpretation and Limitations

Soft voting is a probability-averaging strategy, not an intrinsically superior classifier. Its benefit depends on base-model diversity and probability quality: it can recover examples missed by one learner, but can also dilute a stronger learner when their errors or confidence estimates are poorly aligned. The task-specific metrics above should guide model selection rather than assuming the ensemble wins for every target.

These results estimate performance on held-out rows from the same processed sources used for training. They do not establish generalization to new regions, seasons, sensor hardware, or field-collected observations. External validation and confidence intervals are recommended before making deployment or publication claims.

All figures are saved at 300 DPI. The CSV and JSON files preserve full precision for downstream reporting.
