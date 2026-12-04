import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { jsPDF } from 'jspdf'


function reportFilename(isDemo, extension) {
  const type = isDemo ? 'sample' : 'diagnosis'
  const date = new Date().toISOString().slice(0, 10)
  return `AgriShield_${type}_${date}.${extension}`
}

function getExportContent(markdown, isDemo) {
  return isDemo
    ? `# SAMPLE DIAGNOSIS REPORT

Demonstration only. No AI prediction was performed
on the uploaded photograph.

${markdown}`
    : markdown
}

function downloadMarkdown(markdown, isDemo) {
  const content = getExportContent(markdown, isDemo)

  const blob = new Blob([content], {
    type: 'text/markdown;charset=utf-8',
  })

  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  link.href = url
  link.download = reportFilename(isDemo, 'md')

  document.body.appendChild(link)
  link.click()
  link.remove()

  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function downloadPDF(markdown, isDemo) {
  const pdf = new jsPDF({
    orientation: 'portrait',
    unit: 'mm',
    format: 'a4',
  })

  const pageWidth = pdf.internal.pageSize.getWidth()
  const pageHeight = pdf.internal.pageSize.getHeight()
  const margin = 18
  const contentWidth = pageWidth - margin * 2

  let y = 34

  function addHeader() {
    pdf.setFillColor(30, 72, 53)
    pdf.rect(0, 0, pageWidth, 23, 'F')

    pdf.setTextColor(255, 255, 255)
    pdf.setFont('helvetica', 'bold')
    pdf.setFontSize(15)

    pdf.text('AgriShield', margin, 14)

    pdf.setTextColor(35, 51, 43)
    y = 34
  }

  function addPageIfNeeded(height) {
    if (y + height > pageHeight - 22) {
      pdf.addPage()
      addHeader()
    }
  }

  function cleanText(text) {
    return text
      .replace(/!\[([^\]]*)\]\([^)]+\)/g, '[Image: $1]')
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '$1 ($2)')
      .replace(/<[^>]+>/g, '')
      .replace(/[*_`~]/g, '')
      .replace(/[\u2013\u2014]/g, '-')
.replace(/[\u201c\u201d]/g, '"')
.replace(/[\u2018\u2019]/g, "'")
.replace(/\u2192/g, '->')
.replace(/\u2022/g, '-')
      .normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^\x20-\x7E]/g, '?')
      .trim()
  }

  addHeader()

  const content = getExportContent(markdown, isDemo)
  const lines = content.split(/\r?\n/)

  for (const rawLine of lines) {
    const line = rawLine.trim()

    if (!line) {
      y += 3
      continue
    }

    // Skip Markdown table separator rows
    if (/^\|?[\s:|-]+\|[\s:|-]*$/.test(line)) {
      continue
    }

    const heading = line.match(/^(#{1,6})\s+(.+)$/)
    const isHeading = Boolean(heading)

    const text = cleanText(
      isHeading ? heading[2] : line
    )

    if (!text) continue

    const fontSize = isHeading
      ? heading[1].length <= 2 ? 14 : 12
      : 10

    const lineHeight = isHeading ? 7 : 5.5

    pdf.setFontSize(fontSize)
    pdf.setFont(
      'helvetica',
      isHeading ? 'bold' : 'normal'
    )

    pdf.setTextColor(
      isHeading ? 30 : 65,
      isHeading ? 72 : 75,
      isHeading ? 53 : 70
    )

    const wrapped = pdf.splitTextToSize(
      text,
      contentWidth
    )

    for (const wrappedLine of wrapped) {
      addPageIfNeeded(lineHeight)

      pdf.text(wrappedLine, margin, y)
      y += lineHeight
    }

    y += isHeading ? 3 : 1.5
  }

  const totalPages = pdf.internal.getNumberOfPages()

  for (let page = 1; page <= totalPages; page++) {
    pdf.setPage(page)
    pdf.setDrawColor(215, 222, 216)
    pdf.line(margin, pageHeight - 16,
      pageWidth - margin, pageHeight - 16)

    pdf.setFontSize(8)
    pdf.setFont('helvetica', 'normal')
    pdf.setTextColor(110, 118, 112)

    pdf.text(
      isDemo ? 'SAMPLE REPORT - NOT A REAL DIAGNOSIS'
        : 'AgriShield Diagnosis Report',
      margin,
      pageHeight - 10
    )

    pdf.text(
      `Page ${page} of ${totalPages}`,
      pageWidth - margin,
      pageHeight - 10,
      { align: 'right' }
    )
  }

  pdf.save(reportFilename(isDemo, 'pdf'))
}

function MarkdownReport({
  markdown = '',
  isDemo = false,
}) {
  const reportContent =
    typeof markdown === 'string' && markdown.trim()
      ? markdown
      : 'No diagnosis report is available.'

  const hasReport =
    typeof markdown === 'string' && Boolean(markdown.trim())

  return (
    <section className="mt-8 rounded-lg border border-rule bg-card p-5 sm:p-8">

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-4">

        <div>
          <h2 className="font-serif text-xl font-semibold text-ink sm:text-2xl">
            Markdown Metric Report Card
          </h2>
          <p className="mt-1 text-sm text-ink-muted">
            Structured crop diagnosis information displayed using
            Markdown formatting.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">

          <button
            type="button"
            disabled={!hasReport}
            onClick={() => downloadPDF(reportContent, isDemo)}
            className="rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-card transition-colors hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            Download PDF
          </button>

          <button
            type="button"
            disabled={!hasReport}
            onClick={() => downloadMarkdown(reportContent, isDemo)}
            className="rounded-md border border-rule-strong bg-paper px-4 py-2.5 text-sm font-semibold text-ink transition-colors hover:bg-paper-alt disabled:cursor-not-allowed disabled:opacity-50"
          >
            Download Markdown
          </button>

        <span
          className={`rounded border px-2.5 py-1 font-mono text-xs font-medium uppercase tracking-wider ${
            isDemo
              ? 'border-caution/30 bg-caution-soft text-caution'
              : 'border-healthy/30 bg-healthy-soft text-healthy'
          }`}
        >
          {isDemo ? 'Sample Report' : 'Diagnosis Report'}
        </span>
        </div>

      </div>

      {isDemo && (
        <div className="mt-5 rounded border border-caution/30 bg-caution-soft px-4 py-3 text-sm text-ink">
          This is sample diagnosis data for frontend testing.
          No AI prediction has been performed on the uploaded photograph.
        </div>
      )}

      <div className="mt-6 overflow-x-auto text-ink">

        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            h1: ({ children }) => (
              <h3 className="mb-4 font-serif text-2xl font-semibold text-ink">
                {children}
              </h3>
            ),

            h2: ({ children }) => (
              <h3 className="mb-3 mt-7 border-b border-rule pb-2 font-serif text-xl font-semibold text-ink first:mt-0">
                {children}
              </h3>
            ),

            h3: ({ children }) => (
              <h4 className="mb-2 mt-5 font-serif text-lg font-medium text-ink">
                {children}
              </h4>
            ),

            p: ({ children }) => (
              <p className="mb-3.5 leading-7 text-ink-muted">
                {children}
              </p>
            ),

            ul: ({ children }) => (
              <ul className="mb-4 list-disc space-y-1.5 pl-6 text-ink-muted marker:text-accent">
                {children}
              </ul>
            ),

            ol: ({ children }) => (
              <ol className="mb-4 list-decimal space-y-1.5 pl-6 text-ink-muted marker:font-mono marker:text-ink">
                {children}
              </ol>
            ),

            li: ({ children }) => (
              <li className="leading-relaxed">
                {children}
              </li>
            ),

            strong: ({ children }) => (
              <strong className="font-semibold text-ink">
                {children}
              </strong>
            ),

            blockquote: ({ children }) => (
              <blockquote className="my-4 border-l-2 border-accent bg-paper-alt/60 px-4 py-3 italic text-ink-muted">
                {children}
              </blockquote>
            ),

            table: ({ children }) => (
              <div className="mb-5 overflow-x-auto rounded border border-rule">
                <table className="min-w-full border-collapse text-left text-sm">
                  {children}
                </table>
              </div>
            ),

            th: ({ children }) => (
              <th className="border-b border-rule bg-paper-alt px-4 py-2.5 font-mono text-xs font-semibold uppercase tracking-wider text-ink">
                {children}
              </th>
            ),

            td: ({ children }) => (
              <td className="border-t border-rule px-4 py-2.5 text-ink-muted">
                {children}
              </td>
            ),

            code: ({ children }) => (
              <code className="rounded border border-rule bg-paper-alt px-1.5 py-0.5 font-mono text-xs text-ink">
                {children}
              </code>
            ),
          }}
        >
          {reportContent}
        </ReactMarkdown>

      </div>

    </section>
  )
}

export default MarkdownReport
