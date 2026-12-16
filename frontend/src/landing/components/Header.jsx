import { useEffect, useRef, useState } from 'react'
import { ANNOUNCEMENT, scrollToSection } from '../data/content'
import { NavOverlay } from './NavOverlay'

export function Header({ onGetStarted, reducedMotion }) {
  const [showAnnouncement, setShowAnnouncement] = useState(true)
  const [scrolled, setScrolled] = useState(false)
  const [hidden, setHidden] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const lastScrollY = useRef(0)

  useEffect(() => {
    let rafId = null

    function onScroll() {
      if (rafId !== null) return
      rafId = window.requestAnimationFrame(() => {
        rafId = null
        const y = window.scrollY
        const isPastHero = y > 72
        setScrolled(isPastHero)

        if (y > 140 && y > lastScrollY.current + 6) {
          setHidden(true)
        } else if (y < lastScrollY.current - 6 || y <= 140) {
          setHidden(false)
        }
        lastScrollY.current = y
      })
    }

    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId)
      window.removeEventListener('scroll', onScroll)
    }
  }, [])

  return (
    <>
      <div
        className={`fixed inset-x-0 top-0 z-50 transition-transform duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] ${
          hidden && !menuOpen ? '-translate-y-full' : 'translate-y-0'
        }`}
      >
        {showAnnouncement && (
          <div className="border-b border-[#243B2B]/60 bg-[#0E1A12] px-4 py-2 text-center text-paper">
            <div className="mx-auto flex max-w-6xl items-center justify-center gap-3">
              <p className="font-mono text-[11px] uppercase tracking-widest text-paper/85">
                {ANNOUNCEMENT}
              </p>
              <button
                type="button"
                onClick={() => setShowAnnouncement(false)}
                aria-label="Dismiss announcement"
                className="rounded px-1.5 py-0.5 font-mono text-xs text-paper/60 transition-colors duration-200 hover:text-paper"
              >
                Ã—
              </button>
            </div>
          </div>
        )}

        <header
          className={`transition-colors duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] ${
            scrolled
              ? 'border-b border-rule/80 bg-paper/85 text-ink backdrop-blur-md'
              : 'border-b border-transparent bg-transparent text-paper'
          }`}
        >
          <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
            <button
              type="button"
              onClick={() => scrollToSection('top', reducedMotion)}
              className="inline-flex items-center gap-2.5 rounded py-1 transition-opacity duration-300 hover:opacity-85"
            >
              <span className="text-accent">
                <img src="/agrishield-logo.webp" alt="AgriShield Logo" className="h-8 w-8 object-contain" />
              </span>
              <span className="font-serif text-xl font-semibold tracking-tight sm:text-2xl">
                AgriShield
              </span>
            </button>

            <div className="flex items-center gap-2.5 sm:gap-3">
              <button
                type="button"
                onClick={onGetStarted}
                className="inline-flex items-center rounded bg-accent px-4 py-2 text-xs font-semibold text-card transition-colors duration-300 hover:bg-accent-hover sm:px-5 sm:text-sm"
              >
                Get Started
              </button>

              <button
                type="button"
                onClick={() => setMenuOpen(true)}
                aria-label="Open navigation menu"
                aria-expanded={menuOpen}
                className={`inline-flex items-center gap-2 rounded border px-3.5 py-2 font-mono text-xs uppercase tracking-widest transition-colors duration-300 ${
                  scrolled
                    ? 'border-rule-strong text-ink hover:border-ink'
                    : 'border-paper/30 text-paper hover:border-paper/70'
                }`}
              >
                <span>Menu</span>
                <span aria-hidden="true" className="flex flex-col gap-1">
                  <span className="block h-px w-3.5 bg-current" />
                  <span className="block h-px w-3.5 bg-current" />
                </span>
              </button>
            </div>
          </div>
        </header>
      </div>

      <NavOverlay
        open={menuOpen}
        onClose={() => setMenuOpen(false)}
        onGetStarted={onGetStarted}
        reducedMotion={reducedMotion}
      />
    </>
  )
}

