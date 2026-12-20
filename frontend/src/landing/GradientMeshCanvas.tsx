/** Canvas 2D soft gradient mesh (ZERO WebGL/Three.js — protects GPU VRAM for local AI models!). */

import { useEffect, useRef } from 'react'

export function GradientMeshCanvas({
  dark,
  paused,
}: {
  dark: boolean
  paused: boolean
}) {
  const ref = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const canvas = ref.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    let raf = 0
    let t = 0
    const resize = () => {
      const w = Math.max(320, canvas.clientWidth)
      const h = Math.max(240, canvas.clientHeight)
      canvas.width = Math.min(w, 960)
      canvas.height = Math.min(h, 640)
    }
    resize()
    window.addEventListener('resize', resize)

    const blobs = dark
      ? [
          { x: 0.22, y: 0.28, r: 0.44, c: 'rgba(224, 122, 85, 0.22)', s: 0.35 },
          { x: 0.78, y: 0.26, r: 0.42, c: 'rgba(94, 130, 210, 0.16)', s: 0.28 },
          { x: 0.52, y: 0.76, r: 0.48, c: 'rgba(56, 148, 128, 0.14)', s: 0.22 },
        ]
      : [
          { x: 0.18, y: 0.22, r: 0.48, c: 'rgba(194, 83, 45, 0.14)', s: 0.35 },
          { x: 0.80, y: 0.24, r: 0.44, c: 'rgba(21, 101, 192, 0.10)', s: 0.28 },
          { x: 0.50, y: 0.80, r: 0.50, c: 'rgba(62, 107, 90, 0.10)', s: 0.22 },
        ]

    const draw = () => {
      const w = canvas.width
      const h = canvas.height
      ctx.clearRect(0, 0, w, h)
      for (const b of blobs) {
        const cx = (b.x + Math.sin(t * b.s) * 0.06) * w
        const cy = (b.y + Math.cos(t * b.s * 1.1) * 0.06) * h
        const rad = b.r * Math.max(w, h)
        const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, rad)
        g.addColorStop(0, b.c)
        g.addColorStop(1, 'rgba(0,0,0,0)')
        ctx.fillStyle = g
        ctx.fillRect(0, 0, w, h)
      }
      if (!paused && !document.hidden) {
        t += 0.012
        raf = window.requestAnimationFrame(draw)
      }
    }
    draw()

    const onVis = () => {
      if (!document.hidden && !paused) {
        window.cancelAnimationFrame(raf)
        raf = window.requestAnimationFrame(draw)
      }
    }
    document.addEventListener('visibilitychange', onVis)
    return () => {
      window.cancelAnimationFrame(raf)
      window.removeEventListener('resize', resize)
      document.removeEventListener('visibilitychange', onVis)
    }
  }, [dark, paused])

  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 w-full h-full opacity-95"
    />
  )
}
