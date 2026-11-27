import { useState } from 'react'
import { formatDate, formatTime } from '../services/format'

const FILTERS = [['all', 'All'], ['booked', 'Upcoming'], ['completed', 'Completed'], ['cancelled', 'Cancelled']]
const PILL = {
  booked: 'bg-cobalt-soft text-cobalt-dark',
  completed: 'bg-emerald-50 text-emerald-800',
  cancelled: 'bg-slate-100 text-slate-500',
}
const LABEL = { booked: 'Upcoming', completed: 'Completed', cancelled: 'Cancelled' }

export default function AppointmentList({ appointments, loading, highlightId, onCancel }) {
  const [filter, setFilter] = useState('all')
  const [confirming, setConfirming] = useState(null)
  const [busy, setBusy] = useState(null)
  const [failure, setFailure] = useState(null)

  const rows = filter === 'all' ? appointments : appointments.filter((a) => a.status === filter)
  const count = (key) => (key === 'all' ? appointments.length : appointments.filter((a) => a.status === key).length)

  const cancel = async (id) => {
    setBusy(id); setFailure(null)
    try { await onCancel(id); setConfirming(null) }
    catch (e) { setFailure(e.message) }
    finally { setBusy(null) }
  }

  return (
    <section aria-labelledby="appts-h">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <h2 id="appts-h" className="font-display text-2xl">Appointments</h2>
        <div role="tablist" aria-label="Filter appointments" className="flex gap-1 rounded-full bg-mist p-1 text-sm">
          {FILTERS.map(([key, label]) => (
            <button key={key} role="tab" aria-selected={filter === key} onClick={() => setFilter(key)}
              className={`rounded-full px-3 py-1 transition-colors ${filter === key ? 'bg-white text-cobalt-dark shadow-sm' : 'text-slate2 hover:text-ink'}`}>
              {label} <span className="tabular-nums text-xs opacity-70">{count(key)}</span>
            </button>
          ))}
        </div>
      </div>

      {failure && <p role="alert" className="mb-3 rounded-xl border border-alert/30 bg-alert/5 px-4 py-2 text-sm text-alert">{failure}</p>}

      <div className="overflow-x-auto rounded-2xl border border-line">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="bg-mist text-slate2">
            <tr>{['Patient phone', 'Doctor', 'Date', 'Time', 'Status', ''].map((h, i) => <th key={i} scope="col" className="px-4 py-3 font-medium">{h}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-line">
            {loading && [0, 1, 2].map((i) => <tr key={i}><td colSpan={6} className="h-14 animate-pulse bg-mist/60" /></tr>)}
            {!loading && rows.length === 0 && (
              <tr><td colSpan={6} className="px-4 py-12 text-center text-slate2">
                {filter === 'all' ? 'No appointments yet. Start a call and ask Clara to book one.' : `No ${LABEL[filter].toLowerCase()} appointments.`}
              </td></tr>
            )}
            {rows.map((a) => (
              <tr key={a.id} className={a.id === highlightId ? 'animate-flash' : ''}>
                <td className="px-4 py-3 tabular-nums">{a.phone}</td>
                <td className="px-4 py-3"><span className="font-medium">{a.doctor_name}</span><span className="block text-xs text-slate2">{a.specialization}</span></td>
                <td className="px-4 py-3">{formatDate(a.appointment_date, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })}</td>
                <td className="px-4 py-3 tabular-nums">{formatTime(a.appointment_time)}</td>
                <td className="px-4 py-3"><span className={`rounded-full px-2.5 py-1 text-xs font-medium ${PILL[a.status]}`}>{LABEL[a.status]}</span></td>
                <td className="px-4 py-3 text-right">
                  {a.status === 'booked' && (confirming === a.id ? (
                    <span className="inline-flex items-center gap-2">
                      <button onClick={() => cancel(a.id)} disabled={busy === a.id} className="rounded-full bg-alert px-3 py-1 text-xs font-medium text-white disabled:opacity-60">{busy === a.id ? 'Cancelling…' : 'Confirm cancel'}</button>
                      <button onClick={() => setConfirming(null)} disabled={busy === a.id} className="text-xs text-slate2 hover:text-ink">Keep</button>
                    </span>
                  ) : (
                    <button onClick={() => { setFailure(null); setConfirming(a.id) }} className="rounded-full border border-line px-3 py-1 text-xs text-alert transition-colors hover:border-alert/40 hover:bg-alert/5">Cancel appointment</button>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
