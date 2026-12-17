import { useEffect, useRef, useState } from 'react'
import { diseases } from '../data/diseases'
import {
  agronomicDisclaimer,
  getMarketProducts,
} from '../data/marketProducts'
import TruthTableCard from '../components/TruthTableCard'
import MarkdownReport from '../components/MarkdownReport'
import RetailLocatorCard from '../components/RetailLocatorCard'
import ActionGuidanceCard from '../components/ActionGuidanceCard'
import GradCAMCard from '../components/GradCAMCard'
import CounterfactualCard from '../components/CounterfactualCard'

function formatClassLabel(rawLabel) {
  const matched = diseases.find((item) => item.modelLabel === rawLabel)
  if (matched) {
    return `${matched.crop} - ${matched.name}`
  }
  return String(rawLabel || '').replaceAll('___', ' - ').replaceAll('_', ' ')
}

function Results({
  image,
  setPage,
  prediction = null,
  isDemo = !prediction,
}) {
  const imageRef = useRef(null)
  const [generatedAt] = useState(() => new Date().toISOString())

  // Display the uploaded leaf photograph
  useEffect(() => {
    if (!image || !imageRef.current) return

    const imageUrl = URL.createObjectURL(image)
    imageRef.current.src = imageUrl

    return () => {
      URL.revokeObjectURL(imageUrl)
    }
  }, [image])

  // Mock result for frontend demonstration
  const demoPrediction = {
    prediction: 'Tomato___Late_blight',
    confidence: 94,
  }

  const result = isDemo
    ? demoPrediction
    : prediction || {}
  const scanTimestamp =
    result.scan_timestamp || result.created_at || generatedAt

  const isUnsupported = Boolean(
    !isDemo && result.classification_status === 'unsupported'
  )

  const isLowConfidence = Boolean(
    !isDemo &&
      !isUnsupported &&
      (result.is_low_confidence || result.classification_status === 'uncertain')
  )

  // Match prediction to the disease library
  const disease = diseases.find(
    (item) => item.modelLabel === result.prediction
  )

  const cropName = isUnsupported
    ? 'Not supported'
    : result.crop || disease?.crop || 'Unknown Crop'

  const diseaseName =
    disease?.name ||
    result.prediction ||
    'Unknown Condition'

  const status = isUnsupported
    ? 'Unsupported'
    : isLowConfidence
      ? 'Uncertain'
      : result.classification_status === 'healthy'
        ? 'Healthy'
        : result.classification_status === 'diseased'
          ? 'Diseased'
          : disease
            ? disease.healthy
              ? 'Healthy'
              : 'Diseased'
            : 'Unconfirmed'

  // Convert model confidence to a percentage
  const rawConfidence =
    result.confidence != null
      ? Number(result.confidence)
      : NaN

  const confidence = Number.isFinite(rawConfidence)
    ? Math.max(
        0,
        Math.min(
          100,
          rawConfidence <= 1
            ? rawConfidence * 100
            : rawConfidence
        )
      )
    : null

  // Top-3 probabilities from real backend response
  const topProbabilities =
    !isDemo &&
    !isUnsupported &&
    !isLowConfidence &&
    result.probabilities &&
    typeof result.probabilities === 'object'
      ? Object.entries(result.probabilities)
          .map(([label, prob]) => [label, Number(prob)])
          .filter(([, prob]) => Number.isFinite(prob))
          .sort((a, b) => b[1] - a[1])
          .slice(0, 3)
      : []

  // Symptoms
  const symptoms = Array.isArray(result.symptoms)
    ? result.symptoms
    : disease?.symptoms || []

  // Disease cause
  const cause =
    result.cause ||
    disease?.cause ||
    'Information not available'

  // Management recommendations
  const recommendations = Array.isArray(
    result.recommendations
  )
    ? result.recommendations
    : disease?.management || []

  // Actual backend verification, if supplied
  const verification = isDemo
    ? 'Not performed - demonstration'
    : result.verification_status ||
      result.logic_status ||
      result.verification ||
      (Array.isArray(result.truth_table_flags) && result.truth_table_flags.length > 0
        ? 'Evaluated from submitted field sensor readings'
        : '')

  // Optional backend logic flags (only present when sensors were submitted)
  const logicFlags =
    !isDemo && Array.isArray(result.truth_table_flags)
      ? result.truth_table_flags
      : []

  // Optional SHAP drivers (only present when sensors were submitted and SHAP succeeded)
  const shapDrivers =
    !isDemo &&
    result.shap_available &&
    Array.isArray(result.shap_drivers)
      ? result.shap_drivers
      : []

  // Format information as Markdown (used only for demo mode)
  const symptomsMarkdown =
    symptoms.length > 0
      ? symptoms.map((item) => `- ${item}`).join('\n')
      : 'No symptom information available.'

  const recommendationsMarkdown =
    recommendations.length > 0
      ? recommendations
          .map((item) => `- ${item}`)
          .join('\n')
      : 'No recommendations available.'

  const confidenceText =
    confidence !== null
      ? `${confidence.toFixed(2)}%`
      : 'Not available'

  const generatedMarkdown = `
## Diagnosis Summary

**Crop:** ${cropName}

**Detected Condition:** ${diseaseName}

**Status:** ${status}

## Prediction Metrics

| Metric | Value |
| --- | --- |
| Crop | ${cropName} |
| Predicted Class | ${diseaseName} |
| Health Status | ${status} |
| Confidence Score | ${confidenceText} |

## Common Symptoms

${symptomsMarkdown}

## Cause / Condition

${cause}

## Management Recommendations

${recommendationsMarkdown}

## Logic Verification

${verification}
`

  // Only show MarkdownReport in demo mode or when backend returned markdown_metrics
  const backendMarkdown =
    typeof result.markdown_metrics === 'string' && result.markdown_metrics.trim()
      ? result.markdown_metrics
      : typeof result.markdown_report === 'string' && result.markdown_report.trim()
        ? result.markdown_report
        : ''

  const markdown = isDemo
    ? generatedMarkdown
    : (backendMarkdown || generatedMarkdown)
  const reportMetadata = {
    scanTimestamp,
    crop: cropName,
    inputSummary: image?.name
      ? `Leaf image: ${image.name}${result.sensor_analysis_available ? ' with sensor readings' : ''}`
      : result.input_summary || 'Sensor diagnosis',
    confidence: confidenceText,
    status,
  }

  const marketProducts = getMarketProducts({
    prediction: result.prediction,
    diseaseName,
    crop: cropName,
    sensorPrediction: result.sensor_prediction,
    logicFlags,
  })

  return (
    <main className="animate-page-enter mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">

      {/* Page heading */}
      <div className="border-b border-rule pb-6">
        <p className="font-mono text-xs font-medium uppercase tracking-widest text-accent">
          AGRISHIELD / DIAGNOSIS
        </p>

        <h1 className="mt-3 font-serif text-3xl font-semibold text-ink sm:text-4xl">
          Diagnosis Results
        </h1>

        <p className="mt-2.5 max-w-2xl text-base text-ink-muted">
          View the predicted crop condition, symptoms,
          recommendations and logical rule information.
        </p>
      </div>

      {/* Sample mode warning */}
      {isDemo && (
        <div
          role="status"
          className="mt-6 rounded border border-caution/30 border-l-4 border-l-caution bg-caution-soft px-4 py-3.5 text-sm text-ink"
        >
          <strong className="font-semibold">Demonstration Mode:</strong> This report
          contains sample data. The uploaded photograph
          has not been analyzed by AI.
        </div>
      )}

      {/* Optional sensor analysis notice if sensor endpoint failed/not loaded */}
      {!isDemo && result.sensor_error && (
        <div
          role="status"
          className="mt-6 rounded border border-caution/30 border-l-4 border-l-caution bg-caution-soft px-4 py-3 text-sm text-ink"
        >
          <strong className="font-semibold">Sensor analysis skipped:</strong>{' '}
          {result.sensor_error}
        </div>
      )}

      {!isDemo && Array.isArray(result.warnings) && result.warnings.length > 0 && (
        <div
          role="status"
          className="mt-6 rounded border border-caution/30 border-l-4 border-l-caution bg-caution-soft px-4 py-3 text-sm text-ink"
        >
          <strong className="font-semibold">Sensor input warnings</strong>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            {result.warnings.map((warning, index) => (
              <li key={`${index}-${warning}`}>{warning}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Main result: Specimen photo beside Diagnosis Report Sheet */}
      <section className="mt-8 grid gap-6 lg:grid-cols-12">

        {/* Uploaded photograph */}
        <article className="flex flex-col rounded-lg border border-rule bg-card p-5 sm:p-6 lg:col-span-5">

          <h2 className="border-b border-rule pb-3 font-serif text-lg font-semibold text-ink">
            Uploaded Leaf
          </h2>

          <div className="mt-4 flex-1 overflow-hidden rounded border border-rule bg-paper">
            {image ? (
              <img
                ref={imageRef}
                alt="Uploaded crop leaf"
                className="h-72 w-full object-contain sm:h-80"
              />
            ) : (
              <div className="flex h-72 items-center justify-center font-mono text-xs text-ink-faint sm:h-80">
                No image available
              </div>
            )}
          </div>

          <p className="mt-3 break-all font-mono text-xs text-ink-muted">
            {image?.name || ''}
          </p>

        </article>

        {/* Prediction details (Diagnosis Report Sheet) */}
        <article className="flex flex-col justify-between rounded-lg border border-rule bg-card p-5 sm:p-8 lg:col-span-7">

          {isLowConfidence || isUnsupported ? (
            <div role="status" className="flex flex-1 flex-col justify-between">
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-4">
                  <span className="inline-flex items-center rounded border border-caution/30 bg-caution-soft px-3 py-1 font-mono text-xs font-semibold uppercase tracking-wider text-caution">
                    {isUnsupported ? 'Unsupported Image' : 'Uncertain Result'}
                  </span>
                  {result.model_version && (
                    <span className="font-mono text-xs text-ink-faint">
                      {result.model_version}
                    </span>
                  )}
                </div>

                <h2 className="mt-6 font-serif text-3xl font-semibold leading-tight text-ink">
                  {isUnsupported
                    ? 'Supported leaf not confirmed'
                    : 'Not confident enough - retake photo'}
                </h2>

                <p className="mt-3 text-base leading-relaxed text-ink-muted">
                  {result.message ||
                    'Please retake a clearer, well-lit photograph of a single tomato, potato, or corn leaf.'}
                </p>
              </div>

              {!isUnsupported && (
                <div className="mt-8 border-t border-rule pt-6">
                  <div className="flex items-baseline justify-between gap-3">
                    <p className="font-mono text-xs font-medium uppercase tracking-wider text-ink-muted">
                      Top Score
                    </p>
                    <span className="font-mono text-xl font-semibold text-caution">
                      {confidenceText}
                    </span>
                  </div>
                  <div className="mt-3 h-2 overflow-hidden rounded-full border border-rule bg-paper-alt">
                    <div
                      className="h-full rounded-full bg-caution transition-all duration-300"
                      style={{ width: `${confidence ?? 0}%` }}
                    />
                  </div>
                </div>
              )}
            </div>
          ) : (
            <>
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-4">
                  <span
                    className={`inline-flex items-center rounded border px-3 py-1 font-mono text-xs font-semibold uppercase tracking-wider ${
                      status === 'Healthy'
                        ? 'border-healthy/30 bg-healthy-soft text-healthy'
                        : status === 'Diseased'
                          ? 'border-disease/30 bg-disease-soft text-disease'
                          : 'border-rule bg-paper-alt text-ink-muted'
                    }`}
                  >
                    {status}
                  </span>

                  <div className="text-right">
                    <p className="font-mono text-[11px] uppercase tracking-wider text-ink-faint">
                      Crop
                    </p>
                    <h2 className="font-serif text-lg font-semibold text-ink">
                      {cropName}
                    </h2>
                  </div>
                </div>

                <div className="mt-6">
                  <p className="font-mono text-xs uppercase tracking-wider text-ink-faint">
                    Detected Condition
                  </p>

                  <h2 className="mt-2 font-serif text-3xl font-semibold leading-tight text-ink sm:text-4xl">
                    {diseaseName}
                  </h2>
                </div>
              </div>

              {/* Confidence score */}
              <div className="mt-8 border-t border-rule pt-6">

                <div className="flex items-baseline justify-between gap-3">
                  <p className="font-mono text-xs font-medium uppercase tracking-wider text-ink-muted">
                    Prediction Confidence
                  </p>

                  <span className="font-mono text-2xl font-semibold text-ink">
                    {confidenceText}
                  </span>
                </div>

                <div className="mt-3 h-2 overflow-hidden rounded-full border border-rule bg-paper-alt">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${
                      status === 'Healthy'
                        ? 'bg-healthy'
                        : status === 'Diseased'
                          ? 'bg-accent'
                          : 'bg-ink-muted'
                    }`}
                    style={{
                      width: `${confidence ?? 0}%`,
                    }}
                  />
                </div>

                <p className="mt-2.5 text-xs text-ink-faint">
                  A confidence score does not guarantee
                  a correct diagnosis.
                </p>

              </div>
            </>
          )}

        </article>

      </section>

      {/* Top-3 Probabilities (shown when returned by backend) */}
      {topProbabilities.length > 0 && (
        <section className="mt-6 rounded-lg border border-rule bg-card p-5 sm:p-7">
          <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-rule pb-3">
            <h2 className="font-serif text-xl font-semibold text-ink">
              Top Class Probabilities
            </h2>
            {result.model_version && (
              <span className="font-mono text-xs text-ink-faint">
                {result.model_version}
              </span>
            )}
          </div>

          <ul className="mt-4 space-y-3">
            {topProbabilities.map(([label, prob]) => {
              const pct = Math.max(0, Math.min(100, (prob <= 1 ? prob * 100 : prob)))
              return (
                <li key={label}>
                  <div className="flex items-baseline justify-between gap-3 text-sm">
                    <span className="font-medium text-ink">
                      {formatClassLabel(label)}
                    </span>
                    <span className="font-mono text-xs font-semibold text-ink-muted">
                      {pct.toFixed(2)}%
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-paper-alt">
                    <div
                      className="h-full rounded-full bg-accent/80"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {/* Grad-CAM Visual Explanation (shown for real backend image results) */}
      {!isDemo && (
        <GradCAMCard
          image={image}
          gradcam={result.gradcam}
          gradcamAvailable={Boolean(result.gradcam_available)}
          gradcamMessage={result.gradcam_message || ''}
          isUnsupported={isUnsupported}
          isLowConfidence={isLowConfidence}
          diseaseName={diseaseName}
          isHealthy={status === 'Healthy'}
        />
      )}

      {/* Symptoms, Recommendations, and Cause (hidden when low-confidence) */}
      {!isLowConfidence && !isUnsupported && (
        <>
          <section className="mt-8 grid gap-6 md:grid-cols-2">

            <article className="rounded-lg border border-rule bg-card p-5 sm:p-7">

              <h2 className="border-b border-rule pb-3 font-serif text-xl font-semibold text-ink">
                Common Symptoms
              </h2>

              {symptoms.length > 0 ? (
                <ul className="mt-4 list-disc space-y-2.5 pl-5 text-sm leading-relaxed text-ink-muted marker:text-accent sm:text-base">
                  {symptoms.map((symptom, index) => (
                    <li key={index}>
                      {symptom}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-4 text-sm text-ink-faint">
                  No symptom information available.
                </p>
              )}

            </article>

            {/* Management recommendations */}
            <article className="rounded-lg border border-rule bg-paper-alt/60 p-5 sm:p-7">

              <h2 className="border-b border-rule pb-3 font-serif text-xl font-semibold text-ink">
                Actionable Post-Diagnosis Farmer Guidance
              </h2>

              {recommendations.length > 0 ? (
                <ul className="mt-4 list-disc space-y-2.5 pl-5 text-sm leading-relaxed text-ink marker:text-healthy sm:text-base">
                  {recommendations.map((item, index) => (
                    <li key={index}>
                      {item}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-4 text-sm text-ink-muted">
                  Recommendations are not available yet.
                </p>
              )}

            </article>

          </section>

          {/* Cause / Condition */}
          <section className="mt-6 rounded-lg border border-rule bg-card p-5 sm:p-7">

            <h2 className="font-serif text-lg font-semibold text-ink">
              Cause / Condition
            </h2>

            <p className="mt-2 text-sm leading-relaxed text-ink-muted sm:text-base">
              {cause}
            </p>

          </section>
        </>
      )}

      {/* Market products and nearby agri-retail options */}
      {!isLowConfidence && !isUnsupported && (
        <section className="mt-8">
          <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-rule pb-3">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-wider text-accent">
                Agri-Input Marketplace
              </p>
              <h2 className="mt-1 font-serif text-xl font-semibold text-ink">
                Available Product Options
              </h2>
            </div>
          </div>

          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {marketProducts.map((product) => (
              <article
                key={`${product.name}-${product.activeIngredient}`}
                className="rounded-lg border border-rule bg-card p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <span className="inline-flex rounded border border-accent/30 bg-accent-soft px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-accent">
                      {product.category}
                    </span>
                    <h3 className="mt-3 font-serif text-lg font-semibold text-ink">
                      {product.name}
                    </h3>
                  </div>
                  <span className="rounded border border-rule bg-paper px-2.5 py-1 text-xs text-ink-muted">
                    {product.type}
                  </span>
                </div>

                <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="font-mono text-[10px] uppercase text-ink-faint">
                      Active ingredient
                    </dt>
                    <dd className="mt-1 text-ink">{product.activeIngredient}</dd>
                  </div>
                  <div>
                    <dt className="font-mono text-[10px] uppercase text-ink-faint">
                      Typical pack
                    </dt>
                    <dd className="mt-1 text-ink">{product.packSize}</dd>
                  </div>
                </dl>

                <div className="mt-4 flex flex-wrap gap-2">
                  {product.links.map((link) => (
                    <a
                      key={link.platform}
                      href={link.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 rounded border border-rule-strong bg-paper px-3 py-2 text-xs font-semibold text-ink transition-colors hover:border-accent hover:text-accent"
                    >
                      {link.platform}
                      <span aria-hidden="true">↗</span>
                    </a>
                  ))}
                </div>
              </article>
            ))}
          </div>

          <p className="mt-4 rounded border border-caution/30 bg-caution-soft px-4 py-3 text-xs leading-relaxed text-ink">
            <strong className="font-semibold">Agronomic disclaimer:</strong>{' '}
            {agronomicDisclaimer}
          </p>

        </section>
      )}

      {/* SHAP Drivers (only shown when sensors were submitted and SHAP succeeded) */}
      {shapDrivers.length > 0 && (
        <section className="mt-6 rounded-lg border border-rule bg-card p-5 sm:p-7">
          <h2 className="border-b border-rule pb-3 font-serif text-xl font-semibold text-ink">
            Sensor Attribution (SHAP Drivers)
          </h2>

          <ul className="mt-4 divide-y divide-rule rounded border border-rule bg-paper">
            {shapDrivers.map((drv, index) => (
              <li
                key={index}
                className="flex items-center justify-between gap-4 px-4 py-3 text-sm"
              >
                <span className="font-medium text-ink">{drv.feature}</span>
                <span className="font-mono text-xs font-semibold text-ink-muted">
                  {Number(drv.impact) >= 0 ? `+${drv.impact}` : drv.impact}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {/* Post-diagnosis Farmer Guidance Checklist */}
      {!isDemo && (
        <ActionGuidanceCard
          diagnosis={result}
          disease={disease}
          recommendations={recommendations}
        />
      )}
      {!isDemo && !isUnsupported && (
        <RetailLocatorCard
          crop={cropName}
          predictedLabel={diseaseName}
        />
      )}
      {!isDemo && <CounterfactualCard counterfactuals={result?.counterfactuals || []} />}

      {/* Interactive truth table component */}
      <TruthTableCard
        initialDiseaseDetected={status === 'Diseased'}
        verificationStatus={verification}
        flags={logicFlags}
      />

      {/* Markdown report component */}
      {markdown && (
        <MarkdownReport
          markdown={markdown}
          isDemo={isDemo}
          reportMetadata={reportMetadata}
        />
      )}

      {/* Navigation */}
      <div className="mt-10 flex flex-wrap items-center gap-3 border-t border-rule pt-8">

        <button
          type="button"
          onClick={() => setPage('detection')}
          className="rounded-md bg-accent px-6 py-3.5 text-sm font-semibold text-card transition-colors duration-200 hover:bg-accent-hover sm:text-base"
        >
          Scan Another Leaf
        </button>

        <button
          type="button"
          onClick={() => setPage('diseases')}
          className="rounded-md border border-rule-strong bg-card px-6 py-3.5 text-sm font-semibold text-ink transition-colors duration-200 hover:bg-paper-alt sm:text-base"
        >
          Explore Disease Library
        </button>

        <button
          type="button"
          onClick={() => setPage('home')}
          className="rounded-md px-5 py-3.5 text-sm font-medium text-ink-muted transition-colors duration-200 hover:bg-paper-alt hover:text-ink sm:text-base"
        >
          Back to Home
        </button>

      </div>

    </main>
  )
}

export default Results