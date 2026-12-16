import { useCallback, useEffect, useRef, useState } from 'react'
import Navbar from './components/Navbar'
import Home from './pages/Home'
import Detection from './pages/Detection'
import Results from './pages/Results'
import History from './pages/History'
import DiseaseInfo from './pages/DiseaseInfo'
import {
  checkBackendHealth,
  predictLeafDisease,
  predictSensorDiagnosis,
} from './services/api'

function App({ initialPage = 'detection' }) {
  const [page, setPage] = useState(initialPage)
  const [selectedImage, setSelectedImage] = useState(null)
  const [prediction, setPrediction] = useState(null)
  const [demoMode, setDemoMode] = useState(true)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState('')

  const [backendHealth, setBackendHealth] = useState({
    checked: false,
    reachable: false,
    model_loaded: false,
    scaler_loaded: false,
    shap_loaded: false,
    image_model_loaded: false,
    error: null,
    url: '',
  })

  const abortControllerRef = useRef(null)
  const healthControllerRef = useRef(null)

  const runHealthCheck = useCallback(() => {
    if (healthControllerRef.current) {
      healthControllerRef.current.abort()
    }

    const controller = new AbortController()
    healthControllerRef.current = controller

    checkBackendHealth(controller.signal).then((status) => {
      if (controller.signal.aborted) return

      setBackendHealth({
        checked: true,
        ...status,
      })
    })
  }, [])

  useEffect(() => {
    runHealthCheck()

    return () => {
      if (healthControllerRef.current) {
        healthControllerRef.current.abort()
        healthControllerRef.current = null
      }
    }
  }, [runHealthCheck])

  useEffect(() => {
    if (!backendHealth.checked || backendHealth.reachable) {
      return undefined
    }

    const timerId = setTimeout(() => {
      runHealthCheck()
    }, 15000)

    return () => {
      clearTimeout(timerId)
    }
  }, [
    backendHealth.checked,
    backendHealth.reachable,
    runHealthCheck,
  ])

  const retryHealthCheck = useCallback(() => {
    runHealthCheck()
  }, [runHealthCheck])

  const backendReady = Boolean(
    backendHealth.reachable &&
    backendHealth.image_model_loaded
  )

  function navigateTo(newPage) {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
      abortControllerRef.current = null
    }

    setIsLoading(false)

    if (newPage !== 'results') {
      setSelectedImage(null)
      setPrediction(null)
    }

    setError('')
    setPage(newPage)
    window.scrollTo(0, 0)
  }

  function handleCancelDetection() {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
      abortControllerRef.current = null
    }

    setIsLoading(false)
    setError('Detection cancelled.')
  }

  // Perform image detection and optional sensor analysis.
  // Feature 4 and Feature 6 results are preserved here.
  async function handleDetection(image, sensorPayload = null) {
    if (!image || isLoading) return

    const controller = new AbortController()
    abortControllerRef.current = controller

    setError('')
    setIsLoading(true)

    try {
      // STEP 1: Existing image detection
      const imageResult = await predictLeafDisease(image, {
        signal: controller.signal,
      })

      if (
        !imageResult ||
        typeof imageResult.prediction !== 'string' ||
        !imageResult.prediction.trim() ||
        imageResult.confidence == null ||
        !Number.isFinite(Number(imageResult.confidence))
      ) {
        throw new Error(
          'The backend returned an incomplete image prediction.'
        )
      }

      // Preserve all existing image and Grad-CAM fields.
      let combinedResult = {
        ...imageResult,
      }

      // STEP 2: Analyze sensors whenever all readings
      // were provided, independently of image confidence.
      if (sensorPayload) {
        try {
          const sensorResult = await predictSensorDiagnosis(
            sensorPayload,
            {
              signal: controller.signal,
            }
          )

          if (!sensorResult || typeof sensorResult !== 'object') {
            throw new Error(
              'The backend returned an invalid sensor response.'
            )
          }

          // FEATURE 4 FIX:
          // Previously the counterfactuals field was missing
          // from this merge, causing the Results card to remain
          // empty even when the backend supplied adjustments.

          const counterfactuals = Array.isArray(
            sensorResult.counterfactuals
          )
            ? sensorResult.counterfactuals
            : []

          // FEATURE 6:
          // Keep the complete sensor agronomic report, rather
          // than losing it when combining image/sensor output.

          const sensorReport =
            typeof sensorResult.markdown_metrics === 'string'
              ? sensorResult.markdown_metrics
              : ''

          combinedResult = {
            ...combinedResult,

            // Sensor prediction and model explanations
            sensor_prediction:
              sensorResult.prediction ?? null,

            sensor_probabilities:
              sensorResult.probabilities ?? {},

            truth_table_flags:
              sensorResult.truth_table_flags ?? [],

            shap_drivers:
              sensorResult.shap_drivers ?? [],

            shap_available:
              Boolean(sensorResult.shap_available),

            // FEATURE 4: Now sent to Results.jsx
            counterfactuals,

            // FEATURE 6: Six-section Markdown report
            markdown_metrics: [
              imageResult.markdown_metrics?.trim()
                ? `# Leaf Image Diagnosis Report\n\n${imageResult.markdown_metrics}`
                : '',
              sensorReport.trim()
                ? `# Sensor & Agronomic Rule Report\n\n${sensorReport}`
                : '',
            ]
              .filter(Boolean)
              .join('\n\n---\n\n'),

            warnings:
              sensorResult.warnings ?? [],

            // Preserve existing image analysis fields
            gradcam: imageResult.gradcam,
            gradcam_available:
              imageResult.gradcam_available,
            gradcam_message:
              imageResult.gradcam_message,

            // Helpful diagnostic metadata
            sensor_analysis_available: true,
            sensor_error: null,
          }

          // Keep the image classification status unchanged.
          // Sensor rules must not turn an unsupported image
          // into a confirmed plant disease diagnosis.

          if (
            ['unsupported', 'uncertain'].includes(
              imageResult.classification_status
            )
          ) {
            combinedResult.sensor_warning =
              'The image classification is unsupported or uncertain. ' +
              'Sensor findings are a separate agronomic assessment.'
          }
        } catch (sensorErr) {
          if (sensorErr?.isCanceled) {
            throw sensorErr
          }

          // Keep image results even if sensor analysis fails.
          combinedResult = {
            ...combinedResult,
            sensor_analysis_available: false,
            counterfactuals: [],
            sensor_error:
              sensorErr?.message ||
              'Sensor analysis unavailable.',
          }
        }
      }

      // STEP 3: Display the combined real results.
      if (controller.signal.aborted) return

      setBackendHealth((prev) => ({
        ...prev,
        checked: true,
        reachable: true,
        error: null,
      }))

      setSelectedImage(image)
      setPrediction(combinedResult)
      setDemoMode(false)
      setPage('results')
      window.scrollTo(0, 0)
    } catch (err) {
      if (err?.isCanceled) {
        setError('Detection cancelled.')
      } else {
        setError(
          err?.message || 'Unable to analyze the image.'
        )
      }
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null
      }

      setIsLoading(false)
    }
  }

  // Existing sample diagnosis mode
  function handleDemo(image) {
    if (!image || isLoading) return

    setSelectedImage(image)
    setPrediction(null)
    setDemoMode(true)
    setError('')
    setPage('results')
    window.scrollTo(0, 0)
  }

  return (
    <div className="flex min-h-screen flex-col bg-paper text-ink">
      <Navbar
        page={page === 'results' ? 'detection' : page}
        setPage={navigateTo}
      />

      <div className="flex-1">
        {page === 'home' && (
          <Home setPage={navigateTo} />
        )}

        {page === 'detection' && (
          <Detection
            onDetect={handleDetection}
            onCancel={handleCancelDetection}
            onPreviewDemo={handleDemo}
            onRetryHealth={retryHealthCheck}
            isLoading={isLoading}
            error={error}
            backendReady={backendReady}
            backendHealth={backendHealth}
          />
        )}

        {page === 'results' && (
          <Results
            image={selectedImage}
            prediction={prediction}
            isDemo={demoMode}
            setPage={navigateTo}
          />
        )}

        {page === 'history' && (
          <History setPage={navigateTo} />
        )}

        {page === 'diseases' && (
          <DiseaseInfo />
        )}
      </div>

      <footer className="mt-16 border-t border-rule bg-paper-alt/60 px-6 py-8">
        <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
          <div>
            <p className="font-serif text-lg font-semibold text-ink">
              AgriShield
            </p>

            <p className="mt-0.5 text-sm text-ink-muted">
              Crop Health and Pest Expert System
            </p>
          </div>

          <p className="font-mono text-xs uppercase tracking-wider text-ink-faint">
            AI-Powered Crop Disease Detection
          </p>
        </div>
      </footer>
    </div>
  )
}

export default App
