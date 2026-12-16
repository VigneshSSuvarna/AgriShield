import { useEffect, useRef, useState } from 'react'
import { FEATURE_TABS } from '../data/content'
import { useReveal } from '../hooks/useReveal'

function ConfidenceIllustration() {
  return (
    <div className="flex h-full flex-col justify-between rounded border border-rule bg-paper p-6 sm:p-8">
      <div className="flex items-center justify-between border-b border-rule pb-3">
        <span className="font-mono text-[11px] uppercase tracking-wider text-ink-faint">
          CONFIDENCE GATE · ILLUSTRATIVE SAMPLE
        </span>
        <span className="rounded border border-caution/40 bg-caution-soft px-2.5 py-0.5 font-mono text-[11px] font-semibold uppercase text-caution">
          Uncertain
        </span>
      </div>

      <div className="my-6 space-y-5">
        <div>
          <div className="flex justify-between font-mono text-xs text-ink-muted">
            <span>Predicted score (below 75% gate)</span>
            <span className="font-semibold text-caution">61.2%</span>
          </div>
          <div className="relative mt-2 h-2.5 overflow-hidden rounded-full border border-rule bg-paper-alt">
            <div className="h-full w-[61.2%] rounded-full bg-caution" />
            <div
              className="absolute inset-y-0 left-[75%] w-0.5 bg-ink"
              title="75% confidence threshold"
            />
          </div>
          <div className="mt-1 flex justify-end pr-[21%] font-mono text-[10px] text-ink-faint">
            75% threshold
          </div>
        </div>

        <div className="rounded border border-rule bg-card p-4 text-sm text-ink-muted">
          <p className="font-medium text-ink">
            Non-leaf &amp; monochrome check
          </p>
          <p className="mt-1 text-xs leading-relaxed">
            Uploads without leaf structure or color variance are rejected before
            any disease advice is displayed.
          </p>
        </div>
      </div>

      <p className="font-mono text-[11px] text-ink-faint">
        Flagged as Uncertain · Retake prompt shown
      </p>
    </div>
  )
}

function SensorIllustration() {
  const sampleRules = [
    { id: 'R1', label: 'Nitrogen shortage', status: 'FALSE' },
    { id: 'R6', label: 'Soil acidity', status: 'TRUE' },
    { id: 'R9', label: 'Pathogen humidity-temp risk', status: 'TRUE' },
    { id: 'R10', label: 'Confirmed treatment flag', status: 'UNKNOWN' },
  ]

  return (
    <div className="flex h-full flex-col justify-between rounded border border-rule bg-paper p-6 sm:p-8">
      <div className="flex items-center justify-between border-b border-rule pb-3">
        <span className="font-mono text-[11px] uppercase tracking-wider text-ink-faint">
          TRUTH TABLE R1–R10 · ILLUSTRATIVE SAMPLE
        </span>
        <span className="font-mono text-[11px] text-healthy">8 SENSORS</span>
      </div>

      <div className="my-5 divide-y divide-rule rounded border border-rule bg-card">
        {sampleRules.map((rule) => (
          <div
            key={rule.id}
            className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
          >
            <div className="flex items-center gap-2.5">
              <span className="font-mono font-semibold text-accent">
                {rule.id}
              </span>
              <span className="text-ink">{rule.label}</span>
            </div>
            <span
              className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                rule.status === 'TRUE'
                  ? 'border-healthy/30 bg-healthy-soft text-healthy'
                  : rule.status === 'FALSE'
                    ? 'border-rule bg-paper-alt text-ink-muted'
                    : 'border-caution/30 bg-caution-soft text-caution'
              }`}
            >
              {rule.status}
            </span>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap gap-2 font-mono text-[10px] text-ink-faint">
        <span className="rounded border border-rule bg-card px-2 py-1">N / P / K</span>
        <span className="rounded border border-rule bg-card px-2 py-1">Soil pH</span>
        <span className="rounded border border-rule bg-card px-2 py-1">Temp · Humidity</span>
        <span className="rounded border border-rule bg-card px-2 py-1">Moisture · Rainfall</span>
      </div>
    </div>
  )
}

export function FeatureTabs({ reducedMotion }) {
  const [active, setActive] = useState(0)
  const [paused, setPaused] = useState(false)
  const touchStartX = useRef(null)
  const [sectionRef, visible] = useReveal({ threshold: 0.15, disabled: reducedMotion })

  const total = FEATURE_TABS.length
  const current = FEATURE_TABS[active]

  useEffect(() => {
    if (reducedMotion || paused) return undefined
    const id = setInterval(() => {
      setActive((prev) => (prev + 1) % total)
    }, 8000)
    return () => clearInterval(id)
  }, [active, paused, reducedMotion, total])

  function prevSlide() {
    setActive((prev) => (prev - 1 + total) % total)
  }

  function nextSlide() {
    setActive((prev) => (prev + 1) % total)
  }

  function onKeyDown(e) {
    if (e.key === 'ArrowRight') {
      e.preventDefault()
      nextSlide()
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault()
      prevSlide()
    }
  }

  function onTouchStart(e) {
    touchStartX.current = e.touches[0]?.clientX ?? null
  }

  function onTouchEnd(e) {
    if (touchStartX.current === null) return
    const endX = e.changedTouches[0]?.clientX ?? touchStartX.current
    const diff = endX - touchStartX.current
    touchStartX.current = null
    if (Math.abs(diff) > 45) {
      if (diff < 0) nextSlide()
      else prevSlide()
    }
  }

  return (
    <section
      id="features"
      ref={sectionRef}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className={`border-b border-rule bg-paper-alt/55 px-4 py-20 sm:px-6 sm:py-28 ${
        paused ? 'ag-tab-carousel-paused' : ''
      }`}
    >
      <div
        className={`ag-reveal-item mx-auto max-w-6xl ${visible ? 'is-visible' : ''}`}
      >
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-rule pb-5">
          <div>
            <p className="font-mono text-xs font-medium uppercase tracking-[0.2em] text-accent">
              SYSTEM ARCHITECTURE
            </p>
            <h2 className="mt-2 font-serif text-3xl font-semibold text-ink sm:text-4xl">
              Five layers of evidence.
            </h2>
          </div>

          <div className="flex items-center gap-3">
            <span className="font-mono text-xs font-medium text-ink-muted">
              {String(active + 1).padStart(2, '0')} / {String(total).padStart(2, '0')}
            </span>

            <div className="flex gap-1.5">
              <button
                type="button"
                onClick={prevSlide}
                aria-label="Previous feature"
                className="inline-flex h-9 w-9 items-center justify-center rounded border border-rule-strong bg-card text-ink transition-colors duration-300 hover:border-ink"
              >
                ←
              </button>
              <button
                type="button"
                onClick={nextSlide}
                aria-label="Next feature"
                className="inline-flex h-9 w-9 items-center justify-center rounded border border-rule-strong bg-card text-ink transition-colors duration-300 hover:border-ink"
              >
                →
              </button>
            </div>
          </div>
        </div>

        <div
          role="tablist"
          aria-label="AgriShield feature tabs"
          onKeyDown={onKeyDown}
          className="mt-6 flex gap-2 overflow-x-auto pb-2"
        >
          {FEATURE_TABS.map((tab, idx) => {
            const isSelected = idx === active
            return (
              <button
                key={tab.id}
                role="tab"
                id={`tab-${tab.id}`}
                aria-selected={isSelected}
                aria-controls={`panel-${tab.id}`}
                tabIndex={isSelected ? 0 : -1}
                onClick={() => setActive(idx)}
                className={`relative shrink-0 rounded-t px-4 py-3 text-left text-sm font-medium transition-colors duration-300 ${
                  isSelected
                    ? 'bg-card text-ink'
                    : 'text-ink-muted hover:bg-card/50 hover:text-ink'
                }`}
              >
                <span className="mr-2 font-mono text-[11px] text-ink-faint">
                  0{idx + 1}
                </span>
                <span>{tab.label}</span>
                {isSelected && (
                  <span
                    key={`${tab.id}-${active}`}
                    className="ag-tab-progress-bar absolute inset-x-0 bottom-0 h-0.5 bg-accent"
                  />
                )}
              </button>
            )
          })}
        </div>

        <div
          role="tabpanel"
          id={`panel-${current.id}`}
          aria-labelledby={`tab-${current.id}`}
          onTouchStart={onTouchStart}
          onTouchEnd={onTouchEnd}
          className="mt-2 grid items-stretch gap-6 rounded-b rounded-tr border border-rule bg-card p-6 sm:p-10 lg:grid-cols-12"
        >
          <div className="flex flex-col justify-between lg:col-span-6">
            <div>
              <p className="font-mono text-xs font-medium uppercase tracking-[0.18em] text-accent">
                {current.eyebrow}
              </p>

              <h3 className="mt-4 font-serif text-2xl font-semibold leading-snug text-ink sm:text-3xl">
                {current.title}
              </h3>

              <p className="mt-4 text-base leading-relaxed text-ink-muted">
                {current.description}
              </p>
            </div>

            <p className="mt-8 border-t border-rule pt-4 font-mono text-xs text-ink-faint">
              {current.caption}
            </p>
          </div>

          <div className="lg:col-span-6">
            {current.visualType === 'confidence' && <ConfidenceIllustration />}
            {current.visualType === 'sensors' && <SensorIllustration />}
            {(current.visualType === 'photo' || current.visualType === 'gradcam') && (
              <div className="relative h-72 overflow-hidden rounded border border-rule bg-paper sm:h-80">
                <img
                  src={current.image}
                  alt={current.imageAlt}
                  className="h-full w-full object-cover"
                />
                {current.visualType === 'gradcam' && (
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-0"
                    style={{
                      background:
                        'radial-gradient(circle at 58% 48%, rgba(184,80,43,0.62) 0%, rgba(154,99,21,0.34) 24%, rgba(14,26,18,0.1) 58%)',
                    }}
                  />
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
