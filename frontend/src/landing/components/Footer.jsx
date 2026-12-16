import { FOOTER_CONTENT, scrollToSection } from '../data/content'

export function Footer({ onGetStarted, reducedMotion }) {
  return (
    <footer className="border-t border-[#243B2B] bg-[#0E1A12] px-4 py-16 text-paper sm:px-6">
      <div className="mx-auto max-w-6xl">
        <div className="grid gap-10 border-b border-[#243B2B] pb-12 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <button
              type="button"
              onClick={() => scrollToSection('top', reducedMotion)}
              className="inline-flex items-center gap-2.5"
            >
              <span className="text-accent">
                <img src="/agrishield-logo.webp" alt="AgriShield Logo" className="h-8 w-8 object-contain" />
              </span>
              <span className="font-serif text-2xl font-semibold tracking-tight">
                AgriShield
              </span>
            </button>

            <p className="mt-4 max-w-sm text-sm leading-relaxed text-paper/75">
              {FOOTER_CONTENT.tagline}
            </p>

            <p className="mt-5 rounded border border-[#243B2B] bg-[#14261A] px-4 py-3 font-mono text-[11px] leading-relaxed text-paper/70">
              {FOOTER_CONTENT.limitations}
            </p>
          </div>

          <div className="grid gap-8 sm:grid-cols-3 lg:col-span-7">
            {FOOTER_CONTENT.columns.map((col) => (
              <div key={col.title}>
                <h3 className="font-mono text-xs font-semibold uppercase tracking-[0.18em] text-paper/55">
                  {col.title}
                </h3>
                <ul className="mt-4 space-y-2.5">
                  {col.links.map((link) => (
                    <li key={link.label}>
                      {link.action === 'start' ? (
                        <button
                          type="button"
                          onClick={onGetStarted}
                          className="text-sm text-paper/80 transition-colors duration-200 hover:text-accent"
                        >
                          {link.label}
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            scrollToSection(link.targetId, reducedMotion)
                          }
                          className="text-sm text-paper/80 transition-colors duration-200 hover:text-accent"
                        >
                          {link.label}
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-8 flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
          <p className="font-mono text-xs text-paper/55">
            {FOOTER_CONTENT.copyright}
          </p>
          <p className="font-mono text-[11px] uppercase tracking-widest text-paper/45">
            TOMATO Â· POTATO Â· CORN â€” 9 CLASSES
          </p>
        </div>
      </div>
    </footer>
  )
}

