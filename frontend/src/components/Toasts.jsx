import { CheckIcon, AlertIcon, XIcon } from './Icons'

export default function Toasts({ toasts, onDismiss }) {
  return (
    <div className="pointer-events-none fixed inset-x-4 top-4 z-50 flex flex-col items-end gap-2 sm:left-auto sm:w-96" role="status" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className="pointer-events-auto flex w-full animate-toast items-start gap-3 rounded-2xl border border-line bg-white p-4 shadow-[0_12px_32px_-12px_rgba(10,35,66,.35)]">
          <span className={`mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full text-white ${t.tone === 'error' ? 'bg-alert' : t.tone === 'info' ? 'bg-slate-500' : 'bg-signal'}`}>
            {t.tone === 'error' ? <AlertIcon className="h-4 w-4" /> : <CheckIcon className="h-4 w-4" />}
          </span>
          <div className="min-w-0 flex-1">
            <p className="font-medium leading-tight">{t.title}</p>
            {t.body && <p className="mt-0.5 text-sm text-slate2">{t.body}</p>}
          </div>
          <button onClick={() => onDismiss(t.id)} aria-label="Dismiss notification" className="text-slate2 hover:text-ink"><XIcon className="h-4 w-4" /></button>
        </div>
      ))}
    </div>
  )
}
