import logo from '../assets/logo.svg'

export default function Header({ health, unreachable, live }) {
  let tone = 'bg-slate-300', text = 'Checking assistant'
  if (unreachable) { tone = 'bg-alert'; text = 'Backend offline' }
  else if (health) {
    if (!health.ollama_running) { tone = 'bg-alert'; text = 'Ollama is not running' }
    else if (!health.ollama_model_available) { tone = 'bg-amber-400'; text = `Model ${health.ollama_model} not installed` }
    else { tone = 'bg-signal'; text = `Assistant ready · ${health.ollama_model}` }
  }
  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-5">
      <div className="flex items-center gap-3">
        <img src={logo} alt="" className="h-10 w-10" />
        <div>
          <h1 className="font-display text-2xl leading-none">CityCare Clinic</h1>
          <p className="mt-1 text-sm text-slate2">Appointments, booked by voice or from here</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-sm text-slate2">
        <span title={health?.detail || ''} className="flex items-center gap-2 rounded-full border border-line px-3 py-1.5">
          <span className={`h-2 w-2 rounded-full ${tone}`} />{text}
        </span>
        {health && !unreachable && (
          <span className="rounded-full border border-line px-3 py-1.5">Voice: {health.stt_provider} in, {health.tts_provider} out</span>
        )}
        <span className="flex items-center gap-2 rounded-full border border-line px-3 py-1.5">
          <span className={`h-2 w-2 rounded-full ${live ? 'bg-signal' : 'bg-slate-300'}`} />{live ? 'Live updates on' : 'Reconnecting'}
        </span>
      </div>
    </header>
  )
}
