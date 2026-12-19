import axios from 'axios'
import { getAuthHeaders, getStoredToken } from '../auth/authStore'

// Address of the FastAPI backend (normalizes trailing slashes)
const rawBaseUrl =
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_API_BASE_URL ||
  'https://agrishield-10vm.onrender.com'

export const API_BASE_URL = String(rawBaseUrl).trim().replace(/\/+$/, '')

const REQUEST_TIMEOUT_MS = 90000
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
    if (Array.isArray(detail) && detail.length > 0 && detail[0]?.msg) {
      return new Error(detail[0].msg, { cause: error })
    }
    if (status === 401) {
      return new Error('Please sign in to continue.', { cause: error })
    }
    if (status === 409) {
      return new Error('An account with this email already exists.', {
        cause: error,
      })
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
    return new Error(
      `Request timed out after ${REQUEST_TIMEOUT_MS / 1000} seconds. Please try again.`,
      { cause: error }
    )
  }

  return new Error('Unable to connect to the prediction server.', {
    cause: error,
  })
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
      throw new Error('Incorrect email or password', { cause: error })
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
  const response = await apiClient.get('/history', {
    params: { limit, offset },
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
    const response = await apiClient.post(url, formData, {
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
    const response = await apiClient.post(
      '/diagnose',
      sensorPayload,
      {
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
  const response = await apiClient.delete(`/history/${encodeURIComponent(id)}`, {
    headers: { 'X-History-Admin-Key': adminKey },
  })
  return response.data
}

export async function clearDiagnosisHistory(adminKey) {
  const response = await apiClient.delete('/history', {
    headers: { 'X-History-Admin-Key': adminKey },
  })
  return response.data
}
