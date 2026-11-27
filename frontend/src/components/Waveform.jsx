import { useEffect, useRef } from 'react'

// A resting heartbeat trace that turns into the live audio signal during a call.
const ECG = [[0, 0], [.36, 0], [.40, .14], [.44, 0], [.47, -.14], [.50, 1], [.53, -.38], [.57, 0], [.66, .2], [.72, 0], [1, 0]]
const ecgAt = (p) => {
  for (let i = 1; i < ECG.length; i++) {
    if (p <= ECG[i][0]) {
      const [x0, y0] = ECG[i - 1], [x1, y1] = ECG[i]
      return y0 + ((p - x0) / (x1 - x0)) * (y1 - y0)
    }
  }
  return 0
}

export default function Waveform({ getSource, className = '' }) {
  const ref = useRef(null)

  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas.getContext('2d')
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const dpr = window.devicePixelRatio || 1
    let raf, t = 0, data = null
    const resize = () => {
      canvas.width = canvas.clientWidth * dpr
      canvas.height = canvas.clientHeight * dpr
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }
    resize()
    window.addEventListener('resize', resize)

    const draw = () => {
      const w = canvas.clientWidth, h = canvas.clientHeight, mid = h / 2
      ctx.clearRect(0, 0, w, h)
      const src = getSource()
      ctx.lineWidth = 2.2
      ctx.lineJoin = ctx.lineCap = 'round'
      ctx.strokeStyle = src?.kind === 'bot' ? '#8FB8FF' : src ? '#FFFFFF' : 'rgba(143,184,255,.55)'
      ctx.beginPath()
      if (src) {
        if (!data || data.length !== src.analyser.fftSize) data = new Uint8Array(src.analyser.fftSize)
        src.analyser.getByteTimeDomainData(data)
        for (let x = 0; x <= w; x += 2) {
          const v = (data[Math.floor((x / w) * (data.length - 1))] - 128) / 128
          const y = mid + Math.max(-1, Math.min(1, v * src.gain)) * mid * 0.9
          x === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)
        }
      } else {
        for (let x = 0; x <= w; x += 2) {
          const phase = (((x / w) * 1.5 - t * 0.004) % 1 + 1) % 1
          const y = mid - ecgAt(phase) * mid * 0.8
          x === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)
        }
      }
      ctx.stroke()
      if (!reduce) t += 1
      raf = requestAnimationFrame(draw)
    }
    draw()
    return () => { cancelAnimationFrame(raf); window.removeEventListener('resize', resize) }
  }, [getSource])

  return <canvas ref={ref} className={`block w-full ${className}`} role="img" aria-label="Live audio trace" />
}
