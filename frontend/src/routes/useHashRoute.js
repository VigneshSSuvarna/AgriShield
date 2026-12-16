import { useCallback, useEffect, useState } from 'react'

const VALID_ROUTES = new Set(['/', '/login', '/register', '/app'])

function parseHashRoute() {
  if (typeof window === 'undefined') return '/'
  const raw = window.location.hash.replace(/^#/, '')
  const normalized = raw.startsWith('/') ? raw : `/${raw}`
  if (!raw || !VALID_ROUTES.has(normalized)) {
    return '/'
  }
  return normalized
}

export function useHashRoute() {
  const [route, setRoute] = useState(() => parseHashRoute())

  useEffect(() => {
    function onHashChange() {
      setRoute(parseHashRoute())
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  const navigate = useCallback((targetRoute, { replace = false } = {}) => {
    const clean = VALID_ROUTES.has(targetRoute) ? targetRoute : '/'
    const targetHash = `#${clean}`
    if (window.location.hash !== targetHash) {
      if (replace) {
        window.history.replaceState(null, '', targetHash)
        setRoute(clean)
      } else {
        window.location.hash = targetHash
      }
    } else {
      setRoute(clean)
    }
    window.scrollTo(0, 0)
  }, [])

  return { route, navigate }
}
