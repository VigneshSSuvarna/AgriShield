import { useReveal } from '../hooks/useReveal'

export function CtaTiles({ onGetStarted, reducedMotion }) {
  const [sectionRef, visible] = useReveal({ threshold: 0.15, disabled: reducedMotion })

  return (
    <section
      ref={sectionRef}
      className="bg-[#0E1A12] px-4 py-20 text-paper sm:px-6 sm:py-28"
    >
      <div className="mx-auto grid max-w-6xl gap-6 md:grid-cols-2">
        <button
          type="button"
          onClick={onGetStarted}
          className={`ag-reveal-item group flex flex-col justify-between rounded border border-[#243B2B] bg-accent p-8 text-left text-card transition-colors duration-[400ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:bg-accent-hover sm:p-10 ${
            visible ? 'is-visible' : ''
          }`}
        >
          <div>
            <p className="font-mono text-xs uppercase tracking-[0.2em] text-card/80">
              01 / LEAF ANALYSIS
            </p>
            <h2 className="mt-4 font-serif text-3xl font-semibold sm:text-4xl">
              Get Started
            </h2>
            <p className="mt-3 max-w-md text-sm leading-relaxed text-card/85 sm:text-base">
              Upload or capture a Tomato, Potato, or Corn leaf photograph for
              real-time classification, Grad-CAM attribution, and optional
              sensor rules.
            </p>
          </div>

          <span className="mt-8 inline-flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-widest">
            Launch AgriShield
            <span
              aria-hidden="true"
              className="transition-transform duration-[400ms] ease-[cubic-bezier(0.16,1,0.3,1)] group-hover:translate-x-1.5"
            >
              →
            </span>
          </span>
        </button>

        <button
          type="button"
          onClick={onGetStarted}
          style={{ transitionDelay: reducedMotion ? '0ms' : '80ms' }}
          className={`ag-reveal-item group flex flex-col justify-between rounded border border-[#243B2B] bg-[#14261A] p-8 text-left text-paper transition-colors duration-[400ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-paper/45 sm:p-10 ${
            visible ? 'is-visible' : ''
          }`}
        >
          <div>
            <p className="font-mono text-xs uppercase tracking-[0.2em] text-paper/60">
              02 / REFERENCE GUIDE
            </p>
            <h2 className="mt-4 font-serif text-3xl font-semibold sm:text-4xl">
              Browse the Disease Library
            </h2>
            <p className="mt-3 max-w-md text-sm leading-relaxed text-paper/75 sm:text-base">
              Explore symptoms, causes, and field management guidance across all
              9 supported Tomato, Potato, and Corn classes.
            </p>
          </div>

          <span className="mt-8 inline-flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-widest text-paper/90">
            Open Field Guide
            <span
              aria-hidden="true"
              className="transition-transform duration-[400ms] ease-[cubic-bezier(0.16,1,0.3,1)] group-hover:translate-x-1.5"
            >
              →
            </span>
          </span>
        </button>
      </div>
    </section>
  )
}
