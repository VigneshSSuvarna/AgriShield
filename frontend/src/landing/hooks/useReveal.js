import { useEffect, useRef, useState } from 'react'

export function useReveal({ threshold = 0.15, disabled = false } = {}) {
  const ref = useRef(null)
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    if (disabled) {
      return undefined
    }
    const el = ref.current
    if (!el || typeof IntersectionObserver === 'undefined') {
      return undefined
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true)
          observer.disconnect()
        }
      },
      { threshold }
    )

    observer.observe(el)
    return () => observer.disconnect()
  }, [threshold, disabled])

  return [ref, disabled || visible]
}
