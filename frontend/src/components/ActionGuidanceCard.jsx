import { useEffect, useMemo, useState } from 'react'

// Only present recommendations supplied by the diagnosis API or disease catalogue.
// Generic follow-up reminders are explicitly distinguished from treatment guidance.
function toItems(value) {
  if (value == null || value === false) return []
  if (Array.isArray(value)) return value.flatMap(toItems)
  if (typeof value === 'string') {
    return value.split(/\r?\n/).map((line) => line.replace(/^\s*[-*•\d.)]+\s*/, '').trim()).filter(Boolean)
  }
  if (typeof value === 'object') {
    for (const key of ['actions', 'items', 'steps', 'recommendations', 'guidance']) {
      if (value[key] != null) return toItems(value[key])
    }
    const title = typeof value.title === 'string' ? value.title.trim() : ''
    const detail = [value.description, value.text, value.message, value.instruction]
      .find((part) => typeof part === 'string' && part.trim())
    if (title && detail && title !== detail) return [`${title}: ${detail.trim()}`]
    if (typeof detail === 'string') return [detail.trim()]
    if (title) return [title]
    return []
  }
  return []
}

function firstItems(...values) {
  for (const value of values) {
    const items = toItems(value)
    if (items.length) return [...new Set(items)]
  }
  return []
}

const GENERAL_FOLLOWUPS = [
  'Day 3 — take another photograph and record any visible changes',
  'Day 7 — compare your observations with the original scan',
  'Day 14 — document the condition and seek local advice if symptoms persist',
]

const STAGES = [
  { id: 'immediate', step: '01', title: 'Immediate actions', subtitle: 'First 48 hours' },
  { id: 'treatment', step: '02', title: 'Treatment & soil care', subtitle: 'Check locally approved options' },
  { id: 'monitoring', step: '03', title: '14-day monitoring', subtitle: 'Track changes over time' },
  { id: 'prevention', step: '04', title: 'Next-season prevention', subtitle: 'Reduce future risks' },
]

function ActionGuidanceCard({ diagnosis = {}, disease = null, recommendations = [] }) {
  const [checked, setChecked] = useState({})

  const stageRows = useMemo(() => {
    const plan = diagnosis?.action_plan || diagnosis?.actionPlan || diagnosis?.farmer_guidance || {}
    const record = plan && typeof plan === 'object' && !Array.isArray(plan) ? plan : {}
    const catalogue = disease && typeof disease === 'object' ? disease : {}

    const immediate = firstItems(
      record.immediate_actions, record.immediateActions, record.first_48_hours,
      record.containment, catalogue.immediate_actions, catalogue.immediateActions,
      catalogue.immediate, catalogue.containment,
    )
    const treatment = firstItems(
      record.treatment_and_soil, record.treatment_actions, record.treatment,
      record.soil_and_irrigation, record.targeted_treatment,
      catalogue.treatment_protocol, catalogue.treatment,
      catalogue.management, recommendations,
    )
    const monitoring = firstItems(
      record.monitoring_schedule, record.monitoring, record.follow_up,
      catalogue.monitoring_schedule, catalogue.monitoring, catalogue.follow_up,
    )
    const prevention = firstItems(
      record.prevention_tips, record.prevention, record.preventive_practices,
      catalogue.preventive_practices, catalogue.prevention_tips,
      catalogue.prevention, catalogue.preventiveMeasures,
    )

    return {
      immediate: { items: immediate, generic: false },
      treatment: { items: treatment, generic: false },
      monitoring: { items: monitoring.length ? monitoring : GENERAL_FOLLOWUPS, generic: !monitoring.length },
      prevention: { items: prevention, generic: false },
    }
  }, [diagnosis, disease, recommendations])

  useEffect(() => {
    // A new scan should not inherit the checkmarks from a previous diagnosis.
    setChecked({})
  }, [diagnosis])

  const total = STAGES.reduce((sum, stage) => sum + stageRows[stage.id].items.length, 0)
  const completed = STAGES.reduce((sum, stage) => (
    sum + stageRows[stage.id].items.filter((_, index) => checked[`${stage.id}-${index}`]).length
  ), 0)

  function toggleItem(key) {
    setChecked((current) => ({ ...current, [key]: !current[key] }))
  }

  return (
    <section data-action-guidance className="mt-8 rounded-lg border border-rule bg-card p-5 sm:p-8" aria-labelledby="farmer-guidance-heading">
      <style>{`@media print {
        [data-action-guidance] { break-inside: auto; box-shadow: none !important; }
        [data-action-guidance] .guidance-stage { break-inside: avoid; page-break-inside: avoid; }
        [data-action-guidance] .guidance-controls { display: none !important; }
        [data-action-guidance] input[type=checkbox] { accent-color: #334155; print-color-adjust: exact; }
      }`}</style>

      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-rule pb-5">
        <div>
          <p className="font-mono text-xs uppercase tracking-wider text-ink-faint">AgriShield / Next steps</p>
          <h2 id="farmer-guidance-heading" className="mt-2 font-serif text-xl font-semibold text-ink sm:text-2xl">
            Farmer Guidance Checklist
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted">
            Review the supplied recommendations, track follow-ups, and mark actions as you complete them.
          </p>
        </div>
        <div className="rounded-md border border-rule bg-paper-alt px-4 py-3 text-right">
          <div className="font-mono text-lg font-semibold text-ink" aria-live="polite">{completed} / {total}</div>
          <div className="text-xs text-ink-muted">Items checked</div>
        </div>
      </div>

      <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-paper-alt" role="progressbar"
        aria-label="Guidance checklist progress" aria-valuemin={0} aria-valuemax={total} aria-valuenow={completed}>
        <div className="h-full rounded-full bg-accent transition-all duration-200"
          style={{ width: `${total ? (completed / total) * 100 : 0}%` }} />
      </div>

      {diagnosis?.is_low_confidence && (
        <div role="note" className="mt-5 rounded-md border border-caution/30 bg-caution-soft p-4 text-sm text-ink">
          <strong>Low-confidence image prediction.</strong> Confirm the crop condition with a qualified local agronomist before deciding on treatment.
        </div>
      )}

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        {STAGES.map((stage) => {
          const { items, generic } = stageRows[stage.id]
          return (
            <div key={stage.id} className="guidance-stage rounded-lg border border-rule bg-paper p-4 sm:p-5">
              <div className="flex items-start gap-3 border-b border-rule pb-3">
                <span className="rounded border border-rule bg-paper-alt px-2 py-1 font-mono text-xs font-semibold text-ink-muted">{stage.step}</span>
                <div>
                  <h3 className="font-serif text-base font-semibold text-ink">{stage.title}</h3>
                  <p className="mt-0.5 text-xs text-ink-muted">{stage.subtitle}</p>
                </div>
              </div>

              {generic && (
                <p className="mt-3 text-xs text-ink-muted">
                  General tracking reminders; no disease-specific monitoring plan was supplied.
                </p>
              )}

              {items.length ? (
                <ul className="mt-4 space-y-3">
                  {items.map((item, index) => {
                    const id = `${stage.id}-${index}`
                    const done = Boolean(checked[id])
                    return (
                      <li key={id}>
                        <label className="flex cursor-pointer items-start gap-3 text-sm leading-relaxed text-ink">
                          <input type="checkbox" checked={done} onChange={() => toggleItem(id)}
                            className="mt-1 h-4 w-4 shrink-0 accent-accent" />
                          <span className={done ? 'text-ink-muted line-through' : ''}>{item}</span>
                        </label>
                      </li>
                    )
                  })}
                </ul>
              ) : (
                <p className="mt-4 rounded border border-rule bg-paper-alt p-3 text-sm text-ink-muted">
                  No disease-specific instructions are available for this stage yet.
                </p>
              )}
            </div>
          )
        })}
      </div>

      <div className="guidance-controls mt-5 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-ink-muted">Checkmarks are for this viewing session only; they are not saved in History.</p>
        <button type="button" onClick={() => setChecked({})}
          className="rounded border border-rule-strong bg-paper px-4 py-2 text-xs font-semibold text-ink hover:bg-paper-alt">
          Reset checkmarks
        </button>
      </div>

      <p className="mt-5 border-t border-rule pt-4 text-xs leading-relaxed text-ink-muted">
        This checklist organizes information provided by the diagnosis or disease library. It does not verify a diagnosis,
        prescribe pesticide doses, or override local treatment regulations. Consult a local agronomist or KVK before applying products.
      </p>
    </section>
  )
}

export default ActionGuidanceCard
