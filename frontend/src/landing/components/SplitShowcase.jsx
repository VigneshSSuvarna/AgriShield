import { useRef } from 'react'
import { SHOWCASE_CONTENT } from '../data/content'
import { useReveal } from '../hooks/useReveal'
import { useScrollProgress } from '../hooks/useScrollProgress'

export function SplitShowcase({ reducedMotion }) {
  const sectionRef = useRef(null)
  const progress = useScrollProgress(sectionRef, { disabled: reducedMotion })
  const [revealRef, visible] = useReveal({ threshold: 0.15, disabled: reducedMotion })

  const imageOffset = reducedMotion ? 0 : (progress - 0.5) * -36
  const cardOffset = reducedMotion ? 0 : (progress - 0.5) * 20

  return (
    <section
      id="showcase"
      ref={sectionRef}
      className="border-b border-rule bg-paper-alt/45 px-4 py-24 sm:px-6 sm:py-32"
    >
      <div
        ref={revealRef}
        className={`ag-reveal-item mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-12 ${
          visible ? 'is-visible' : ''
        }`}
      >
        <div className="lg:col-span-5">
          <p className="font-mono text-xs font-medium uppercase tracking-[0.2em] text-accent">
            {SHOWCASE_CONTENT.eyebrow}
          </p>

          <h2 className="mt-4 font-serif text-3xl font-semibold leading-tight text-ink sm:text-5xl">
            {SHOWCASE_CONTENT.title}
          </h2>

          <p className="mt-6 text-base leading-relaxed text-ink-muted sm:text-lg">
            {SHOWCASE_CONTENT.body}
          </p>
        </div>

        <div className="relative lg:col-span-7">
          <div
            className="overflow-hidden rounded border border-rule bg-card"
            style={{
              transform: reducedMotion
                ? undefined
                : `translate3d(0, ${imageOffset}px, 0)`,
            }}
          >
            <img
              src={SHOWCASE_CONTENT.image}
              alt={SHOWCASE_CONTENT.imageAlt}
              className="h-80 w-full object-cover sm:h-[26rem]"
            />
          </div>

          <aside
            aria-label="Illustrative diagnosis card"
            style={{
              transform: reducedMotion
                ? 'rotate(-1.5deg)'
                : `translate3d(0, ${cardOffset}px, 0) rotate(-1.5deg)`,
            }}
            className="mt-4 rounded border border-rule-strong bg-card p-5 shadow-md sm:absolute sm:-bottom-8 sm:left-6 sm:mt-0 sm:w-80"
          >
            <div className="flex items-center justify-between border-b border-rule pb-2.5">
              <span className="font-mono text-[10px] uppercase tracking-wider text-ink-faint">
                {SHOWCASE_CONTENT.card.eyebrow}
              </span>
              <span className="rounded border border-disease/30 bg-disease-soft px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-disease">
                {SHOWCASE_CONTENT.card.status}
              </span>
            </div>

            <p className="mt-3 font-mono text-[11px] uppercase tracking-wider text-ink-muted">
              {SHOWCASE_CONTENT.card.crop}
            </p>
            <p className="font-serif text-2xl font-semibold text-ink">
              {SHOWCASE_CONTENT.card.condition}
            </p>

            <div className="mt-4">
              <div className="flex items-baseline justify-between font-mono text-xs">
                <span className="text-ink-muted">Confidence</span>
                <span className="font-semibold text-ink">
                  {SHOWCASE_CONTENT.card.confidence}
                </span>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-paper-alt">
                <div className="h-full w-[88.4%] rounded-full bg-accent" />
              </div>
            </div>

            <p className="mt-3 font-mono text-[11px] text-ink-faint">
              {SHOWCASE_CONTENT.card.note}
            </p>
          </aside>
        </div>
      </div>
    </section>
  )
}
