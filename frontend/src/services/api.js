
import axios from 'axios'

const API_BASE_URL = (
  import.meta.env.VITE_API_URL || 'http://localhost:8000'
).replace(/\/+$/, '')

const MAX_IMAGE_SIZE = 10 * 1024 * 1024
const ALLOWED_TYPES = ['image/jpeg', 'image/png']

// Support direct CNN and nested XAI prediction responses.
export function normalizePredictionResponse(data) {
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error('The server returned an invalid diagnosis.')
  }

  const imageAnalysis = data.image_analysis

  const result =
    imageAnalysis &&
    typeof imageAnalysis === 'object' &&
    !Array.isArray(imageAnalysis)
      ? { ...data, ...imageAnalysis }
      : data

  const prediction = result.prediction
  const confidence = Number(result.confidence)

  if (
    typeof prediction !== 'string' ||
    !prediction.trim() ||
    result.confidence === null ||
    result.confidence === undefined ||
    result.confidence === '' ||
    !Number.isFinite(confidence) ||
    confidence < 0 ||
    confidence > 100
  ) {
    throw new Error(
      'The server returned an incomplete or invalid prediction.'
    )
  }

  // The CNN returns confidence as a percentage from 0 to 100.
  return {
    ...result,
    prediction: prediction.trim(),
    confidence,
  }
}

export async function predictLeafDisease(imageFile) {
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

  const endpoint = import.meta.env.VITE_PREDICT_ENDPOINT

  if (!endpoint || !endpoint.startsWith('/')) {
    throw new Error(
      'The image prediction API is not configured yet.'
    )
  }

  const formData = new FormData()
  formData.append('file', imageFile)

  let response

  // Only the network request belongs inside this try/catch.
  try {
    response = await axios.post(
      `${API_BASE_URL}${endpoint}`,
      formData,
      {
        timeout: 60000,
      }
    )
  } catch (error) {
    if (error.response) {
      const detail = error.response.data?.detail

      throw new Error(
        typeof detail === 'string'
          ? detail
          : `Prediction request failed (${error.response.status}).`,
        { cause: error }
      )
    }

    if (error.code === 'ECONNABORTED') {
      throw new Error(
        'Image analysis timed out. Please try again.',
        { cause: error }
      )
    }

    throw new Error(
      'Cannot connect to the AI prediction server. Please try again.',
      { cause: error }
    )
  }

  // Validation errors now remain validation errors.
  return normalizePredictionResponse(response.data)
}
