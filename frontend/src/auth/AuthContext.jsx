import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import {
  fetchCurrentSession,
  getSession,
  loginUser,
  logoutUser,
  registerUser,
} from './authStore'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => getSession())
  const [loading, setLoading] = useState(() => Boolean(getSession()?.token))

  const refreshUser = useCallback(async () => {
    const existing = getSession()
    if (!existing?.token) {
      setUser(null)
      setLoading(false)
      return null
    }

    setLoading(true)
    try {
      const verified = await fetchCurrentSession()
      setUser(verified)
      return verified
    } catch {
      logoutUser()
      setUser(null)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const existing = getSession()
    if (!existing?.token) return undefined

    let active = true
    ;(async () => {
      try {
        const verified = await fetchCurrentSession()
        if (active) {
          setUser(verified)
        }
      } catch {
        logoutUser()
        if (active) {
          setUser(null)
        }
      } finally {
        if (active) {
          setLoading(false)
        }
      }
    })()

    return () => {
      active = false
    }
  }, [])

  const login = useCallback(async (credentials) => {
    const session = await loginUser(credentials)
    setUser(session)
    return session
  }, [])

  const register = useCallback(async (details) => {
    const created = await registerUser(details)
    logoutUser()
    setUser(null)
    return created
  }, [])

  const logout = useCallback(() => {
    logoutUser()
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider
      value={{
        user,
        token: user?.token || '',
        isAuthenticated: Boolean(user?.token),
        loading,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return ctx
}
