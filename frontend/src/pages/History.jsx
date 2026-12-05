import { useEffect, useState } from 'react'
import { getDiagnosisHistory } from '../services/api'
import MarkdownReport from '../components/MarkdownReport'
import ReportDownloads from '../components/ReportDownloads'

const ALLOWED_CROPS = ['tomato', 'potato', 'corn', 'maize']

function isAllowedThreeCropPrediction(prediction) {
  const normalized = String(prediction || '').toLowerCase()
  return ALLOWED_CROPS.some((crop) => normalized.includes(crop))
}

function History({ setPage }) {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedId, setSelectedId] = useState(null)

  useEffect(() => {
    const controller = new AbortController()

    async function loadHistory() {
      setLoading(true)
      setError('')
      try {
        const data = await getDiagnosisHistory(50, 0, {
          signal: controller.signal,
        })
        const allRows = Array.isArray(data?.items) ? data.items : []
        const rows = allRows.filter((item) =>
          isAllowedThreeCropPrediction(item?.prediction)
        )
        setItems(rows)
        if (rows.length > 0) {
          setSelectedId(rows[0].id)
        }
      } catch (err) {
        if (err?.name === 'CanceledError' || err?.code === 'ERR_CANCELED') {
          return
        }
        setError(err.message || 'Failed to load diagnosis history.')
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      }
    }

    loadHistory()
    return () => controller.abort()
  }, [])

  const activeItem = items.find((item) => item.id === selectedId) || null

  return (
    <main className="animate-page-enter mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">
      <div className="border-b border-rule pb-6">
        <p className="font-mono text-xs font-medium uppercase tracking-widest text-accent">
          AGRISHIELD / PERSISTED LOGS
        </p>
        <h1 className="mt-3 font-serif text-3xl font-semibold text-ink sm:text-4xl">
          Diagnosis History
        </h1>
        <p className="mt-2.5 text-base text-ink-muted">
          Recent Tomato, Potato, and Corn diagnoses stored in PostgreSQL.
        </p>
      </div>

      {loading && (
        <p className="mt-8 font-mono text-xs uppercase tracking-wider text-ink-muted">
          Loading saved diagnoses...
        </p>
      )}

      {!loading && error && (
        <div
          role="alert"
          className="mt-8 rounded border border-disease/30 border-l-4 border-l-disease bg-disease-soft px-4 py-3 text-sm font-medium text-disease"
        >
          {error}
        </div>
      )}

      {!loading && !error && items.length === 0 && (
        <div className="mt-8 rounded-lg border border-rule bg-card p-8 text-center">
          <p className="text-sm text-ink-muted">
            No Tomato, Potato, or Corn diagnosis records found yet.
          </p>
          <button
            type="button"
            onClick={() => setPage('detection')}
            className="mt-4 rounded-md bg-accent px-5 py-2.5 text-sm font-semibold text-card hover:bg-accent-hover"
          >
            Run a Diagnosis
          </button>
        </div>
      )}

      {!loading && !error && items.length > 0 && (
        <div className="mt-8 space-y-6">
          <div className="overflow-x-auto rounded-lg border border-rule bg-card">
            <table className="w-full min-w-[540px] border-collapse text-left text-sm">
              <thead className="border-b border-rule bg-paper-alt">
                <tr>
                  <th className="px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wider text-ink">
                    ID
                  </th>
                  <th className="px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wider text-ink">
                    Prediction
                  </th>
                  <th className="px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wider text-ink">
                    Timestamp
                  </th>
                  <th className="px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wider text-ink">
                    Report
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule">
                {items.map((row) => (
                  <tr
                    key={row.id}
                    className={row.id === selectedId ? 'bg-paper-alt/60' : ''}
                  >
                    <td className="px-4 py-3 font-mono text-xs text-ink-muted">
                      #{row.id}
                    </td>
                    <td className="px-4 py-3 font-medium text-ink">
                      {row.prediction}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-ink-muted">
                      {row.created_at
                        ? new Date(row.created_at).toLocaleString()
                        : 'â€”'}
                    </td>
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => setSelectedId(row.id)}
                        className="rounded border border-rule-strong bg-paper px-3 py-1 font-mono text-xs font-medium text-ink hover:bg-paper-alt"
                      >
                        {row.id === selectedId ? 'Viewing' : 'View Report'}
                      </button>
                      {row.markdown_report && (
                        <ReportDownloads
                          markdown={row.markdown_report}
                          isDemo={false}
                        />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {activeItem?.markdown_report && (
            <MarkdownReport
              markdown={activeItem.markdown_report}
              isDemo={false}
            />
          )}
        </div>
      )}
    </main>
  )
}

export default History
