import axios from 'axios'

// Address of the FastAPI backend
export const API_BASE_URL =
  import.meta.env.VITE_API_URL || 'http://localhost:8000'

const REQUEST_TIMEOUT_MS = 30000

function formatApiError(error, defaultMessage) {
  if (
    axios.isCancel(error) ||
    error?.code === 'ERR_CANCELED' ||
    error?.name === 'CanceledError' ||
    error?.name === 'AbortError'
  ) {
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

// Check backend health and loaded models
export async function checkBackendHealth(signal) {
  try {
    const response = await axios.get(`${API_BASE_URL}/health`, {
      timeout: 5000,
      signal,
    })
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

// Send a leaf photograph to the backend (/diagnose-image)
export async function predictLeafDisease(imageFile, { signal } = {}) {
  if (!imageFile) {
    throw new Error('Please select a leaf photograph.')
  }

  const endpoint = import.meta.env.VITE_PREDICT_ENDPOINT || '/diagnose-image'
  const formData = new FormData()
  formData.append('file', imageFile)

  try {
    const response = await axios.post(`${API_BASE_URL}${endpoint}`, formData, {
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
