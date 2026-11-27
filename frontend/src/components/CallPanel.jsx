import { useEffect, useRef } from 'react'
import { formatDuration } from '../services/format'
import { MicIcon, MicOffIcon, PhoneIcon, PhoneOffIcon } from './Icons'
import Waveform from './Waveform'

const STATUS = {
  idle: { label: 'Ready to call', dot: 'bg-slate-400' },
  connecting: { label: 'Connecting', dot: 'bg-amber-300 animate-pulse' },
  connected: { label: 'Connected', dot: 'bg-signal' },
  ended: { label: 'Ended', dot: 'bg-slate-400' },
  error: { label: 'Call failed', dot: 'bg-alert' },
}

export default function CallPanel({ call }) {
  const { status, muted, speaking, transcript, activity, error, duration, start, end, toggleMute, getSource } = call
  const inCall = status === 'connecting' || status === 'connected'
  const scroller = useRef(null)

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' })
  }, [transcript.length, activity])

  const hint = status === 'connected'
    ? speaking ? 'Clara is speaking' : muted ? 'Your microphone is muted' : 'Listening'
    : status === 'connecting' ? 'Setting up the call' : 'Press Start call and say what you need'

  return (
    <section aria-label="AI voice call" className="on-dark flex h-[640px] max-h-[calc(100vh-3rem)] min-h-[560px] flex-col overflow-hidden rounded-[2rem] bg-ink text-white shadow-[0_24px_60px_-20px_rgba(10,35,66,.55)] ring-1 ring-white/10">
      <header className="flex items-center justify-between px-6 pt-5 text-sm">
        <span className="flex items-center gap-2" role="status" aria-live="polite">
          <span className={`h-2 w-2 rounded-full ${STATUS[status].dot}`} />
          {STATUS[status].label}
        </span>
        <span className="tabular-nums text-white/70" aria-label="Call duration">{formatDuration(duration)}</span>
      </header>

      <div className="flex flex-col items-center px-6 pt-5 text-center">
        <div className="relative">
          {speaking && <span className="absolute inset-0 rounded-full bg-cobalt/60 animate-ring" />}
          {speaking && <span className="absolute inset-0 rounded-full bg-cobalt/60 animate-ring [animation-delay:.5s]" />}
          <div className={`relative grid h-20 w-20 place-items-center rounded-full bg-cobalt font-display text-3xl transition-shadow ${speaking ? 'shadow-[0_0_0_4px_rgba(143,184,255,.45)]' : ''}`}>C</div>
        </div>
        <h2 className="mt-3 font-display text-xl">Clara</h2>
        <p className="text-sm text-white/60">CityCare reception</p>
        <p className="mt-2 h-5 text-sm text-[#9CC1FF]" aria-live="polite">{hint}</p>
      </div>

      <Waveform getSource={getSource} className="mt-2 h-20 shrink-0" />

      <div ref={scroller} className="scroll-thin mx-4 mt-2 flex-1 space-y-2 overflow-y-auto rounded-2xl bg-white/[.06] p-3" aria-label="Live transcript" aria-live="polite">
        {transcript.length === 0 && !error && (
          <p className="px-2 py-6 text-center text-sm leading-relaxed text-white/50">
            The conversation appears here as you speak. Try: “I need to see a cardiologist this week.”
          </p>
        )}
        {transcript.map((m) => (
          <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <p className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-sm leading-snug ${m.role === 'user' ? 'rounded-br-md bg-white text-ink' : 'rounded-bl-md bg-cobalt text-white'}`}>
              {m.text}
            </p>
          </div>
        ))}
        {activity && (
          <p className="flex items-center gap-2 px-2 text-xs text-[#9CC1FF]">
            {activity}
            <span className="flex gap-0.5">{[0, 1, 2].map((i) => <span key={i} className="h-1 w-1 rounded-full bg-current animate-dots" style={{ animationDelay: `${i * 0.2}s` }} />)}</span>
          </p>
        )}
        {error && <p role="alert" className="rounded-xl bg-alert/20 px-3 py-2 text-sm text-[#FFB4AB]">{error}</p>}
      </div>

      <footer className="flex items-center justify-center gap-5 px-6 py-5">
        <button type="button" onClick={toggleMute} disabled={status !== 'connected'} aria-pressed={muted}
          aria-label={muted ? 'Unmute microphone' : 'Mute microphone'}
          className={`grid h-12 w-12 place-items-center rounded-full transition-colors disabled:opacity-30 ${muted ? 'bg-white text-ink' : 'bg-white/10 hover:bg-white/20'}`}>
          {muted ? <MicOffIcon /> : <MicIcon />}
        </button>
        {inCall ? (
          <button type="button" onClick={end} className="flex h-14 items-center gap-2 rounded-full bg-alert px-7 font-medium transition-transform active:scale-95 hover:brightness-110">
            <PhoneOffIcon /> End call
          </button>
        ) : (
          <button type="button" onClick={start} className="flex h-14 items-center gap-2 rounded-full bg-signal px-7 font-medium transition-transform active:scale-95 hover:brightness-110">
            <PhoneIcon /> {status === 'idle' ? 'Start call' : 'Call again'}
          </button>
        )}
        <span className="w-12" aria-hidden />
      </footer>
    </section>
  )
}
