import { useEffect, useState } from 'react'
import { getDiagnosisHistory, deleteDiagnosisHistoryItem, clearDiagnosisHistory } from '../services/api'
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
  const [deletingId, setDeletingId] = useState(null)
  const [clearingHistory, setClearingHistory] = useState(false)
  const [deleteError, setDeleteError] = useState('')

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

  async function handleDeleteItem(row) {
    if (deletingId !== null || clearingHistory) return
    if (!window.confirm(`Permanently delete diagnosis #${row.id} (${row.prediction})? This cannot be undone.`)) return

    // Prompt at deletion time only: the secret is never bundled in JavaScript or saved in browser storage.
    const adminKey = window.prompt('Enter the History admin key configured on Render:')
    if (!adminKey) return

    setDeleteError('')
    setDeletingId(row.id)
    try {
      await deleteDiagnosisHistoryItem(row.id, adminKey)
      const remaining = items.filter((item) => item.id !== row.id)
      setItems(remaining)
      if (selectedId === row.id) setSelectedId(remaining[0]?.id ?? null)
    } catch (err) {
      setDeleteError(err?.response?.status === 403
        ? 'Incorrect History admin key.'
        : err?.response?.data?.detail || err.message || 'Unable to delete diagnosis.')
    } finally {
      setDeletingId(null)
    }
  }

  async function handleClearHistory() {
    if (deletingId !== null || clearingHistory || items.length === 0) return
    if (!window.confirm('Permanently delete ALL diagnosis records in the shared database (including records not visible in this filtered list)? This cannot be undone.')) return

    const adminKey = window.prompt('Enter the History admin key configured on Render:')
    if (!adminKey) return

    setDeleteError('')
    setClearingHistory(true)
    try {
      await clearDiagnosisHistory(adminKey)
      setItems([])
      setSelectedId(null)
    } catch (err) {
      setDeleteError(err?.response?.status === 403
        ? 'Incorrect History admin key.'
        : err?.response?.data?.detail || err.message || 'Unable to clear history.')
    } finally {
      setClearingHistory(false)
    }
  }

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

      {!loading && !error && items.length > 0 && (
        <div className="mt-4 flex items-center justify-between gap-3">
          <p className="text-sm text-ink-muted">{items.length} displayed diagnosis records</p>
          <button
            type="button"
            onClick={handleClearHistory}
            disabled={clearingHistory || deletingId !== null}
            className="rounded border border-disease/40 bg-disease-soft px-4 py-2 text-sm font-semibold text-disease hover:opacity-80 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {clearingHistory ? 'Clearing...' : 'Clear History'}
          </button>
        </div>
      )}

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

      {deleteError && (
        <div role="alert" className="mt-4 rounded border border-disease/30 bg-disease-soft px-4 py-3 text-sm text-disease">
          {deleteError}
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
                  <th className="px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wider text-ink">
                    Actions
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule">
                {items.map((row, index) => (
                  <tr
                    key={row.id}
                    className={row.id === selectedId ? 'bg-paper-alt/60' : ''}
                  >
                    <td className="px-4 py-3 font-mono text-xs text-ink-muted">
                      #{items.length - index}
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
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => handleDeleteItem(row)}
                        disabled={deletingId !== null || clearingHistory}
                        className="rounded border border-disease/40 bg-disease-soft px-3 py-1.5 text-xs font-semibold text-disease hover:opacity-80 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {deletingId === row.id ? 'Deleting...' : 'Delete'}
                      </button>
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
