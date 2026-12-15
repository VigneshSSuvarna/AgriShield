
export default function CounterfactualCard({
  counterfactuals = [],
}) {
  if (
    !Array.isArray(counterfactuals) ||
    counterfactuals.length === 0
  ) {
    return (
      <section className="rounded-lg border border-rule bg-card p-5 my-6">
        <h2 className="text-xl font-semibold">
          Counterfactual Remediation
        </h2>
        <p className="mt-2 text-sm">
          No numeric adjustment could be calculated from the
          available sensor thresholds.
        </p>
      </section>
    )
  }

  return (
    <section className="mt-8 rounded-lg border border-rule bg-card p-5 sm:p-8">
      <div className="border-b border-rule pb-4">
        <p className="font-mono text-xs uppercase tracking-wider text-ink-faint">
          Explainable AI / Feature 4
        </p>

        <h2 className="mt-2 font-serif text-xl font-semibold text-ink sm:text-2xl">
          Counterfactual Remediation
        </h2>

        <p className="mt-2 text-sm leading-relaxed text-ink-muted">
          Suggested numerical sensor targets that could clear
          specific agronomic risk conditions.
        </p>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-2">
        {counterfactuals.map((item, index) => (
          <article
            key={`${item.rule_id}-${item.feature}-${index}`}
            className="rounded-lg border border-rule bg-paper p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold text-ink">
                {item.feature}
              </h3>

              <span className="rounded border border-rule bg-paper-alt px-2 py-1 font-mono text-xs text-ink-muted">
                {item.rule_id}
              </span>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-3">
              <div className="rounded-md bg-paper-alt px-4 py-3">
                <p className="text-xs text-ink-muted">
                  Current
                </p>
                <p className="font-mono text-lg font-semibold text-ink">
                  {item.current_value}
                </p>
              </div>

              <span className="font-semibold text-accent">
                →
              </span>

              <div className="rounded-md bg-paper-alt px-4 py-3">
                <p className="text-xs text-ink-muted">
                  Target
                </p>
                <p className="font-mono text-lg font-semibold text-ink">
                  {item.target_value}
                </p>
              </div>
            </div>

            <p className="mt-3 text-sm text-ink-muted">
              Required change: <strong>{item.delta}</strong>{' '}
              {item.unit}
            </p>

            <p className="mt-2 text-xs text-ink-muted">
              {item.feasibility === 'weather_constrained'
                ? 'Weather-constrained adjustment'
                : 'Requires field verification'}
            </p>

            {item.note && (
              <p className="mt-3 border-t border-rule pt-3 text-sm leading-relaxed text-ink-muted">
                {item.note}
              </p>
            )}
          </article>
        ))}
      </div>

      <p className="mt-5 text-xs leading-relaxed text-ink-muted">
        These targets describe numerical rule conditions,
        not guaranteed changes to model predictions.
        Confirm all field adjustments with an agronomist.
        No pesticide or fertilizer dose is prescribed.
      </p>
    </section>
  )
}
