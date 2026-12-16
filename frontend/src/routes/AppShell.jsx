import { lazy, Suspense, useEffect } from 'react'
import App from '../App.jsx'
import { useAuth } from '../auth/AuthContext.jsx'
import Login from '../pages/Login.jsx'
import Register from '../pages/Register.jsx'
import { useHashRoute } from './useHashRoute.js'

const LandingPage = lazy(() => import('../landing/LandingPage.jsx'))

export function AppShell() {
  const { user, loading } = useAuth()
  const { route, navigate } = useHashRoute()

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [route])

  useEffect(() => {
    if (loading) return
    const currentHash = window.location.hash.replace(/^#/, '') || '/'
    if (!user && route === '/app' && currentHash === '/app') {
      navigate('/login', { replace: true })
    } else if (user && (route === '/login' || route === '/register')) {
      navigate('/app', { replace: true })
    }
  }, [user, loading, route, navigate])

  const effectiveRoute = loading
    ? route
    : !user && route === '/app'
      ? '/login'
      : user && (route === '/login' || route === '/register')
        ? '/app'
        : route

  function handleGetStarted() {
    navigate(user ? '/app' : '/login')
  }

  if (effectiveRoute === '/app') {
    return <App initialPage="detection" />
  }

  if (effectiveRoute === '/login') {
    return (
      <Login
        onSwitchToRegister={() => navigate('/register')}
        onBackToHome={() => navigate('/')}
      />
    )
  }

  if (effectiveRoute === '/register') {
    return (
      <Register
        onSwitchToLogin={() => navigate('/login')}
        onBackToHome={() => navigate('/')}
      />
    )
  }

  return (
    <Suspense fallback={<div className="min-h-screen bg-[#0E1A12]" />}>
      <LandingPage onGetStarted={handleGetStarted} />
    </Suspense>
  )
}
