import { useEffect, useMemo, useRef, useState } from 'react'

function isValidHeatmap(heatmap) {
  if (!Array.isArray(heatmap) || heatmap.length === 0) return false
  const cols = Array.isArray(heatmap[0]) ? heatmap[0].length : 0
  if (cols === 0) return false
  return heatmap.every(
    (row) =>
      Array.isArray(row) &&
      row.length === cols &&
      row.every((val) => Number.isFinite(Number(val)))
  )
}

function jetColor(value) {
  const x = Math.max(0, Math.min(1, value))
  const r = Math.max(0, Math.min(1, 1.5 - Math.abs(4 * x - 3)))
  const g = Math.max(0, Math.min(1, 1.5 - Math.abs(4 * x - 2)))
  const b = Math.max(0, Math.min(1, 1.5 - Math.abs(4 * x - 1)))
  return [Math.round(r * 255), Math.round(g * 255), Math.round(b * 255)]
}

function sampleHeatmapBilinear(heatmap, nx, ny) {
  const rows = heatmap.length
  const cols = heatmap[0].length
  const gx = Math.max(0, Math.min(cols - 1, nx * cols - 0.5))
  const gy = Math.max(0, Math.min(rows - 1, ny * rows - 0.5))

  const x0 = Math.floor(gx)
  const y0 = Math.floor(gy)
  const x1 = Math.min(cols - 1, x0 + 1)
  const y1 = Math.min(rows - 1, y0 + 1)
  const dx = gx - x0
  const dy = gy - y0

  const v00 = Number(heatmap[y0][x0])
  const v10 = Number(heatmap[y0][x1])
  const v01 = Number(heatmap[y1][x0])
  const v11 = Number(heatmap[y1][x1])

  const top = v00 * (1 - dx) + v10 * dx
  const bottom = v01 * (1 - dx) + v11 * dx
  return Math.max(0, Math.min(1, top * (1 - dy) + bottom * dy))
}

function renderHeatmapToCanvas(canvas, heatmap, width, height) {
  if (!canvas) return
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const imgData = ctx.createImageData(width, height)
  const data = imgData.data

  for (let y = 0; y < height; y++) {
    const ny = (y + 0.5) / height
    for (let x = 0; x < width; x++) {
      const nx = (x + 0.5) / width
      const val = sampleHeatmapBilinear(heatmap, nx, ny)
      const [r, g, b] = jetColor(val)
      const idx = (y * width + x) * 4
      data[idx] = r
      data[idx + 1] = g
      data[idx + 2] = b
      data[idx + 3] = 255
    }
  }

  ctx.putImageData(imgData, 0, 0)
}

function computeCanvasSize(naturalWidth, naturalHeight) {
  if (!naturalWidth || !naturalHeight) {
    return { width: 224, height: 224 }
  }
  const maxSide = 448
  const scale = maxSide / Math.max(naturalWidth, naturalHeight)
  return {
    width: Math.max(112, Math.round(naturalWidth * scale)),
    height: Math.max(112, Math.round(naturalHeight * scale)),
  }
}

function describeHeatmapRegions(heatmap, diseaseName, isHealthy) {
  const rows = heatmap.length
  const cols = heatmap[0].length
  let maxVal = -1
  let peakRow = 0
  let peakCol = 0
  let highCount = 0

  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const v = Number(heatmap[r][c])
      if (v > maxVal) {
        maxVal = v
        peakRow = r
        peakCol = c
      }
      if (v >= 0.6) {
        highCount += 1
      }
    }
  }

  const vPos =
    peakRow < rows / 3 ? 'upper' : peakRow >= (2 * rows) / 3 ? 'lower' : 'central'
  const hPos =
    peakCol < cols / 3 ? 'left' : peakCol >= (2 * cols) / 3 ? 'right' : 'center'

  let regionLabel = 'central leaf area'
  if (vPos === 'central' && hPos !== 'center') {
    regionLabel = `middle-${hPos} region`
  } else if (vPos !== 'central' && hPos === 'center') {
    regionLabel = `${vPos}-center region`
  } else if (vPos !== 'central' && hPos !== 'center') {
    regionLabel = `${vPos}-${hPos} region`
  }

  const totalCells = rows * cols
  const highRatio = totalCells > 0 ? highCount / totalCells : 0
  const spreadLabel =
    highRatio <= 0.16 ? 'focused' : highRatio <= 0.38 ? 'moderate' : 'broad'

  if (isHealthy) {
    return (
      `Strongest model attention is ${spreadLabel} around the ${regionLabel}. ` +
      `Warm red and yellow areas mark the leaf surface patterns the model relied on ` +
      `for the ${diseaseName} classification, while cool blue areas had minimal influence.`
    )
  }

  return (
    `Strongest model attention is ${spreadLabel} around the ${regionLabel}. ` +
    `Warm red and yellow areas highlight the leaf spots, discoloration, or lesion ` +
    `textures most influential for predicting ${diseaseName}, while cool blue areas ` +
    `contributed little to the decision.`
  )
}

function downloadCanvasAsPng(canvas, filename) {
  if (!canvas) return
  canvas.toBlob((blob) => {
    if (!blob) return
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }, 'image/png')
}

export default function GradCAMCard({
  image = null,
  gradcam = null,
  gradcamAvailable = false,
  gradcamMessage = '',
  isUnsupported = false,
  isLowConfidence = false,
  diseaseName = 'Predicted Condition',
  isHealthy = false,
}) {
  const origImgRef = useRef(null)
  const heatmapCanvasRef = useRef(null)
  const overlayCanvasRef = useRef(null)
  const [imageLoadFailed, setImageLoadFailed] = useState(false)
  const [downloadError, setDownloadError] = useState('')

  const heatmapValid = useMemo(
    () => Boolean(gradcamAvailable && isValidHeatmap(gradcam?.heatmap)),
    [gradcamAvailable, gradcam]
  )

  const regionSummary = useMemo(() => {
    if (!heatmapValid) return ''
    return describeHeatmapRegions(gradcam.heatmap, diseaseName, isHealthy)
  }, [heatmapValid, gradcam, diseaseName, isHealthy])

  useEffect(() => {
    if (!heatmapValid) return undefined

    const heatmap = gradcam.heatmap
    if (!image) {
      renderHeatmapToCanvas(heatmapCanvasRef.current, heatmap, 224, 224)
      return undefined
    }

    let cancelled = false
    const objectUrl = URL.createObjectURL(image)
    if (origImgRef.current) {
      origImgRef.current.src = objectUrl
    }

    const loader = new Image()
    loader.onload = () => {
      if (cancelled) return
      setImageLoadFailed(false)
      const { width, height } = computeCanvasSize(
        loader.naturalWidth,
        loader.naturalHeight
      )

      renderHeatmapToCanvas(heatmapCanvasRef.current, heatmap, width, height)

      const overlayCanvas = overlayCanvasRef.current
      if (overlayCanvas && heatmapCanvasRef.current) {
        overlayCanvas.width = width
        overlayCanvas.height = height
        const ctx = overlayCanvas.getContext('2d')
        if (ctx) {
          ctx.clearRect(0, 0, width, height)
          ctx.drawImage(loader, 0, 0, width, height)
          ctx.save()
          ctx.globalAlpha = 0.45
          ctx.drawImage(heatmapCanvasRef.current, 0, 0, width, height)
          ctx.restore()
        }
      }
    }

    loader.onerror = () => {
      if (cancelled) return
      setImageLoadFailed(true)
      renderHeatmapToCanvas(heatmapCanvasRef.current, heatmap, 224, 224)
    }

    loader.src = objectUrl

    return () => {
      cancelled = true
      URL.revokeObjectURL(objectUrl)
    }
  }, [heatmapValid, gradcam, image])

  function handleDownload(canvasRef, suffix) {
    setDownloadError('')
    const canvas = canvasRef.current
    if (!canvas) {
      setDownloadError('Heatmap image is not ready to download.')
      return
    }
    const stamp = new Date().toISOString().replace(/[:.]/g, '-')
    downloadCanvasAsPng(canvas, `AgriShield-GradCAM-${suffix}-${stamp}.png`)
  }

  let unavailableNotice = ''
  if (isUnsupported) {
    unavailableNotice =
      gradcamMessage ||
      'Visual explanation is unavailable for unsupported images. Upload a clear tomato, potato, or corn leaf photograph.'
  } else if (isLowConfidence) {
    unavailableNotice =
      gradcamMessage || 'Heatmap unavailable for uncertain predictions.'
  } else if (!heatmapValid) {
    unavailableNotice =
      gradcamMessage ||
      'Heatmap unavailable. Disease prediction is still available.'
  }

  return (
    <section
      aria-labelledby="gradcam-heading"
      className="mt-6 rounded-lg border border-rule bg-card p-5 sm:p-8"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-4">
        <div>
          <h2
            id="gradcam-heading"
            className="font-serif text-xl font-semibold text-ink sm:text-2xl"
          >
            Grad-CAM Visual Explanation
          </h2>
          <p className="mt-1 text-sm text-ink-muted">
            Highlights leaf regions that influenced the AI classification.
          </p>
        </div>

        <span
          className={`rounded border px-2.5 py-1 font-mono text-xs font-medium uppercase tracking-wider ${
            heatmapValid
              ? 'border-healthy/30 bg-healthy-soft text-healthy'
              : 'border-rule bg-paper-alt text-ink-muted'
          }`}
        >
          {heatmapValid
            ? `Explainable AI · ${Number(gradcam.execution_time ?? 0).toFixed(2)}s`
            : 'Unavailable'}
        </span>
      </div>

      {unavailableNotice ? (
        <div
          role="status"
          className={`mt-5 rounded border border-l-4 px-4 py-3.5 text-sm text-ink ${
            isUnsupported || isLowConfidence
              ? 'border-caution/30 border-l-caution bg-caution-soft'
              : 'border-rule border-l-rule-strong bg-paper'
          }`}
        >
          {unavailableNotice}
        </div>
      ) : (
        <>
          <div className="mt-6 grid gap-4 md:grid-cols-3">
            <figure className="flex flex-col rounded-md border border-rule bg-paper p-3.5">
              <div className="flex h-60 items-center justify-center overflow-hidden rounded border border-rule bg-card">
                {image && !imageLoadFailed ? (
                  <img
                    ref={origImgRef}
                    alt="Original uploaded leaf"
                    className="h-full w-full object-contain"
                  />
                ) : (
                  <span className="font-mono text-xs text-ink-faint">
                    Original image unavailable
                  </span>
                )}
              </div>
              <figcaption className="mt-2.5 font-mono text-xs font-medium uppercase tracking-wider text-ink-muted">
                1. Original Leaf
              </figcaption>
            </figure>

            <figure className="flex flex-col rounded-md border border-rule bg-paper p-3.5">
              <div className="flex h-60 items-center justify-center overflow-hidden rounded border border-rule bg-card">
                <canvas
                  ref={heatmapCanvasRef}
                  aria-label="Grad-CAM activation heatmap"
                  className="h-full w-full object-contain"
                />
              </div>
              <figcaption className="mt-2.5 font-mono text-xs font-medium uppercase tracking-wider text-ink-muted">
                2. Grad-CAM Heatmap
              </figcaption>
            </figure>

            <figure className="flex flex-col rounded-md border border-rule bg-paper p-3.5">
              <div className="flex h-60 items-center justify-center overflow-hidden rounded border border-rule bg-card">
                {image && !imageLoadFailed ? (
                  <canvas
                    ref={overlayCanvasRef}
                    aria-label="Grad-CAM heatmap overlay on leaf"
                    className="h-full w-full object-contain"
                  />
                ) : (
                  <span className="font-mono text-xs text-ink-faint">
                    Overlay unavailable
                  </span>
                )}
              </div>
              <figcaption className="mt-2.5 font-mono text-xs font-medium uppercase tracking-wider text-ink-muted">
                3. Heatmap Overlay
              </figcaption>
            </figure>
          </div>

          <div className="mt-5 rounded border border-rule bg-paper-alt/60 p-4">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-3">
              <p className="font-mono text-xs font-semibold uppercase tracking-wider text-ink">
                Highlighted Region Explanation
              </p>
              <div className="flex items-center gap-2 font-mono text-[11px] text-ink-muted">
                <span>Low focus</span>
                <span
                  aria-hidden="true"
                  className="inline-block h-2.5 w-24 rounded border border-rule"
                  style={{
                    background:
                      'linear-gradient(to right, #000080, #0000ff, #00ffff, #80ff80, #ffff00, #ff0000, #800000)',
                  }}
                />
                <span>High focus</span>
              </div>
            </div>

            <p className="mt-3 text-sm leading-relaxed text-ink-muted">
              {regionSummary}
            </p>
            <p className="mt-2 text-xs text-ink-faint">
              Grad-CAM highlights image regions influencing the model&apos;s prediction; it does not independently confirm crop disease.
            </p>
          </div>

          <div className="mt-5 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => handleDownload(heatmapCanvasRef, 'Heatmap')}
              className="rounded-md border border-rule-strong bg-paper px-4 py-2.5 text-sm font-semibold text-ink transition-colors duration-200 hover:bg-paper-alt"
            >
              Download Heatmap
            </button>
            {image && !imageLoadFailed && (
              <button
                type="button"
                onClick={() => handleDownload(overlayCanvasRef, 'Overlay')}
                className="rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-card transition-colors duration-200 hover:bg-accent-hover"
              >
                Download Overlay
              </button>
            )}
          </div>

          {downloadError && (
            <p role="alert" className="mt-2 text-sm text-disease">
              {downloadError}
            </p>
          )}
        </>
      )}
    </section>
  )
}
