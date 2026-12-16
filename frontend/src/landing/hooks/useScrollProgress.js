import { useEffect, useRef, useState } from 'react'

export function useScrollProgress(ref, { disabled = false } = {}) {
  const [progress, setProgress] = useState(0)
  const metricsRef = useRef({ top: 0, height: 1, viewportH: 800 })

  useEffect(() => {
    if (disabled) {
      return undefined
    }

    let rafId = null

    function measure() {
      const el = ref.current
      if (!el) return
      const rect = el.getBoundingClientRect()
      metricsRef.current = {
        top: rect.top + window.scrollY,
        height: Math.max(1, rect.height),
        viewportH: window.innerHeight || 800,
      }
    }

    function update() {
      rafId = null
      const { top, height, viewportH } = metricsRef.current
      const start = top - viewportH * 0.85
      const end = top + height * 0.65 - viewportH * 0.35
      const span = Math.max(1, end - start)
      const raw = (window.scrollY - start) / span
      const clamped = Math.max(0, Math.min(1, raw))
      setProgress(clamped)
    }

    function onScroll() {
      if (rafId === null) {
        rafId = window.requestAnimationFrame(update)
      }
    }

    function onResize() {
      measure()
      onScroll()
    }

    measure()
    update()

    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onResize, { passive: true })

    return () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onResize)
    }
  }, [ref, disabled])

  return disabled ? 1 : progress
}
