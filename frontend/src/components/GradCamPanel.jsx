
import { useEffect, useRef, useState } from 'react'

function GradCamPanel({ image, heatmap, isDemo = false }) {
  const canvasRef = useRef(null)
  const [renderError, setRenderError] = useState('')

  const hasHeatmap =
    Array.isArray(heatmap) &&
    heatmap.length > 0 &&
    Array.isArray(heatmap[0]) &&
    heatmap[0].length > 0

  useEffect(() => {
    if (!hasHeatmap || !image || !canvasRef.current) return

    let cancelled = false
    const imageUrl = URL.createObjectURL(image)
    const picture = new Image()

    picture.onload = () => {
      if (cancelled) return

      try {
        const rows = heatmap.length
        const cols = heatmap[0].length

        if (
          heatmap.some(
            (row) => !Array.isArray(row) || row.length !== cols
          )
        ) {
          throw new Error('Invalid heatmap dimensions')
        }

        const canvas = canvasRef.current
        const ctx = canvas.getContext('2d')

        if (!ctx) throw new Error('Canvas is unavailable')

        // Match the CNN's 224 x 224 image input
        canvas.width = 224
        canvas.height = 224

        ctx.clearRect(0, 0, 224, 224)
        ctx.drawImage(picture, 0, 0, 224, 224)

        // Create the explanation overlay
        const overlay = document.createElement('canvas')
        overlay.width = cols
        overlay.height = rows

        const overlayCtx = overlay.getContext('2d')
        if (!overlayCtx) throw new Error('Overlay unavailable')

        const pixels = overlayCtx.createImageData(cols, rows)

        for (let y = 0; y < rows; y++) {
          for (let x = 0; x < cols; x++) {
            const raw = Number(heatmap[y][x])
            const value = Number.isFinite(raw)
              ? Math.max(0, Math.min(1, raw))
              : 0

            const index = (y * cols + x) * 4

            pixels.data[index] = 255
            pixels.data[index + 1] = Math.round(205 * (1 - value))
            pixels.data[index + 2] = 0
            pixels.data[index + 3] =
              value < 0.08 ? 0 : Math.round(value * 210)
          }
        }

        overlayCtx.putImageData(pixels, 0, 0)

        ctx.imageSmoothingEnabled = true
        ctx.drawImage(overlay, 0, 0, 224, 224)

        setRenderError('')
      } catch {
        setRenderError('Unable to display the Grad-CAM explanation.')
      }
    }

    picture.onerror = () => {
      if (!cancelled) {
        setRenderError('Unable to load the leaf photograph.')
      }
    }

    picture.src = imageUrl

    return () => {
      cancelled = true
      URL.revokeObjectURL(imageUrl)
    }
  }, [image, heatmap, hasHeatmap])

  return (
    <section className="mt-8 rounded-lg border border-rule bg-card p-5 sm:p-7">
      <h2 className="border-b border-rule pb-3 font-serif text-xl font-semibold text-ink">
        AI Image Explanation (Grad-CAM)
      </h2>

      <p className="mt-3 text-sm leading-relaxed text-ink-muted">
        Grad-CAM highlights image regions that influenced the CNN
        disease prediction.
      </p>

      {hasHeatmap && image ? (
        <div className="mt-5 flex justify-center">
          <canvas
            ref={canvasRef}
            role="img"
            aria-label="Leaf photograph with Grad-CAM heatmap overlay"
            className="aspect-square w-full max-w-sm rounded-md border border-rule"
          />
        </div>
      ) : (
        <p className="mt-5 rounded-md bg-paper-alt p-4 text-sm text-ink-muted">
          {isDemo
            ? 'Grad-CAM explanations are not generated in demonstration mode.'
            : 'No Grad-CAM heatmap was included in this prediction response.'}
        </p>
      )}

      {renderError && (
        <p role="alert" className="mt-3 text-sm text-disease">
          {renderError}
        </p>
      )}

      <p className="mt-4 text-xs text-ink-faint">
        Highlighted regions indicate model influence, not confirmed
        disease locations.
      </p>
    </section>
  )
}

export default GradCamPanel
