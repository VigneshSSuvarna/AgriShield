
import { evaluateImageRules } from '../utils/imageRules'

function ImageRulePanel({
  prediction,
  heatmap = null,
  isDemo = false,
}) {
  const { rules } = evaluateImageRules(prediction, heatmap)

  const triggeredCount = rules.filter(
    (rule) => rule.triggered
  ).length

  return (
    <section className="mt-8 rounded-lg border border-rule bg-card p-5 sm:p-7">
      {/* Section heading */}
      <div className="border-b border-rule pb-4">
        <h2 className="font-serif text-xl font-semibold text-ink">
          Rule-Based Reasoning and Truth Table
        </h2>

        <p className="mt-2 text-sm leading-relaxed text-ink-muted">
          Deterministic IF-THEN rules evaluate the CNN
          prediction, confidence, disease knowledge and
          available image explanation.
        </p>
      </div>

      {/* Demo mode notice */}
      {isDemo && (
        <p
          role="status"
          className="mt-4 rounded-md bg-paper-alt p-3 text-sm text-ink-muted"
        >
          Demonstration mode: these rules are evaluated
          using a sample prediction, not a real AI diagnosis.
        </p>
      )}

      {/* Rules summary */}
      <div className="mt-5 rounded-md bg-paper-alt p-4">
        <p className="font-mono text-xs uppercase tracking-wider text-ink-muted">
          Rules Triggered
        </p>

        <p className="mt-2 font-serif text-2xl font-semibold text-ink">
          {triggeredCount} / {rules.length}
        </p>

        <p className="mt-2 text-sm text-ink-muted">
          Rules are evaluated based on the available
          image classification results.
        </p>
      </div>

      {/* Interactive-style truth table display */}
      <div className="mt-6 overflow-x-auto rounded-md border border-rule">
        <table className="w-full min-w-[600px] text-left text-sm">
          <thead className="bg-paper-alt text-ink">
            <tr>
              <th
                scope="col"
                className="px-4 py-3 font-semibold"
              >
                Rule
              </th>

              <th
                scope="col"
                className="px-4 py-3 font-semibold"
              >
                IF Condition
              </th>

              <th
                scope="col"
                className="px-4 py-3 font-semibold"
              >
                Result
              </th>

              <th
                scope="col"
                className="px-4 py-3 font-semibold"
              >
                THEN Decision
              </th>
            </tr>
          </thead>

          <tbody>
            {rules.map((rule) => (
              <tr
                key={rule.id}
                className="border-t border-rule"
              >
                <td className="px-4 py-3 font-mono font-medium text-ink">
                  {rule.id}
                </td>

                <td className="px-4 py-3 text-ink-muted">
                  {rule.condition}
                </td>

                <td className="px-4 py-3">
                  <span
                    className={
                      rule.triggered
                        ? 'font-semibold text-healthy'
                        : 'text-ink-faint'
                    }
                  >
                    {rule.triggered ? 'TRUE' : 'FALSE'}
                  </span>
                </td>

                <td className="px-4 py-3 text-ink-muted">
                  {rule.triggered
                    ? rule.decision
                    : 'Not triggered'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Reasoning explanation */}
      <div className="mt-5 rounded-md border border-rule bg-paper-alt p-4">
        <h3 className="font-serif text-base font-semibold text-ink">
          How Rule-Based Reasoning Works
        </h3>

        <p className="mt-2 text-sm leading-relaxed text-ink-muted">
          The system evaluates predefined logical
          conditions using the CNN prediction and
          available image-analysis information.
          Each rule returns TRUE or FALSE and
          determines whether its corresponding
          decision should be applied.
        </p>

        <p className="mt-3 text-sm leading-relaxed text-ink-muted">
          This reasoning system operates entirely
          through software and does not require
          sensors or external hardware.
        </p>
      </div>

      {/* Confidence disclaimer */}
      <p className="mt-5 text-xs leading-relaxed text-ink-faint">
        The 70% confidence threshold is a demonstration
        setting, not a scientifically validated measure
        of diagnostic reliability. Rule evaluation does
        not independently confirm that the CNN prediction
        is correct.
      </p>
    </section>
  )
}

export default ImageRulePanel
