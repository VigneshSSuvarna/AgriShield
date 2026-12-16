import { CAPABILITY_ROWS } from '../data/content'
import { useReveal } from '../hooks/useReveal'

export function CapabilityList({ reducedMotion }) {
  const [sectionRef, visible] = useReveal({ threshold: 0.15, disabled: reducedMotion })

  return (
    <section
      id="engines"
      ref={sectionRef}
      className="border-b border-rule bg-paper px-4 py-20 sm:px-6 sm:py-28"
    >
      <div className="mx-auto max-w-6xl">
        <div
          className={`ag-reveal-item border-b border-rule pb-6 ${
            visible ? 'is-visible' : ''
          }`}
        >
          <p className="font-mono text-xs font-medium uppercase tracking-[0.2em] text-accent">
            CORE ENGINES
          </p>
          <h2 className="mt-2 font-serif text-3xl font-semibold text-ink sm:text-4xl">
            Every step is inspectable.
          </h2>
        </div>

        <div className="divide-y divide-rule">
          {CAPABILITY_ROWS.map((row, idx) => (
            <div
              key={row.number}
              style={{
                transitionDelay: reducedMotion ? '0ms' : `${idx * 80}ms`,
              }}
              tabIndex={0}
              className={`ag-reveal-item group relative grid items-baseline gap-4 py-7 transition-transform duration-[400ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:translate-x-2 focus-visible:translate-x-2 md:grid-cols-12 ${
                visible ? 'is-visible' : ''
              }`}
            >
              <div className="flex items-baseline gap-4 md:col-span-4">
                <span className="font-mono text-xs text-ink-faint">
                  {row.number}
                </span>
                <h3 className="font-serif text-2xl font-semibold text-ink">
                  {row.name}
                </h3>
              </div>

              <p className="text-sm leading-relaxed text-ink-muted md:col-span-6 sm:text-base">
                {row.summary}
              </p>

              <div className="flex items-center justify-between md:col-span-2 md:justify-end md:gap-4">
                <span className="font-mono text-[11px] uppercase tracking-wider text-ink-faint">
                  {row.tag}
                </span>
                <span
                  aria-hidden="true"
                  className="text-accent opacity-0 transition-all duration-[400ms] ease-[cubic-bezier(0.16,1,0.3,1)] group-hover:translate-x-1 group-hover:opacity-100 group-focus-visible:opacity-100"
                >
                  →
                </span>
              </div>

              <span
                aria-hidden="true"
                className="ag-row-underline pointer-events-none absolute inset-x-0 bottom-0 h-px bg-accent"
              />
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
