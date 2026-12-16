import { useEffect, useRef } from 'react'

function buildVeinNetwork(width, height, isMobile) {
  const cx = width > 900 ? width * 0.72 : width * 0.5
  const cy = width > 900 ? height * 0.52 : height * 0.62
  const scale = Math.min(width, height) * (isMobile ? 0.34 : 0.38)

  const midribStart = { x: cx, y: cy + scale * 0.95 }
  const midribEnd = { x: cx, y: cy - scale * 0.95 }

  const veins = []
  const lateralCount = 6
  for (let i = 1; i <= lateralCount; i++) {
    const t = i / (lateralCount + 1)
    const y0 = midribStart.y + (midribEnd.y - midribStart.y) * t
    const spread = Math.sin(t * Math.PI) * scale * 0.62
    const tipDrop = scale * 0.16

    veins.push({
      x0: cx,
      y0,
      cx1: cx - spread * 0.45,
      cy1: y0 - tipDrop * 0.6,
      x1: cx - spread,
      y1: y0 - tipDrop,
      side: -1,
    })

    veins.push({
      x0: cx,
      y0,
      cx1: cx + spread * 0.45,
      cy1: y0 - tipDrop * 0.6,
      x1: cx + spread,
      y1: y0 - tipDrop,
      side: 1,
    })
  }

  const lesion = {
    x: cx + scale * 0.28,
    y: cy - scale * 0.14,
    r: scale * 0.36,
  }

  return { cx, cy, scale, midribStart, midribEnd, veins, lesion }
}

function evalQuad(p0, cp, p1, t) {
  const mt = 1 - t
  return {
    x: mt * mt * p0.x + 2 * mt * t * cp.x + t * t * p1.x,
    y: mt * mt * p0.y + 2 * mt * t * cp.y + t * t * p1.y,
  }
}

export function HeroCanvas({ inView, reducedMotion }) {
  const canvasRef = useRef(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return undefined
    const ctx = canvas.getContext('2d')
    if (!ctx) return undefined

    let width = 0
    let height = 0
    let dpr = 1
    let network = null
    let particles = []
    let rafId = null
    let startTime = null
    let disposed = false
    const CYCLE_MS = 20000

    function initScene() {
      const rect = canvas.getBoundingClientRect()
      width = Math.max(300, rect.width)
      height = Math.max(360, rect.height)
      dpr = Math.min(window.devicePixelRatio || 1, 2)
      canvas.width = Math.floor(width * dpr)
      canvas.height = Math.floor(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)

      const isMobile = width < 640
      network = buildVeinNetwork(width, height, isMobile)

      const count = isMobile ? 28 : 56
      particles = Array.from({ length: count }, (_, idx) => ({
        veinIdx: idx % network.veins.length,
        offset: (idx / count) % 1,
        speed: 0.12 + (idx % 5) * 0.025,
        radius: 1.2 + (idx % 3) * 0.55,
      }))
    }

    function drawFrame(elapsedMs) {
      if (!network) return
      const cycle = (elapsedMs % CYCLE_MS) / CYCLE_MS

      const growProg = Math.min(1, cycle / 0.35)
      const scanProg =
        cycle >= 0.28 && cycle <= 0.65 ? (cycle - 0.28) / 0.37 : -1
      const bloomProg =
        cycle < 0.48
          ? 0
          : cycle < 0.85
            ? Math.min(1, (cycle - 0.48) / 0.2)
            : Math.max(0, 1 - (cycle - 0.85) / 0.15)
      const labelAlpha =
        cycle < 0.56
          ? 0
          : cycle < 0.86
            ? Math.min(1, (cycle - 0.56) / 0.12)
            : Math.max(0, 1 - (cycle - 0.86) / 0.14)

      ctx.clearRect(0, 0, width, height)

      const { cx, cy, scale, midribStart, midribEnd, veins, lesion } = network

      ctx.save()
      ctx.globalAlpha = 0.22 + growProg * 0.38
      ctx.beginPath()
      ctx.moveTo(midribEnd.x, midribEnd.y)
      ctx.bezierCurveTo(
        cx + scale * 0.88,
        cy - scale * 0.42,
        cx + scale * 0.82,
        cy + scale * 0.52,
        cx,
        cy + scale * 0.78
      )
      ctx.bezierCurveTo(
        cx - scale * 0.82,
        cy + scale * 0.52,
        cx - scale * 0.88,
        cy - scale * 0.42,
        midribEnd.x,
        midribEnd.y
      )
      ctx.fillStyle = 'rgba(20, 38, 26, 0.55)'
      ctx.fill()
      ctx.lineWidth = 1.25
      ctx.strokeStyle = 'rgba(214, 207, 192, 0.28)'
      ctx.stroke()
      ctx.restore()

      ctx.save()
      ctx.beginPath()
      ctx.moveTo(midribStart.x, midribStart.y)
      const curTipY = midribStart.y + (midribEnd.y - midribStart.y) * growProg
      ctx.lineTo(midribEnd.x, curTipY)
      ctx.strokeStyle = 'rgba(246, 242, 233, 0.45)'
      ctx.lineWidth = 1.6
      ctx.stroke()
      ctx.restore()

      ctx.save()
      ctx.lineWidth = 1
      ctx.strokeStyle = 'rgba(130, 178, 144, 0.36)'
      for (let i = 0; i < veins.length; i++) {
        const v = veins[i]
        const veinThreshold = (i / veins.length) * 0.65
        const localProg = Math.max(
          0,
          Math.min(1, (growProg - veinThreshold) / 0.35)
        )
        if (localProg <= 0) continue

        ctx.beginPath()
        ctx.moveTo(v.x0, v.y0)
        const steps = 12
        const maxStep = Math.floor(steps * localProg)
        for (let s = 1; s <= maxStep; s++) {
          const pt = evalQuad(
            { x: v.x0, y: v.y0 },
            { x: v.cx1, y: v.cy1 },
            { x: v.x1, y: v.y1 },
            s / steps
          )
          ctx.lineTo(pt.x, pt.y)
        }
        ctx.stroke()
      }
      ctx.restore()

      if (growProg > 0.25) {
        ctx.save()
        for (let i = 0; i < particles.length; i++) {
          const p = particles[i]
          const v = veins[p.veinIdx]
          const t = (p.offset + (elapsedMs / 1000) * p.speed) % 1
          const pos = evalQuad(
            { x: v.x0, y: v.y0 },
            { x: v.cx1, y: v.cy1 },
            { x: v.x1, y: v.y1 },
            t
          )
          const alpha = Math.sin(t * Math.PI) * 0.7
          ctx.fillStyle = `rgba(214, 235, 218, ${alpha.toFixed(3)})`
          ctx.beginPath()
          ctx.arc(pos.x, pos.y, p.radius, 0, Math.PI * 2)
          ctx.fill()
        }
        ctx.restore()
      }

      if (bloomProg > 0) {
        ctx.save()
        const grad = ctx.createRadialGradient(
          lesion.x,
          lesion.y,
          2,
          lesion.x,
          lesion.y,
          lesion.r * (0.7 + 0.3 * bloomProg)
        )
        grad.addColorStop(
          0,
          `rgba(184, 80, 43, ${(0.68 * bloomProg).toFixed(3)})`
        )
        grad.addColorStop(
          0.45,
          `rgba(154, 99, 21, ${(0.36 * bloomProg).toFixed(3)})`
        )
        grad.addColorStop(1, 'rgba(184, 80, 43, 0)')
        ctx.fillStyle = grad
        ctx.beginPath()
        ctx.arc(lesion.x, lesion.y, lesion.r, 0, Math.PI * 2)
        ctx.fill()

        ctx.strokeStyle = `rgba(246, 242, 233, ${(0.55 * bloomProg).toFixed(3)})`
        ctx.setLineDash([4, 4])
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.arc(lesion.x, lesion.y, lesion.r * 0.48, 0, Math.PI * 2)
        ctx.stroke()
        ctx.restore()
      }

      if (scanProg >= 0 && scanProg <= 1) {
        const scanY =
          midribEnd.y - 24 + (midribStart.y - midribEnd.y + 48) * scanProg
        ctx.save()
        const lineGrad = ctx.createLinearGradient(
          cx - scale,
          scanY,
          cx + scale,
          scanY
        )
        lineGrad.addColorStop(0, 'rgba(184, 80, 43, 0)')
        lineGrad.addColorStop(0.5, 'rgba(246, 242, 233, 0.85)')
        lineGrad.addColorStop(1, 'rgba(184, 80, 43, 0)')
        ctx.strokeStyle = lineGrad
        ctx.lineWidth = 1.5
        ctx.beginPath()
        ctx.moveTo(cx - scale, scanY)
        ctx.lineTo(cx + scale, scanY)
        ctx.stroke()
        ctx.restore()
      }

      if (labelAlpha > 0.02) {
        ctx.save()
        ctx.globalAlpha = labelAlpha
        ctx.font = '500 11px "IBM Plex Mono", monospace'

        const calloutX = Math.min(width - 210, lesion.x + 22)
        const calloutY = lesion.y - 24

        ctx.strokeStyle = 'rgba(246, 242, 233, 0.55)'
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(lesion.x + 8, lesion.y - 8)
        ctx.lineTo(calloutX - 6, calloutY)
        ctx.stroke()

        ctx.fillStyle = 'rgba(14, 26, 18, 0.88)'
        ctx.fillRect(calloutX - 4, calloutY - 14, 204, 22)
        ctx.strokeStyle = 'rgba(184, 80, 43, 0.7)'
        ctx.strokeRect(calloutX - 4, calloutY - 14, 204, 22)
        ctx.fillStyle = '#F6F2E9'
        ctx.fillText(
          'Late Blight · Illustrative sample',
          calloutX + 4,
          calloutY + 1
        )

        const gaugeY = calloutY + 26
        ctx.fillStyle = 'rgba(14, 26, 18, 0.88)'
        ctx.fillRect(calloutX - 4, gaugeY - 12, 160, 28)
        ctx.strokeStyle = 'rgba(214, 207, 192, 0.3)'
        ctx.strokeRect(calloutX - 4, gaugeY - 12, 160, 28)
        ctx.fillStyle = 'rgba(246, 242, 233, 0.75)'
        ctx.fillText('Confidence gauge', calloutX + 4, gaugeY)

        ctx.fillStyle = 'rgba(246, 242, 233, 0.18)'
        ctx.fillRect(calloutX + 4, gaugeY + 7, 144, 3)
        ctx.fillStyle = '#B8502B'
        ctx.fillRect(calloutX + 4, gaugeY + 7, 126, 3)

        ctx.restore()
      }
    }

    initScene()

    if (reducedMotion) {
      drawFrame(CYCLE_MS * 0.68)
      const onResize = () => {
        initScene()
        drawFrame(CYCLE_MS * 0.68)
      }
      window.addEventListener('resize', onResize, { passive: true })
      return () => {
        disposed = true
        window.removeEventListener('resize', onResize)
      }
    }

    function tick(now) {
      if (disposed) return
      if (startTime === null) startTime = now
      drawFrame(now - startTime)
      if (inView && document.visibilityState === 'visible') {
        rafId = window.requestAnimationFrame(tick)
      } else {
        rafId = null
      }
    }

    function startLoop() {
      if (!disposed && rafId === null && inView && document.visibilityState === 'visible') {
        rafId = window.requestAnimationFrame(tick)
      }
    }

    function stopLoop() {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId)
        rafId = null
      }
    }

    function onVisibility() {
      if (document.visibilityState === 'visible') {
        startLoop()
      } else {
        stopLoop()
      }
    }

    function onResize() {
      initScene()
    }

    startLoop()
    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener('resize', onResize, { passive: true })

    return () => {
      disposed = true
      stopLoop()
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener('resize', onResize)
    }
  }, [inView, reducedMotion])

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 h-full w-full"
    />
  )
}
