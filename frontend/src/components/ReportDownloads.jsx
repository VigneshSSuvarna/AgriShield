import { useState } from 'react'

export default function ReportDownloads({ markdown = '', isDemo = false }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const hasReport = typeof markdown === 'string' && markdown.trim().length > 0

  function filename(extension) {
    const stamp = new Date().toISOString().replace(/[:.]/g, '-')
    return `AgriShield-${isDemo ? 'Sample' : 'Diagnosis'}-${stamp}.${extension}`
  }

  function downloadMarkdown() {
    if (!hasReport) return
    const blob = new Blob([markdown], { type: 'text/markdown;charset=utf-8' })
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
      const pdf = new jsPDF()
      const width = pdf.internal.pageSize.getWidth()
      const height = pdf.internal.pageSize.getHeight()
      let y = 24

      pdf.setFillColor(38, 84, 58)
      pdf.rect(0, 0, width, 9, 'F')
      pdf.setTextColor(38, 84, 58)
      pdf.setFont('helvetica', 'bold')
      pdf.setFontSize(18)
      pdf.text('AgriShield Diagnosis Report', 18, 20)
      y = 31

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

        const size = heading ? 12 : 10
        pdf.setFont('helvetica', heading ? 'bold' : 'normal')
        pdf.setFontSize(size)
        pdf.setTextColor(35, 45, 40)

        const wrapped = pdf.splitTextToSize(line, 174)
        for (const text of wrapped) {
          if (y > height - 22) {
            pdf.addPage()
            y = 22
          }
          pdf.text(text, 18, y)
          y += heading ? 6.5 : 5.5
        }
        y += heading ? 3 : 1
      }

      const totalPages = pdf.getNumberOfPages()
      for (let page = 1; page <= totalPages; page += 1) {
        pdf.setPage(page)
        pdf.setFont('helvetica', 'normal')
        pdf.setFontSize(8.5)
        pdf.setTextColor(110, 120, 115)
        pdf.text(`Page ${page} of ${totalPages}`, width - 18, height - 10, {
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
    <div className="mt-5">
      <div className="flex flex-wrap gap-3">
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
