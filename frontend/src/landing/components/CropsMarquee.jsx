import { CROPS_MARQUEE } from '../data/content'
import { useReveal } from '../hooks/useReveal'

function MarqueeCard({ item }) {
  const isHealthy = item.status === 'Healthy'
  return (
    <article className="mx-2.5 w-64 shrink-0 overflow-hidden rounded border border-rule bg-card sm:w-72">
      <div className="h-40 overflow-hidden bg-paper">
        <img
          src={item.image}
          alt={`${item.crop} — ${item.condition}`}
          className="h-full w-full object-cover"
          loading="lazy"
        />
      </div>
      <div className="p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="font-mono text-[11px] uppercase tracking-wider text-ink-muted">
            {item.crop}
          </span>
          <span
            className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${
              isHealthy
                ? 'border-healthy/30 bg-healthy-soft text-healthy'
                : 'border-disease/30 bg-disease-soft text-disease'
            }`}
          >
            {item.status}
          </span>
        </div>
        <h3 className="mt-1.5 font-serif text-lg font-semibold text-ink">
          {item.condition}
        </h3>
      </div>
    </article>
  )
}

export function CropsMarquee({ reducedMotion }) {
  const [sectionRef, visible] = useReveal({ threshold: 0.15, disabled: reducedMotion })

  return (
    <section
      id="crops"
      ref={sectionRef}
      className="border-b border-rule bg-paper-alt/55 py-20 sm:py-28"
    >
      <div
        className={`ag-reveal-item mx-auto max-w-6xl px-4 sm:px-6 ${
          visible ? 'is-visible' : ''
        }`}
      >
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-rule pb-5">
          <div>
            <p className="font-mono text-xs font-medium uppercase tracking-[0.2em] text-accent">
              SUPPORTED CLASSES
            </p>
            <h2 className="mt-2 font-serif text-3xl font-semibold text-ink sm:text-4xl">
              Three crops, nine conditions.
            </h2>
          </div>

          <p className="font-mono text-xs uppercase tracking-wider text-ink-faint">
            Hover to pause
          </p>
        </div>
      </div>

      {reducedMotion ? (
        <div className="mx-auto mt-10 grid max-w-6xl gap-4 px-4 sm:grid-cols-2 sm:px-6 lg:grid-cols-3">
          {CROPS_MARQUEE.map((item) => (
            <MarqueeCard key={`${item.crop}-${item.condition}`} item={item} />
          ))}
        </div>
      ) : (
        <div className="ag-marquee-root mt-10 overflow-hidden">
          <div className="ag-marquee-track">
            <div className="flex">
              {CROPS_MARQUEE.map((item) => (
                <MarqueeCard
                  key={`a-${item.crop}-${item.condition}`}
                  item={item}
                />
              ))}
            </div>
            <div className="flex" aria-hidden="true">
              {CROPS_MARQUEE.map((item) => (
                <MarqueeCard
                  key={`b-${item.crop}-${item.condition}`}
                  item={item}
                />
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
