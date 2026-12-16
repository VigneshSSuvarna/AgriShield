import { createContext, useCallback, useContext, useState } from 'react'
import {
  getSession,
  loginUser,
  logoutUser,
  registerUser,
} from './authStore'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => getSession())

  const login = useCallback(async (credentials) => {
    const session = await loginUser(credentials)
    setUser(session)
    return session
  }, [])

  const register = useCallback(async (details) => {
    const session = await registerUser(details)
    setUser(session)
    return session
  }, [])

  const logout = useCallback(() => {
    logoutUser()
    setUser(null)
  }, [])

  return (
    <AuthContext.Provider value={{ user, login, register, logout }}>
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
