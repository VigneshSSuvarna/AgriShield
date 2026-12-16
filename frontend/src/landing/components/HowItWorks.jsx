import { useRef } from 'react'
import { HOW_IT_WORKS_STEPS } from '../data/content'
import { useReveal } from '../hooks/useReveal'
import { useScrollProgress } from '../hooks/useScrollProgress'

export function HowItWorks({ reducedMotion }) {
  const sectionRef = useRef(null)
  const progress = useScrollProgress(sectionRef, { disabled: reducedMotion })
  const [revealRef, visible] = useReveal({ threshold: 0.15, disabled: reducedMotion })

  const lineScale = reducedMotion ? 1 : Math.min(1, Math.max(0.08, progress * 1.25))

  return (
    <section
      id="how-it-works"
      ref={sectionRef}
      className="border-b border-rule bg-paper px-4 py-20 sm:px-6 sm:py-28"
    >
      <div ref={revealRef} className="mx-auto max-w-6xl">
        <div
          className={`ag-reveal-item ${visible ? 'is-visible' : ''}`}
        >
          <p className="font-mono text-xs font-medium uppercase tracking-[0.2em] text-accent">
            WORKFLOW
          </p>
          <h2 className="mt-2 font-serif text-3xl font-semibold text-ink sm:text-4xl">
            How it works.
          </h2>
        </div>

        <div className="relative mt-10 hidden h-px w-full bg-rule md:block">
          <div
            className="h-full origin-left bg-accent transition-transform duration-150"
            style={{ transform: `scaleX(${lineScale})` }}
          />
        </div>

        <div className="mt-8 grid gap-8 md:grid-cols-3 md:gap-10">
          {HOW_IT_WORKS_STEPS.map((step, idx) => (
            <article
              key={step.number}
              style={{
                transitionDelay: reducedMotion ? '0ms' : `${idx * 80}ms`,
              }}
              className={`ag-reveal-item border-l border-rule pl-5 md:border-l-0 md:pl-0 ${
                visible ? 'is-visible' : ''
              }`}
            >
              <span className="font-serif text-4xl font-semibold text-accent">
                {step.number}
              </span>
              <h3 className="mt-3 font-serif text-2xl font-semibold text-ink">
                {step.title}
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted sm:text-base">
                {step.description}
              </p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}
