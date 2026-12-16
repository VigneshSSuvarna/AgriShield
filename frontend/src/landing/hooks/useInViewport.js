import { useEffect, useState } from 'react'

export function useInViewport(ref, options = { threshold: 0.05 }) {
  const { threshold = 0.05, rootMargin = '0px' } = options
  const [inView, setInView] = useState(true)

  useEffect(() => {
    const el = ref.current
    if (!el || typeof IntersectionObserver === 'undefined') return undefined

    const observer = new IntersectionObserver(
      ([entry]) => {
        setInView(entry.isIntersecting)
      },
      { threshold, rootMargin }
    )

    observer.observe(el)
    return () => observer.disconnect()
  }, [ref, threshold, rootMargin])

  return inView
}
