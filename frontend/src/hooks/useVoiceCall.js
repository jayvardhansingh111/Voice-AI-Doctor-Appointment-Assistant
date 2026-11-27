import { useCallback, useEffect, useRef, useState } from 'react'
import { VoiceClient } from '../services/voiceClient'

const TOOL_LABELS = {
  check_doctor_availability: 'Checking doctor availability',
  book_appointment: 'Booking the appointment',
  cancel_appointment: 'Cancelling the appointment',
}

/** status: idle | connecting | connected | ended | error */
export function useVoiceCall() {
  const clientRef = useRef(null)
  const [status, setStatus] = useState('idle')
  const [muted, setMuted] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [transcript, setTranscript] = useState([])
  const [activity, setActivity] = useState(null)
  const [error, setError] = useState(null)
  const [duration, setDuration] = useState(0)
  const startedAt = useRef(null)

  useEffect(() => {
    if (status !== 'connected') return
    startedAt.current = Date.now()
    setDuration(0)
    const id = setInterval(() => setDuration(Math.floor((Date.now() - startedAt.current) / 1000)), 500)
    return () => clearInterval(id)
  }, [status])

  const start = useCallback(async () => {
    clientRef.current?.stop()
    setTranscript([]); setError(null); setMuted(false); setSpeaking(false); setActivity(null)
    const client = new VoiceClient({
      onStatus: setStatus,
      onError: setError,
      onSpeaking: setSpeaking,
      onTranscript: (role, text) => setTranscript((t) => [...t, { id: crypto.randomUUID(), role, text }]),
      onTool: (m) => setActivity(m.status === 'running' ? TOOL_LABELS[m.name] || 'Working' : null),
    })
    clientRef.current = client
    await client.start()
  }, [])

  const end = useCallback(() => { clientRef.current?.stop(); setSpeaking(false); setActivity(null) }, [])
  const toggleMute = useCallback(() => {
    setMuted((m) => { clientRef.current?.setMuted(!m); return !m })
  }, [])
  const getSource = useCallback(() => clientRef.current?.activeSource() ?? null, [])

  useEffect(() => () => clientRef.current?.stop(), [])

  return { status, muted, speaking, transcript, activity, error, duration, start, end, toggleMute, getSource }
}
