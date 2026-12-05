import axios from 'axios'

// Address of the FastAPI backend (normalizes trailing slashes)
const rawBaseUrl =
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_API_BASE_URL ||
  'http://127.0.0.1:8000'

export const API_BASE_URL = String(rawBaseUrl).trim().replace(/\/+$/, '')

const REQUEST_TIMEOUT_MS = 90000
const HEALTH_TIMEOUT_MS = 20000
const HEALTH_MAX_ATTEMPTS = 3
const HEALTH_RETRY_DELAY_MS = 2000

function normalizePath(path, fallback) {
  const candidate = (path || fallback || '').trim()
  if (!candidate) return fallback
  if (/^https?:\/\//i.test(candidate)) return candidate
  return candidate.startsWith('/') ? candidate : `/${candidate}`
}

function resolveUrl(pathOrUrl) {
  if (/^https?:\/\//i.test(pathOrUrl)) {
    return pathOrUrl
  }
  return `${API_BASE_URL}${pathOrUrl}`
}

function isAbortError(error) {
  return Boolean(
    axios.isCancel(error) ||
      error?.code === 'ERR_CANCELED' ||
      error?.name === 'CanceledError' ||
      error?.name === 'AbortError'
  )
}

function classifyHealthError(error) {
  if (error?.response?.status) {
    return `HTTP ${error.response.status}`
  }
  if (error?.code === 'ECONNABORTED') {
    return 'timeout'
  }
  return 'network error / CORS'
}

function sleepWithSignal(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'))
      return
    }
    const timer = setTimeout(() => {
      cleanup()
      resolve()
    }, ms)

    function onAbort() {
      clearTimeout(timer)
      cleanup()
      reject(new DOMException('Aborted', 'AbortError'))
    }

    function cleanup() {
      signal?.removeEventListener('abort', onAbort)
    }

    signal?.addEventListener('abort', onAbort, { once: true })
  })
}

function formatApiError(error, defaultMessage) {
  if (isAbortError(error)) {
    const cancelErr = new Error('Detection cancelled.', { cause: error })
    cancelErr.isCanceled = true
    return cancelErr
  }

  if (error?.response) {
    const status = error.response.status
    const detail = error.response.data?.detail
    if (typeof detail === 'string' && detail.trim()) {
      return new Error(detail, { cause: error })
    }
    if (status === 413) {
      return new Error('Image size must be less than 10 MB.', { cause: error })
    }
    if (status === 415) {
      return new Error('Please select a JPG or PNG image.', { cause: error })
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
    return new Error('Prediction timed out after 30 seconds. Please try again.', {
      cause: error,
    })
  }

  return new Error('Unable to connect to the prediction server.', {
    cause: error,
  })
}
export async function getDiagnosisHistory(limit = 20, offset = 0, { signal } = {}) {
  const response = await axios.get(`${API_BASE_URL}/history`, {
    params: { limit, offset },
    timeout: REQUEST_TIMEOUT_MS,
    signal,
  })
  return response.data
}

// Check backend health and loaded models (with retries for cold starts)
export async function checkBackendHealth(signal) {
  const url = `${API_BASE_URL}/health`
  let lastReason = 'network error / CORS'

  for (let attempt = 1; attempt <= HEALTH_MAX_ATTEMPTS; attempt++) {
    if (signal?.aborted) {
      return {
        reachable: false,
        model_loaded: false,
        scaler_loaded: false,
        shap_loaded: false,
        image_model_loaded: false,
        error: 'aborted',
        url,
      }
    }

    try {
      const response = await axios.get(url, {
        timeout: HEALTH_TIMEOUT_MS,
        signal,
      })
      return {
        reachable: true,
        ...response.data,
        error: null,
        url,
      }
    } catch (error) {
      if (isAbortError(error)) {
        return {
          reachable: false,
          model_loaded: false,
          scaler_loaded: false,
          shap_loaded: false,
          image_model_loaded: false,
          error: 'aborted',
          url,
        }
      }

      lastReason = classifyHealthError(error)

      if (attempt < HEALTH_MAX_ATTEMPTS) {
        try {
          await sleepWithSignal(HEALTH_RETRY_DELAY_MS, signal)
        } catch {
          return {
            reachable: false,
            model_loaded: false,
            scaler_loaded: false,
            shap_loaded: false,
            image_model_loaded: false,
            error: 'aborted',
            url,
          }
        }
      }
    }
  }

  console.warn(
    `AgriShield backend health check failed (${url}): ${lastReason}`
  )

  return {
    reachable: false,
    model_loaded: false,
    scaler_loaded: false,
    shap_loaded: false,
    image_model_loaded: false,
    error: lastReason,
    url,
  }
}

// Send a leaf photograph to the backend (/diagnose-image)
export async function predictLeafDisease(imageFile, { signal } = {}) {
  if (!imageFile) {
    throw new Error('Please select a leaf photograph.')
  }

  const endpoint = normalizePath(
    import.meta.env.VITE_PREDICT_ENDPOINT,
    '/diagnose-image'
  )
  const url = resolveUrl(endpoint)
  const formData = new FormData()
  formData.append('file', imageFile)

  try {
    const response = await axios.post(url, formData, {
      timeout: REQUEST_TIMEOUT_MS,
      signal,
    })
    return response.data
  } catch (error) {
    throw formatApiError(error, 'The backend could not process this image.')
  }
}

// Send optional field sensor readings to /diagnose
export async function predictSensorDiagnosis(sensorPayload, { signal } = {}) {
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


// Protected server-side History deletion. Key is entered on demand; never store it in Vite env.
export async function deleteDiagnosisHistoryItem(id, adminKey) {
  const response = await axios.delete(`${API_BASE_URL}/history/${encodeURIComponent(id)}`, {
    headers: { 'X-History-Admin-Key': adminKey },
    timeout: REQUEST_TIMEOUT_MS,
  })
  return response.data
}

export async function clearDiagnosisHistory(adminKey) {
  const response = await axios.delete(`${API_BASE_URL}/history`, {
    headers: { 'X-History-Admin-Key': adminKey },
    timeout: REQUEST_TIMEOUT_MS,
  })
  return response.data
}
