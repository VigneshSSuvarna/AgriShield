
import { diseases } from '../data/diseases'

const CONFIDENCE_REVIEW_THRESHOLD = 70

export function evaluateImageRules(prediction, heatmap) {
  const modelLabel = prediction?.prediction

  const disease = diseases.find(
    (item) => item.modelLabel === modelLabel
  )

  const confidence = Number(prediction?.confidence)

  const validConfidence =
    prediction?.confidence !== null &&
    prediction?.confidence !== undefined &&
    prediction?.confidence !== '' &&
    Number.isFinite(confidence) &&
    confidence >= 0 &&
    confidence <= 100

  const heatmapAvailable =
    Array.isArray(heatmap) &&
    heatmap.length > 0 &&
    Array.isArray(heatmap[0]) &&
    heatmap[0].length > 0

  const knownClass = Boolean(disease)
  const healthyClass = disease?.healthy === true
  const diseasedClass = disease?.healthy === false

  const lowConfidence =
    validConfidence &&
    confidence < CONFIDENCE_REVIEW_THRESHOLD

  const recommendationsAvailable =
    Array.isArray(disease?.management) &&
    disease.management.length > 0

  const rules = [
    {
      id: 'R1',
      condition: 'Prediction matches a supported class',
      triggered: knownClass,
      decision: 'Retrieve crop and disease information.',
    },
    {
      id: 'R2',
      condition: 'Predicted class is healthy',
      triggered: healthyClass,
      decision: 'Provide routine crop monitoring advice.',
    },
    {
      id: 'R3',
      condition: 'Predicted class is diseased',
      triggered: diseasedClass,
      decision: 'Provide disease-specific management guidance.',
    },
    {
      id: 'R4',
      condition: 'Confidence is below 70%',
      triggered: lowConfidence,
      decision: 'Recommend manual verification of the result.',
    },
    {
      id: 'R5',
      condition: 'Prediction class is unsupported',
      triggered: !knownClass,
      decision: 'Flag the result as unsupported.',
    },
    {
      id: 'R6',
      condition: 'Grad-CAM heatmap is available',
      triggered: heatmapAvailable,
      decision: 'Display the available image explanation.',
    },
    {
      id: 'R7',
      condition: 'Management recommendations are available',
      triggered: recommendationsAvailable,
      decision: 'Display the stored crop management advice.',
    },
  ]

  return {
    rules,
    disease,
    confidence: validConfidence ? confidence : null,
  }
}

export function getImageRulesMarkdown(prediction, heatmap) {
  const { rules } = evaluateImageRules(prediction, heatmap)

  const rows = rules.map((rule) => {
    const result = rule.triggered ? 'TRUE' : 'FALSE'
    const action = rule.triggered
      ? rule.decision
      : 'Not triggered'

    return `| ${rule.id} | ${result} | ${action} |`
  })

  return [
    '## Rule-Based Reasoning',
    '',
    '| Rule | Condition Result | Decision |',
    '| --- | --- | --- |',
    ...rows,
    '',
    'These rules evaluate the CNN output. They do not independently verify the accuracy of the disease prediction.',
  ].join('\n')
}
