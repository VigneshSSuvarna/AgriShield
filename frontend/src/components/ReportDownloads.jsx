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

function normalizeForPdf(text) {
  return toCleanString(text)
    .replace(/\u2014/g, '--')
    .replace(/\u2013/g, '-')
    .replace(/\u2192/g, '->')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u201C\u201D]/g, '"')
    .replace(/[^\x20-\x7E\u00A0-\u00FF]/g, ' ')
    .replace(/\s{2,}/g, ' ')
    .trim()
}

export default function ReportDownloads({
  markdown = '',
  isDemo = false,
  reportMetadata = {},
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const safeMarkdown = toCleanString(markdown)
  const hasReport = safeMarkdown.trim().length > 0

  function filename(extension) {
    const stamp = new Date().toISOString().replace(/[:.]/g, '-')
    return `AgriShield-${isDemo ? 'Sample' : 'Diagnosis'}-${stamp}.${extension}`
  }

  function downloadMarkdown() {
    if (!hasReport) return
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
  }

  async function downloadPDF() {
    if (!hasReport || busy) return
    setBusy(true)
    setError('')

    try {
      const meta = reportMetadata && typeof reportMetadata === 'object' ? reportMetadata : {}
      const { jsPDF } = await import('jspdf')
      const pdf = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' })
      const width = pdf.internal.pageSize.getWidth()
      const height = pdf.internal.pageSize.getHeight()
      let y = 16

      pdf.setFillColor(38, 84, 58)
      pdf.rect(0, 0, width, 7, 'F')
      pdf.setTextColor(38, 84, 58)
      pdf.setFont('helvetica', 'bold')
      pdf.setFontSize(15)
      pdf.text('AgriShield Agronomic Diagnosis Report', 14, y)

      const confidenceBadge = normalizeForPdf(meta.confidence) || 'Confidence N/A'
      pdf.setFillColor(232, 246, 236)
      pdf.roundedRect(width - 62, 9, 48, 9, 1.5, 1.5, 'F')
      pdf.setTextColor(38, 84, 58)
      pdf.setFontSize(8)
      pdf.text(confidenceBadge, width - 38, 14.5, { align: 'center' })
      y += 5

      pdf.setFont('helvetica', 'normal')
      pdf.setFontSize(8)
      pdf.setTextColor(75, 85, 78)
      const metadataLines = [
        `Scan: ${normalizeForPdf(meta.scanTimestamp) || 'Not recorded'}`,
        `Crop: ${normalizeForPdf(meta.crop) || 'Not supplied'} | Input: ${normalizeForPdf(meta.inputSummary) || 'Not supplied'}`,
        `Confidence: ${confidenceBadge} | Status: ${normalizeForPdf(meta.status) || (isDemo ? 'Sample' : 'Diagnosis')}`,
      ]
      for (const metadataLine of metadataLines) {
        const wrappedMetadata = pdf.splitTextToSize(metadataLine, width - 28)
        pdf.text(wrappedMetadata, 14, y)
        y += wrappedMetadata.length * 3.5
      }
      y += 2

      for (const raw of safeMarkdown.split(/\r?\n/)) {
        let line = raw.trim()
        if (!line) {
          y += 3
          continue
        }

        // Skip horizontal divider lines (---, ***, ___) and GFM table alignment rows
        if (/^([-*_])\1{2,}\s*$/.test(line)) {
          y += 2
          continue
        }
        if (/^\|?[\s:-]+\|[\s|:-]*$/.test(line) && line.includes('-')) {
          continue
        }

        const heading = line.match(/^(#{1,4})\s+/)
        if (heading) line = line.slice(heading[0].length)

        line = line
          .replace(/!\[([^\]]*)\]\([^)]+\)/g, '$1')
          .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
          .replace(/[*_`]/g, '')
          .replace(/^\s*[-+]\s+/, '- ')
          .replace(/\|/g, ' | ')

        line = normalizeForPdf(line)
        if (!line) continue

        const isHeading = Boolean(heading)
        pdf.setFont('helvetica', isHeading ? 'bold' : 'normal')
        pdf.setFontSize(isHeading ? 10.5 : 9)
        pdf.setTextColor(35, 45, 40)

        const wrapped = pdf.splitTextToSize(line, width - 28)
        for (const text of wrapped) {
          if (y > height - 14) {
            pdf.addPage()
            y = 14
          }
          pdf.text(text, 14, y)
          y += isHeading ? 4.8 : 4.1
        }
        y += isHeading ? 1.5 : 0.5
      }

      const totalPages = pdf.getNumberOfPages()
      for (let page = 1; page <= totalPages; page += 1) {
        pdf.setPage(page)
        pdf.setFont('helvetica', 'normal')
        pdf.setFontSize(8.5)
        pdf.setTextColor(110, 120, 115)
        pdf.text(`Page ${page} of ${totalPages}`, width - 14, height - 7, {
          align: 'right',
        })
      }

      pdf.save(filename('pdf'))
    } catch (err) {
      console.error('PDF export error:', err)
      setError('PDF generation failed. Please try again.')
    } finally {
      setBusy(false)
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
        <button
          type="button"
          disabled={!hasReport || busy}
          onClick={downloadPDF}
          className="rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-card hover:bg-accent-hover disabled:opacity-50"
        >
          {busy ? 'Generating PDF...' : 'Download PDF'}
        </button>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-disease">{error}</p>}
    </div>
  )
}
