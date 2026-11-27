import { useEffect, useState } from 'react'
import { api } from '../services/api'

export function useHealth(intervalMs = 15000) {
  const [health, setHealth] = useState(null)
  const [unreachable, setUnreachable] = useState(false)
  useEffect(() => {
    let stop = false
    const poll = async () => {
      try { const h = await api.health(); if (!stop) { setHealth(h); setUnreachable(false) } }
      catch { if (!stop) setUnreachable(true) }
    }
    poll()
    const id = setInterval(poll, intervalMs)
    return () => { stop = true; clearInterval(id) }
  }, [intervalMs])
  return { health, unreachable }
}
