import { useCallback, useState } from 'react'
import AppointmentList from '../components/AppointmentList'
import CallPanel from '../components/CallPanel'
import DoctorList from '../components/DoctorList'
import Header from '../components/Header'
import StatsStrip from '../components/StatsStrip'
import Toasts from '../components/Toasts'
import { useDashboard } from '../hooks/useDashboard'
import { useHealth } from '../hooks/useHealth'
import { useVoiceCall } from '../hooks/useVoiceCall'
import { api } from '../services/api'
import { formatDate, formatTime } from '../services/format'

export default function DashboardPage() {
  const [toasts, setToasts] = useState([])
  const dismiss = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const push = useCallback((toast) => {
    const id = crypto.randomUUID()
    setToasts((t) => [...t.slice(-3), { id, ...toast }])
    setTimeout(() => dismiss(id), 7000)
  }, [dismiss])

  const onEvent = useCallback((msg) => {
    const a = msg.appointment
    const when = `${formatDate(a.appointment_date)} at ${formatTime(a.appointment_time)}`
    if (msg.type === 'appointment_booked')
      push({ tone: 'success', title: 'Appointment booked', body: `${a.doctor_name}, ${when}, for ${a.phone}.` })
    else push({ tone: 'info', title: 'Appointment cancelled', body: `${a.doctor_name}, ${when}, for ${a.phone}.` })
  }, [push])

  const dash = useDashboard(onEvent)
  const { health, unreachable } = useHealth()
  const call = useVoiceCall()

  return (
    <div className="mx-auto max-w-[1280px] px-4 py-6 sm:px-8">
      <Toasts toasts={toasts} onDismiss={dismiss} />
      <Header health={health} unreachable={unreachable} live={dash.live} />

      {dash.error && (
        <div role="alert" className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-alert/30 bg-alert/5 px-4 py-3 text-sm text-alert">
          <span>{dash.error}</span>
          <button onClick={dash.refresh} className="rounded-full border border-alert/40 px-3 py-1 font-medium hover:bg-alert/10">Try again</button>
        </div>
      )}

      <main className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-10 lg:order-1">
          <StatsStrip stats={dash.stats} loading={dash.loading} />
          <AppointmentList appointments={dash.appointments} loading={dash.loading} highlightId={dash.highlightId}
            onCancel={async (id) => { await api.cancelAppointment(id); dash.refresh() }} />
          <DoctorList doctors={dash.doctors} loading={dash.loading} />
        </div>
        <aside className="lg:order-2 lg:sticky lg:top-6 lg:self-start">
          <CallPanel call={call} />
        </aside>
      </main>
    </div>
  )
}
