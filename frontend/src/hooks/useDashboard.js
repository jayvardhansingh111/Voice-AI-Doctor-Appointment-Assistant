import { useCallback, useEffect, useRef, useState } from 'react'
import { api, wsUrl } from '../services/api'

/**
 * Loads stats, doctors and appointments, and keeps them fresh: any booking or cancellation
 * (from a voice call or another browser tab) arrives on /ws/events and triggers a refetch.
 */
export function useDashboard(onNotify) {
  const [data, setData] = useState({ stats: null, doctors: [], appointments: [] })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [live, setLive] = useState(false)
  const [highlightId, setHighlightId] = useState(null)
  const notifyRef = useRef(onNotify)
  notifyRef.current = onNotify

  const refresh = useCallback(async () => {
    try {
      const [stats, doctors, appointments] = await Promise.all([api.stats(), api.doctors(), api.appointments()])
      setData({ stats, doctors, appointments })
      setError(null)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refresh()
    let ws, retry, closed = false
    const connect = () => {
      ws = new WebSocket(wsUrl('/ws/events'))
      ws.onopen = () => { setLive(true); refresh() }
      ws.onmessage = (e) => {
        const msg = JSON.parse(e.data)
        if (msg.type === 'appointment_booked' || msg.type === 'appointment_cancelled') {
          setHighlightId(msg.appointment.id)
          notifyRef.current?.(msg)
          refresh()
        }
      }
      ws.onclose = () => {
        setLive(false)
        if (!closed) retry = setTimeout(connect, 2500)
      }
    }
    connect()
    const ping = setInterval(() => ws?.readyState === 1 && ws.send('ping'), 25000)
    return () => { closed = true; clearTimeout(retry); clearInterval(ping); ws?.close() }
  }, [refresh])

  return { ...data, loading, error, live, highlightId, refresh }
}
