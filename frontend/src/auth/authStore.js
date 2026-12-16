/*
 * NOTE: Browser-local / demo-grade authentication gate only.
 * Credentials and sessions are stored in localStorage in the browser.
 * This is NOT a real security boundary and does not protect the backend API.
 */

const USERS_KEY = 'agrishield.users'
const SESSION_KEY = 'agrishield.session'
const PBKDF2_ITERATIONS = 210000
const SALT_BYTES = 16

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function readJsonStorage(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key)
    if (raw === null) return fallback
    const parsed = JSON.parse(raw)
    return parsed ?? fallback
  } catch {
    try {
      window.localStorage.removeItem(key)
    } catch {
      // ignore storage cleanup errors
    }
    return fallback
  }
}

function writeJsonStorage(key, value) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value))
  } catch (err) {
    throw new Error('Unable to save authentication data to browser storage.', {
      cause: err,
    })
  }
}

function bytesToBase64(bytes) {
  let binary = ''
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i])
  }
  return window.btoa(binary)
}

function base64ToBytes(base64) {
  const binary = window.atob(base64)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i)
  }
  return bytes
}

function ensureWebCrypto() {
  if (
    typeof window === 'undefined' ||
    !window.crypto ||
    !window.crypto.subtle ||
    !window.crypto.getRandomValues
  ) {
    throw new Error(
      'Secure password hashing (Web Crypto) is unavailable in this context. Please open AgriShield over HTTPS or localhost.'
    )
  }
}

async function hashPassword(password, saltBytes) {
  ensureWebCrypto()
  const encoder = new TextEncoder()
  const keyMaterial = await window.crypto.subtle.importKey(
    'raw',
    encoder.encode(password),
    'PBKDF2',
    false,
    ['deriveBits']
  )
  const derivedBits = await window.crypto.subtle.deriveBits(
    {
      name: 'PBKDF2',
      salt: saltBytes,
      iterations: PBKDF2_ITERATIONS,
      hash: 'SHA-256',
    },
    keyMaterial,
    256
  )
  return bytesToBase64(new Uint8Array(derivedBits))
}

function getUsers() {
  const data = readJsonStorage(USERS_KEY, [])
  if (!Array.isArray(data)) {
    try {
      window.localStorage.removeItem(USERS_KEY)
    } catch {
      // ignore
    }
    return []
  }
  return data
}

export function getSession() {
  const session = readJsonStorage(SESSION_KEY, null)
  if (
    !session ||
    typeof session !== 'object' ||
    typeof session.email !== 'string' ||
    typeof session.name !== 'string'
  ) {
    return null
  }
  return session
}

export function validateEmail(email) {
  return EMAIL_RE.test(String(email || '').trim())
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

  const users = getUsers()
  if (users.some((u) => String(u.email || '').toLowerCase() === cleanEmail)) {
    throw new Error('An account with this email already exists')
  }

  ensureWebCrypto()
  const saltBytes = new Uint8Array(SALT_BYTES)
  window.crypto.getRandomValues(saltBytes)
  const salt = bytesToBase64(saltBytes)
  const hash = await hashPassword(rawPassword, saltBytes)

  const newUser = {
    name: cleanName,
    email: cleanEmail,
    salt,
    hash,
    createdAt: new Date().toISOString(),
  }

  writeJsonStorage(USERS_KEY, [...users, newUser])

  const session = {
    name: cleanName,
    email: cleanEmail,
    signedInAt: new Date().toISOString(),
  }
  writeJsonStorage(SESSION_KEY, session)
  return session
}

export async function loginUser({ email, password }) {
  const cleanEmail = String(email || '').trim().toLowerCase()
  const rawPassword = String(password || '')

  if (!validateEmail(cleanEmail) || !rawPassword) {
    throw new Error('Incorrect email or password')
  }

  ensureWebCrypto()
  const users = getUsers()
  const found = users.find(
    (u) => String(u.email || '').toLowerCase() === cleanEmail
  )
  if (!found || !found.salt || !found.hash) {
    throw new Error('Incorrect email or password')
  }

  const saltBytes = base64ToBytes(found.salt)
  const candidateHash = await hashPassword(rawPassword, saltBytes)
  if (candidateHash !== found.hash) {
    throw new Error('Incorrect email or password')
  }

  const session = {
    name: found.name,
    email: found.email,
    signedInAt: new Date().toISOString(),
  }
  writeJsonStorage(SESSION_KEY, session)
  return session
}

export function logoutUser() {
  try {
    window.localStorage.removeItem(SESSION_KEY)
  } catch {
    // ignore
  }
}
