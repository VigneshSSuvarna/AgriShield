import { useState } from 'react'

function toCleanString(value, fallback = '') {
  if (value === null || value === undefined) return fallback
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return fallback
  }
}

export default function ReportDownloads({
  markdown = '',
  isDemo = false,
  reportMetadata = {},
}) {
  const [error, setError] = useState('')
  const safeMarkdown = toCleanString(markdown)
  const hasReport = safeMarkdown.trim().length > 0

  function filename(extension) {
    const stamp = new Date().toISOString().replace(/[:.]/g, '-')
    return `AgriShield-${isDemo ? 'Sample' : 'Diagnosis'}-${stamp}.${extension}`
  }

  function downloadMarkdown() {
    if (!hasReport) return
    setError('')
    try {
      const meta = reportMetadata && typeof reportMetadata === 'object' ? reportMetadata : {}
      const header = [
        '# AgriShield Agronomic Diagnosis Report',
        '',
        `- Scan timestamp: ${toCleanString(meta.scanTimestamp, 'Not recorded')}`,
        `- Crop: ${toCleanString(meta.crop, 'Not supplied')}`,
        `- Input: ${toCleanString(meta.inputSummary, 'Not supplied')}`,
        `- Confidence: ${toCleanString(meta.confidence, 'Not available')}`,
        `- Status: ${toCleanString(meta.status, isDemo ? 'Sample' : 'Diagnosis')}`,
        '',
        '---',
        '',
      ].join('\n')
      const blob = new Blob([header, safeMarkdown], { type: 'text/markdown;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename('md')
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) {
      console.error('Markdown export error:', err)
      setError('Markdown download failed. Please try again.')
    }
  }

  return (
    <div className="report-download-controls mt-5" data-print-hide>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          disabled={!hasReport}
          onClick={() => window.print()}
          className="rounded-md border border-rule-strong bg-paper px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper-alt disabled:opacity-50"
        >
          Print / Save PDF
        </button>
        <button
          type="button"
          disabled={!hasReport}
          onClick={downloadMarkdown}
          className="rounded-md border border-rule-strong bg-paper px-4 py-2.5 text-sm font-semibold text-ink hover:bg-paper-alt disabled:opacity-50"
        >
          Download Markdown
        </button>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-disease">{error}</p>}
    </div>
  )
}
