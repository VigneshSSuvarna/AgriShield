
import axios from 'axios'

// Backend configuration
const rawBaseUrl =
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_API_BASE_URL ||
  'http://localhost:8000'

export const API_BASE_URL = String(rawBaseUrl)
  .trim()
  .replace(/\/+$/, '')

const REQUEST_TIMEOUT_MS = 30000
const HEALTH_TIMEOUT_MS = 10000
const MAX_IMAGE_SIZE = 10 * 1024 * 1024
const ALLOWED_TYPES = ['image/jpeg', 'image/png']

// Normalize endpoint paths
function normalizePath(path, fallback) {
  const candidate = String(path || fallback || '').trim()

  if (!candidate) return fallback

  if (/^https?:\/\//i.test(candidate)) {
    return candidate
  }

  return candidate.startsWith('/')
    ? candidate
    : `/${candidate}`
}

function resolveUrl(pathOrUrl) {
  if (/^https?:\/\//i.test(pathOrUrl)) {
    return pathOrUrl
  }

  return `${API_BASE_URL}${pathOrUrl}`
}

// Format API errors while preserving original causes
function formatApiError(error, defaultMessage) {
  if (
    axios.isCancel(error) ||
    error?.code === 'ERR_CANCELED' ||
    error?.name === 'CanceledError' ||
    error?.name === 'AbortError'
  ) {
    const cancelError = new Error(
      'Detection cancelled.',
      { cause: error }
    )

    cancelError.isCanceled = true
    return cancelError
  }

  if (error?.response) {
    const status = error.response.status
    const detail = error.response.data?.detail

    if (typeof detail === 'string' && detail.trim()) {
      return new Error(detail, { cause: error })
    }

    if (status === 413) {
      return new Error(
        'Image size must be less than 10 MB.',
        { cause: error }
      )
    }

    if (status === 415) {
      return new Error(
        'Please select a JPG or PNG image.',
        { cause: error }
      )
    }

    if (status >= 500) {
      return new Error(
        'The prediction server encountered an error. Please try again.',
        { cause: error }
      )
    }

    return new Error(defaultMessage, { cause: error })
  }

  if (error?.code === 'ECONNABORTED') {
    return new Error(
      'Prediction timed out after 30 seconds. Please try again.',
      { cause: error }
    )
  }

  return new Error(
    'Unable to connect to the prediction server.',
    { cause: error }
  )
}

// Normalize CNN prediction data for the Results page
export function normalizePredictionResponse(data) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error('The server returned an invalid diagnosis.')
  }

  // Support both direct CNN and nested XAI responses
  const imageAnalysis = data.image_analysis

  const result =
    imageAnalysis &&
    typeof imageAnalysis === 'object' &&
    !Array.isArray(imageAnalysis)
      ? { ...data, ...imageAnalysis }
      : data

  const prediction = result.prediction
  const rawConfidence = Number(result.confidence)

  if (
    typeof prediction !== 'string' ||
    !prediction.trim() ||
    result.confidence === null ||
    result.confidence === undefined ||
    result.confidence === '' ||
    !Number.isFinite(rawConfidence) ||
    rawConfidence < 0 ||
    rawConfidence > 100
  ) {
    throw new Error(
      'The server returned an incomplete or invalid prediction.'
    )
  }

  // Current image API returns 0–1.
  // Also accept percentage-style values above 1.
  const confidence =
    rawConfidence <= 1
      ? rawConfidence * 100
      : rawConfidence

  return {
    ...result,
    prediction: prediction.trim(),
    confidence,
  }
}

// Check backend health and model availability
export async function checkBackendHealth(signal) {
  try {
    const response = await axios.get(
      `${API_BASE_URL}/health`,
      {
        timeout: HEALTH_TIMEOUT_MS,
        signal,
      }
    )

    return {
      reachable: true,
      ...response.data,
    }
  } catch {
    return {
      reachable: false,
      model_loaded: false,
      scaler_loaded: false,
      shap_loaded: false,
      image_model_loaded: false,
    }
  }
}

// Send leaf photograph to the CNN backend
export async function predictLeafDisease(
  imageFile,
  { signal } = {}
) {
  if (!imageFile) {
    throw new Error('Please select a leaf photograph.')
  }

  if (!ALLOWED_TYPES.includes(imageFile.type)) {
    throw new Error('Please upload a JPG or PNG photograph.')
  }

  if (imageFile.size === 0) {
    throw new Error('The selected image is empty.')
  }

  if (imageFile.size > MAX_IMAGE_SIZE) {
    throw new Error('The image must be smaller than 10 MB.')
  }

  // Use teammate's working image endpoint by default
  const endpoint = normalizePath(
    import.meta.env.VITE_PREDICT_ENDPOINT,
    '/diagnose-image'
  )

  const url = resolveUrl(endpoint)

  const formData = new FormData()
  formData.append('file', imageFile)

  let response

  try {
    response = await axios.post(
      url,
      formData,
      {
        timeout: REQUEST_TIMEOUT_MS,
        signal,
      }
    )
  } catch (error) {
    throw formatApiError(
      error,
      'The backend could not process this image.'
    )
  }

  // Keep response validation outside the network catch
  return normalizePredictionResponse(response.data)
}

// Preserve teammate's optional sensor-analysis API
export async function predictSensorDiagnosis(
  sensorPayload,
  { signal } = {}
) {
  try {
    const response = await axios.post(
      `${API_BASE_URL}/diagnose`,
      sensorPayload,
      {
        timeout: REQUEST_TIMEOUT_MS,
        signal,
      }
    )

    return response.data
  } catch (error) {
    throw formatApiError(
      error,
      'The backend could not evaluate the sensor readings.'
    )
  }
}
