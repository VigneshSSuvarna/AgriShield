import { useMemo, useRef } from 'react'
import { MANIFESTO_CONTENT } from '../data/content'
import { useScrollProgress } from '../hooks/useScrollProgress'

export function Manifesto({ reducedMotion }) {
  const sectionRef = useRef(null)
  const progress = useScrollProgress(sectionRef, { disabled: reducedMotion })
  const words = useMemo(() => MANIFESTO_CONTENT.text.split(' '), [])

  return (
    <section
      id="manifesto"
      ref={sectionRef}
      className="border-b border-rule bg-paper px-4 py-24 sm:px-6 sm:py-32"
    >
      <div className="mx-auto max-w-5xl">
        <p className="font-mono text-xs font-medium uppercase tracking-[0.2em] text-accent">
          {MANIFESTO_CONTENT.eyebrow}
        </p>

        <p className="mt-8 font-serif text-3xl font-medium leading-[1.22] tracking-tight text-ink sm:text-5xl">
          {words.map((word, idx) => {
            const wordThreshold = idx / words.length
            const local = reducedMotion
              ? 1
              : Math.max(
                  0.15,
                  Math.min(
                    1,
                    0.15 + ((progress - wordThreshold * 0.72) / 0.22) * 0.85
                  )
                )

            return (
              <span
                key={`${word}-${idx}`}
                style={{ opacity: local }}
                className="inline-block transition-opacity duration-150"
              >
                {word}
                {idx < words.length - 1 ? '\u00A0' : ''}
              </span>
            )
          })}
        </p>
      </div>
    </section>
  )
}
