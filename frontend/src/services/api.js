import axios from 'axios'
import { getAuthHeaders, getStoredToken } from '../auth/authStore'

// Address of the FastAPI backend (normalizes trailing slashes)
const rawBaseUrl =
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_API_BASE_URL ||
  'https://agrishield-10vm.onrender.com'

export const API_BASE_URL = String(rawBaseUrl).trim().replace(/\/+$/, '')

const REQUEST_TIMEOUT_MS = 90000
const VERIFY_TIMEOUT_MS = 20000
const HEALTH_TIMEOUT_MS = 20000
const HEALTH_MAX_ATTEMPTS = 3
const HEALTH_RETRY_DELAY_MS = 2000

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: REQUEST_TIMEOUT_MS,
})

apiClient.interceptors.request.use((config) => {
  const token = getStoredToken()
  if (token) {
    config.headers = config.headers || {}
    if (!config.headers.Authorization) {
      config.headers.Authorization = `Bearer ${token}`
    }
  }
  return config
})

function normalizePath(path, fallback) {
  const candidate = (path || fallback || '').trim()
  if (!candidate) return fallback
  if (/^https?:\/\//i.test(candidate)) return candidate
  return candidate.startsWith('/') ? candidate : `/${candidate}`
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
    cancelErr.code = 'CANCELED'
    return cancelErr
  }

  if (error?.response) {
    const status = error.response.status
    const detail = error.response.data?.detail

    let message = defaultMessage
    if (typeof detail === 'string' && detail.trim()) {
      message = detail.trim()
    } else if (Array.isArray(detail) && detail.length > 0 && detail[0]?.msg) {
      message = detail[0].msg
    } else if (status === 401) {
      message = 'Please sign in to continue.'
    } else if (status === 409) {
      message = 'An account with this email already exists.'
    } else if (status === 413) {
      message = 'Image size must be less than 10 MB.'
    } else if (status === 415) {
      message = 'Please select a JPG or PNG image.'
    } else if (status === 503) {
      message = 'The prediction service is waking up or loading models.'
    } else if (status >= 500) {
      message = 'The prediction server encountered an error. Please try again.'
    }

    const formatted = new Error(message, { cause: error })
    formatted.status = status
    formatted.code = status === 503 ? 'COLD_START' : 'HTTP_ERROR'
    formatted.isColdStart = status === 503
    return formatted
  }

  if (error?.code === 'ECONNABORTED') {
    const timeoutErr = new Error(
      `Request timed out after ${REQUEST_TIMEOUT_MS / 1000} seconds. Please try again.`,
      { cause: error }
    )
    timeoutErr.code = 'TIMEOUT'
    timeoutErr.isTimeout = true
    return timeoutErr
  }

  const netErr = new Error('Unable to connect to the prediction server.', {
    cause: error,
  })
  netErr.code = 'NETWORK_ERROR'
  netErr.isNetworkError = true
  return netErr
}

export async function registerUser({ email, password, fullName }) {
  try {
    const response = await apiClient.post('/auth/register', {
      email,
      password,
      full_name: fullName || null,
    })
    return response.data
  } catch (error) {
    throw formatApiError(error, 'Unable to register account.')
  }
}

export async function loginUser({ email, password }) {
  try {
    const response = await apiClient.post('/auth/login', {
      email,
      password,
    })
    return response.data
  } catch (error) {
    if (error?.response?.status === 401) {
      const err = new Error('Incorrect email or password', { cause: error })
      err.status = 401
      err.code = 'HTTP_ERROR'
      throw err
    }
    throw formatApiError(error, 'Unable to sign in.')
  }
}

export async function fetchCurrentUser(explicitToken, { signal } = {}) {
  try {
    const headers = explicitToken
      ? { Authorization: `Bearer ${explicitToken}` }
      : getAuthHeaders()
    const response = await apiClient.get('/auth/me', {
      headers,
      signal,
    })
    return response.data
  } catch (error) {
    throw formatApiError(error, 'Unable to fetch user profile.')
  }
}

export async function getDiagnosisHistory(limit = 20, offset = 0, { signal } = {}) {
  try {
    const response = await apiClient.get('/history', {
      params: { limit, offset },
      signal,
    })
    return response.data
  } catch (error) {
    throw formatApiError(error, 'Unable to load diagnosis history.')
  }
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

// Optional supported-crop pre-check; falls back cleanly if route is 404/405
export async function verifySupportedCrop(imageFile, { signal } = {}) {
  if (!imageFile) {
    throw new Error('Please select a leaf photograph.')
  }

  const endpoint = normalizePath(
    import.meta.env.VITE_VERIFY_CROP_ENDPOINT,
    '/verify-crop'
  )
  const formData = new FormData()
  formData.append('file', imageFile)

  try {
    const response = await apiClient.post(endpoint, formData, {
      signal,
      timeout: VERIFY_TIMEOUT_MS,
    })
    return response.data
  } catch (error) {
    const status = error?.response?.status
    if (status === 404 || status === 405) {
      return { supported: true, skipped: true }
    }
    throw formatApiError(error, 'Supported-crop verification is unavailable.')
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
  const formData = new FormData()
  formData.append('file', imageFile)

  try {
    const response = await apiClient.post(endpoint, formData, {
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
    const response = await apiClient.post('/diagnose', sensorPayload, {
      signal,
    })
    return response.data
  } catch (error) {
    throw formatApiError(
      error,
      'The backend could not evaluate the sensor readings.'
    )
  }
}

// Protected server-side History deletion. Key is entered on demand; never store it in Vite env.
export async function deleteDiagnosisHistoryItem(id, adminKey, { signal } = {}) {
  try {
    const response = await apiClient.delete(
      `/history/${encodeURIComponent(id)}`,
      {
        headers: { 'X-History-Admin-Key': adminKey },
        signal,
      }
    )
    return response.data
  } catch (error) {
    throw formatApiError(error, 'Unable to delete history entry.')
  }
}

export async function clearDiagnosisHistory(adminKey, { signal } = {}) {
  try {
    const response = await apiClient.delete('/history', {
      headers: { 'X-History-Admin-Key': adminKey },
      signal,
    })
    return response.data
  } catch (error) {
    throw formatApiError(error, 'Unable to clear diagnosis history.')
  }
}
