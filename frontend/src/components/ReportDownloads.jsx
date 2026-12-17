import { useState } from 'react'

export default function ReportDownloads({
  markdown = '',
  isDemo = false,
  reportMetadata = {},
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const hasReport = typeof markdown === 'string' && markdown.trim().length > 0

  function filename(extension) {
    const stamp = new Date().toISOString().replace(/[:.]/g, '-')
    return `AgriShield-${isDemo ? 'Sample' : 'Diagnosis'}-${stamp}.${extension}`
  }

  function downloadMarkdown() {
    if (!hasReport) return
    const header = [
      '# AgriShield Agronomic Diagnosis Report',
      '',
      `- Scan timestamp: ${reportMetadata.scanTimestamp || 'Not recorded'}`,
      `- Crop: ${reportMetadata.crop || 'Not supplied'}`,
      `- Input: ${reportMetadata.inputSummary || 'Not supplied'}`,
      `- Confidence: ${reportMetadata.confidence || 'Not available'}`,
      `- Status: ${reportMetadata.status || (isDemo ? 'Sample' : 'Diagnosis')}`,
      '',
      '---',
      '',
    ].join('\n')
    const blob = new Blob([header, markdown], { type: 'text/markdown;charset=utf-8' })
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
      pdf.setFillColor(232, 246, 236)
      pdf.roundedRect(width - 62, 9, 48, 9, 1.5, 1.5, 'F')
      pdf.setTextColor(38, 84, 58)
      pdf.setFontSize(8)
      pdf.text(
        reportMetadata.confidence || 'Confidence N/A',
        width - 38,
        14.5,
        { align: 'center' }
      )
      y += 5

      pdf.setFont('helvetica', 'normal')
      pdf.setFontSize(8)
      pdf.setTextColor(75, 85, 78)
      const metadataLines = [
        `Scan: ${reportMetadata.scanTimestamp || 'Not recorded'}`,
        `Crop: ${reportMetadata.crop || 'Not supplied'} | Input: ${reportMetadata.inputSummary || 'Not supplied'}`,
        `Confidence: ${reportMetadata.confidence || 'Not available'} | Status: ${reportMetadata.status || (isDemo ? 'Sample' : 'Diagnosis')}`,
      ]
      for (const metadataLine of metadataLines) {
        const wrappedMetadata = pdf.splitTextToSize(metadataLine, width - 28)
        pdf.text(wrappedMetadata, 14, y)
        y += wrappedMetadata.length * 3.5
      }
      y += 2

      for (const raw of markdown.split(/\r?\n/)) {
        let line = raw.trim()
        if (!line) {
          y += 3
          continue
        }

        // Skip horizontal divider lines and GFM table alignment rows
        if (/^([-*_])\1{2,}$/.test(line)) {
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
          .replace(/→/g, '->')
          .replace(/[*_`]/g, '')
          .replace(/^\s*[-+]\s+/, '- ')
          .replace(/\|/g, ' | ')
          .replace(/[^\x20-\x7E\u00A0-\u00FF]/g, ' ')
          .replace(/\s{2,}/g, ' ')
          .trim()

        if (!line) continue

        const size = heading ? 10.5 : 9
        pdf.setFont('helvetica', heading ? 'bold' : 'normal')
        pdf.setFontSize(size)
        pdf.setTextColor(35, 45, 40)

        const wrapped = pdf.splitTextToSize(line, width - 28)
        for (const text of wrapped) {
          if (y > height - 12) {
            pdf.addPage()
            y = 12
          }
          pdf.text(text, 14, y)
          y += heading ? 4.8 : 4.1
        }
        y += heading ? 1.5 : 0.5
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
      console.error(err)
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
