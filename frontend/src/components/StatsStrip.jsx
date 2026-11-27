const ITEMS = [
  ['total_doctors', 'Doctors'],
  ['available_slots', 'Open slots'],
  ['total_appointments', 'Appointments'],
  ['completed_bookings', 'Completed'],
]

export default function StatsStrip({ stats, loading }) {
  return (
    <dl className="grid grid-cols-2 overflow-hidden rounded-2xl border border-line bg-mist sm:grid-cols-4">
      {ITEMS.map(([key, label], i) => (
        <div key={key} className={`px-5 py-4 ${i % 2 ? 'border-l border-line' : ''} ${i > 1 ? 'border-t border-line sm:border-t-0' : ''} ${i > 0 ? 'sm:border-l' : ''}`}>
          <dt className="text-sm text-slate2">{label}</dt>
          <dd className="mt-1 font-display text-4xl tabular-nums text-cobalt-dark">
            {loading || !stats ? <span className="inline-block h-9 w-12 animate-pulse rounded bg-cobalt-soft" /> : stats[key]}
          </dd>
        </div>
      ))}
    </dl>
  )
}
