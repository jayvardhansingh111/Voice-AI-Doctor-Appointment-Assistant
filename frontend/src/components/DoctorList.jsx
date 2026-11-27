import { useMemo, useState } from 'react'
import { formatDate, formatTime, initials } from '../services/format'
import { SearchIcon } from './Icons'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function groupByDate(slots) {
  const map = new Map()
  slots.forEach((s) => map.set(s.slot_date, [...(map.get(s.slot_date) || []), s.slot_time]))
  return [...map.entries()].slice(0, 2)
}

export default function DoctorList({ doctors, loading }) {
  const [q, setQ] = useState('')
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return needle ? doctors.filter((d) => `${d.name} ${d.specialization}`.toLowerCase().includes(needle)) : doctors
  }, [doctors, q])

  return (
    <section aria-labelledby="doctors-h">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <h2 id="doctors-h" className="font-display text-2xl">Doctors</h2>
        <label className="relative block w-full sm:w-64">
          <span className="sr-only">Search doctors by name or specialization</span>
          <SearchIcon className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate2" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name or specialization"
            className="w-full rounded-full border border-line bg-white py-2 pl-9 pr-4 text-sm placeholder:text-slate2/70" />
        </label>
      </div>

      <ul className="divide-y divide-line rounded-2xl border border-line">
        {loading && [0, 1, 2].map((i) => <li key={i} className="h-28 animate-pulse bg-mist" />)}
        {!loading && shown.length === 0 && (
          <li className="px-5 py-10 text-center text-sm text-slate2">No doctor matches “{q}”. Try a specialty such as cardiology or dermatology.</li>
        )}
        {shown.map((d) => (
          <li key={d.id} className="flex flex-col gap-4 p-5 md:flex-row md:items-start">
            <div className="flex items-center gap-4 md:w-64 md:shrink-0">
              <span className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-cobalt-soft font-display text-lg text-cobalt-dark" aria-hidden>{initials(d.name)}</span>
              <div>
                <h3 className="font-medium leading-tight">{d.name}</h3>
                <p className="text-sm text-slate2">{d.specialization}</p>
              </div>
            </div>
            <div className="flex-1 space-y-3">
              <div className="flex flex-wrap items-center gap-1.5">
                {DAYS.map((day) => {
                  const on = d.available_days.includes(day)
                  return <span key={day} aria-label={`${day} ${on ? 'available' : 'unavailable'}`}
                    className={`rounded-md px-2 py-0.5 text-xs ${on ? 'bg-cobalt text-white' : 'text-slate-400 line-through decoration-slate-300'}`}>{day}</span>
                })}
                <span className="ml-1 text-xs text-slate2">{d.open_slots} open slots</span>
              </div>
              {d.upcoming_slots.length === 0 ? (
                <p className="text-sm text-slate2">No open slots in the next two weeks.</p>
              ) : groupByDate(d.upcoming_slots).map(([date, times]) => (
                <div key={date} className="flex flex-wrap items-center gap-1.5">
                  <span className="w-24 text-sm font-medium">{formatDate(date)}</span>
                  {times.slice(0, 6).map((t) => <span key={t} className="rounded-full border border-line px-2.5 py-0.5 text-xs tabular-nums">{formatTime(t)}</span>)}
                  {times.length > 6 && <span className="text-xs text-slate2">+{times.length - 6} more</span>}
                </div>
              ))}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
