/*
 * Backend-backed JWT authentication store for AgriShield.
 * Authenticates against FastAPI (/auth/register, /auth/login, /auth/me)
 * and persists the signed JWT session in localStorage.
 */

const SESSION_KEY = 'agrishield.session'
const LEGACY_USERS_KEY = 'agrishield.users'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

const DEFAULT_API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  (typeof window !== 'undefined' &&
  (window.location.hostname === 'localhost' ||
    window.location.hostname === '127.0.0.1')
    ? 'http://127.0.0.1:8000'
    : 'https://agrishield-ifci.onrender.com'
)

const API_BASE_URL = String(DEFAULT_API_BASE_URL).replace(/\/+$/, '')

function clearPersistentSession() {
  try {
    window.localStorage.removeItem(SESSION_KEY)
  } catch {
    // ignore storage cleanup errors
  }
}

function readJsonStorage(key, fallback) {
  clearPersistentSession()
  try {
    const raw = window.sessionStorage.getItem(key)
    if (raw === null) return fallback
    const parsed = JSON.parse(raw)
    return parsed ?? fallback
  } catch {
    try {
      window.sessionStorage.removeItem(key)
    } catch {
      // ignore storage cleanup errors
    }
    return fallback
  }
}

function writeJsonStorage(key, value) {
  clearPersistentSession()
  try {
    window.sessionStorage.setItem(key, JSON.stringify(value))
  } catch (err) {
    throw new Error('Unable to save authentication session to browser storage.', {
      cause: err,
    })
  }
}

function clearLegacyDemoUsers() {
  try {
    window.localStorage.removeItem(LEGACY_USERS_KEY)
  } catch {
    // ignore
  }
}

function formatErrorMessage(data, status) {
  if (data) {
    if (typeof data.detail === 'string' && data.detail.trim()) {
      return data.detail
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const first = data.detail[0]
      if (first && typeof first.msg === 'string') {
        return first.msg
      }
    }
    if (typeof data.message === 'string' && data.message.trim()) {
      return data.message
    }
  }
  return `Authentication request failed (${status}).`
}

async function parseApiResponse(response) {
  const text = await response.text()
  let data = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = { detail: text }
    }
  }

  if (!response.ok) {
    const error = new Error(formatErrorMessage(data, response.status))
    error.status = response.status
    error.data = data
    throw error
  }

  return data
}

function buildSession(authPayload, fallbackName = '') {
  const user = authPayload?.user || {}
  const email = String(user.email || '').trim().toLowerCase()
  const resolvedName =
    String(user.full_name || fallbackName || email.split('@')[0] || 'Farmer').trim()

  return {
    id: user.id ?? null,
    name: resolvedName,
    email,
    role: user.role || 'farmer',
    token: String(authPayload?.access_token || ''),
    signedInAt: new Date().toISOString(),
  }
}

export function getSession() {
  const session = readJsonStorage(SESSION_KEY, null)
  if (
    !session ||
    typeof session !== 'object' ||
    typeof session.email !== 'string' ||
    typeof session.name !== 'string' ||
    typeof session.token !== 'string' ||
    !session.token
  ) {
    return null
  }
  return session
}

export function getAuthToken() {
  const session = getSession()
  return session ? session.token : ''
}

export function getAuthHeaders() {
  const token = getAuthToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export function validateEmail(email) {
  return EMAIL_RE.test(String(email || '').trim())
}

export function getStoredToken() {
  const session = getSession()
  return session ? session.token : ''
}
export async function registerUser({ name, email, password }) {
  const cleanName = String(name || '').trim()
  const cleanEmail = String(email || '').trim().toLowerCase()
  const rawPassword = String(password || '')

  if (cleanName.length < 2) {
    throw new Error('Name must be at least 2 characters.')
  }
  if (!validateEmail(cleanEmail)) {
    throw new Error('Please enter a valid email address.')
  }
  if (rawPassword.length < 8) {
    throw new Error('Password must be at least 8 characters.')
  }

  const response = await fetch(`${API_BASE_URL}/auth/register`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      email: cleanEmail,
      password: rawPassword,
      full_name: cleanName,
    }),
  })

  const data = await parseApiResponse(response)
  clearLegacyDemoUsers()
  logoutUser()
  return data
}

export async function loginUser({ email, password }) {
  const cleanEmail = String(email || '').trim().toLowerCase()
  const rawPassword = String(password || '')

  if (!validateEmail(cleanEmail) || !rawPassword) {
    throw new Error('Incorrect email or password')
  }

  let data
  try {
    const response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        email: cleanEmail,
        password: rawPassword,
      }),
    })
    data = await parseApiResponse(response)
  } catch (err) {
    if (err?.status === 401) {
      throw new Error('Incorrect email or password', { cause: err })
    }
    throw err
  }

  clearLegacyDemoUsers()

  const session = buildSession(data)
  writeJsonStorage(SESSION_KEY, session)
  return session
}

export async function fetchCurrentSession() {
  const existing = getSession()
  if (!existing?.token) {
    return null
  }

  try {
    const response = await fetch(`${API_BASE_URL}/auth/me`, {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${existing.token}`,
      },
    })
    const profile = await parseApiResponse(response)
    const updatedSession = {
      ...existing,
      id: profile.id ?? existing.id,
      email: String(profile.email || existing.email).trim().toLowerCase(),
      name: String(profile.full_name || existing.name).trim(),
      role: profile.role || existing.role || 'farmer',
    }
    writeJsonStorage(SESSION_KEY, updatedSession)
    return updatedSession
  } catch (err) {
    if (err?.status === 401) {
      logoutUser()
    }
    return null
  }
}

export function logoutUser() {
  clearPersistentSession()
  try {
    window.sessionStorage.removeItem(SESSION_KEY)
  } catch {
    // ignore
  }
}
