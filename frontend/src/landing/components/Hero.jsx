import { useEffect, useRef, useState } from 'react'
import { HERO_CONTENT, scrollToSection } from '../data/content'
import { useInViewport } from '../hooks/useInViewport'
import { useScrollProgress } from '../hooks/useScrollProgress'
import { HeroCanvas } from './HeroCanvas'

export function Hero({ onGetStarted, reducedMotion }) {
  const sectionRef = useRef(null)
  const inView = useInViewport(sectionRef, { threshold: 0.05 })
  const scrollProg = useScrollProgress(sectionRef, { disabled: reducedMotion })
  const [pairIdx, setPairIdx] = useState(0)
  const [lineVisible, setLineVisible] = useState(true)

  useEffect(() => {
    if (reducedMotion) {
      return undefined
    }

    let timeoutId = null
    const intervalId = setInterval(() => {
      setLineVisible(false)
      timeoutId = setTimeout(() => {
        setPairIdx((prev) => (prev + 1) % HERO_CONTENT.headlinePairs.length)
        setLineVisible(true)
      }, 650)
    }, 6500)

    return () => {
      clearInterval(intervalId)
      if (timeoutId) clearTimeout(timeoutId)
    }
  }, [reducedMotion])

  const effectivePairIdx = reducedMotion ? 0 : pairIdx
  const effectiveLineVisible = reducedMotion ? true : lineVisible
  const currentLines = HERO_CONTENT.headlinePairs[effectivePairIdx]
  const parallaxY = reducedMotion ? 0 : scrollProg * 48
  const shadeOpacity = reducedMotion ? 0.15 : 0.15 + scrollProg * 0.45

  return (
    <section
      id="top"
      ref={sectionRef}
      className="relative flex min-h-screen flex-col justify-between overflow-hidden bg-[#0E1A12] pt-28 text-paper"
    >
      <div
        className={`absolute inset-0 ${reducedMotion ? '' : 'ag-hero-settle'}`}
        style={{
          transform: reducedMotion ? undefined : `translate3d(0, ${parallaxY}px, 0)`,
        }}
      >
        <HeroCanvas inView={inView} reducedMotion={reducedMotion} />
      </div>

      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[#0E1A12] transition-opacity duration-300"
        style={{ opacity: shadeOpacity }}
      />

      <div className="relative z-10 mx-auto my-auto w-full max-w-6xl px-4 py-14 sm:px-6 sm:py-20">
        <p className="font-mono text-xs font-medium uppercase tracking-[0.2em] text-paper/70">
          {HERO_CONTENT.eyebrow}
        </p>

        <h1 className="mt-5 max-w-3xl font-serif text-5xl font-semibold leading-[1.03] tracking-tight text-paper sm:text-7xl lg:text-[5.25rem]">
          {currentLines.map((line, i) => (
            <span key={line} className="block overflow-hidden pb-1">
              <span
                style={{
                  transitionDelay: reducedMotion ? '0ms' : `${i * 110}ms`,
                }}
                className={`block transition-all duration-700 ease-[cubic-bezier(0.16,1,0.3,1)] ${
                  effectiveLineVisible
                    ? 'translate-y-0 opacity-100'
                    : 'translate-y-full opacity-0'
                }`}
              >
                {line}
              </span>
            </span>
          ))}
        </h1>

        <p className="mt-6 max-w-xl text-base leading-relaxed text-paper/80 sm:text-lg">
          {HERO_CONTENT.subcopy}
        </p>

        <div className="mt-9 flex flex-wrap items-center gap-4">
          <button
            type="button"
            onClick={onGetStarted}
            className="inline-flex items-center justify-center rounded bg-accent px-7 py-4 text-sm font-semibold text-card transition-colors duration-300 hover:bg-accent-hover sm:text-base"
          >
            {HERO_CONTENT.primaryCta}
          </button>

          <button
            type="button"
            onClick={() => scrollToSection('how-it-works', reducedMotion)}
            className="inline-flex items-center justify-center rounded border border-paper/30 px-6 py-4 text-sm font-medium text-paper transition-colors duration-300 hover:border-paper/70 hover:bg-[#14261A] sm:text-base"
          >
            {HERO_CONTENT.secondaryCta}
          </button>
        </div>
      </div>

      <div className="relative z-10 border-t border-[#243B2B] bg-[#0E1A12]/70 px-4 py-4 backdrop-blur-sm sm:px-6">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4">
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-paper/75">
            {HERO_CONTENT.bottomStrip}
          </p>
          <span className="hidden font-mono text-[11px] uppercase tracking-widest text-paper/50 sm:inline">
            GRAD-CAM · CONFIDENCE GUARD · R1–R10
          </span>
        </div>
      </div>
    </section>
  )
}
