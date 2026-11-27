import { wsUrl } from './api'

const OUT_RATE = 24000 // must match backend OUTPUT_SAMPLE_RATE

/**
 * Browser side of the call: captures the mic (Web Audio -> 16 kHz PCM16) and streams it
 * over a WebSocket; plays the PCM16 audio that comes back and relays JSON control messages.
 */
export class VoiceClient {
  constructor(cb) {
    this.cb = cb // { onStatus, onTranscript, onSpeaking, onTool, onError }
    this.muted = false
    this.ready = false
    this.closedByUser = false
    this.sources = new Set()
    this.nextTime = 0
  }

  async start() {
    this.cb.onStatus('connecting')
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
    } catch {
      return this.fail('Microphone access was blocked. Allow the microphone in your browser and try again.')
    }
    try {
      this.ctx = new (window.AudioContext || window.webkitAudioContext)()
      await this.ctx.resume()
      await this.ctx.audioWorklet.addModule('/pcm-capture.js')
    } catch {
      return this.fail('This browser does not support the audio features needed for calls.')
    }

    this.micAnalyser = this.makeAnalyser()
    this.botAnalyser = this.makeAnalyser()
    this.botAnalyser.connect(this.ctx.destination)

    const mic = this.ctx.createMediaStreamSource(this.stream)
    mic.connect(this.micAnalyser)
    this.worklet = new AudioWorkletNode(this.ctx, 'pcm-capture', { processorOptions: { targetRate: 16000 } })
    this.worklet.port.onmessage = (e) => {
      if (this.ready && !this.muted && this.ws?.readyState === WebSocket.OPEN) this.ws.send(e.data)
    }
    const silent = this.ctx.createGain()
    silent.gain.value = 0 // keeps the worklet running without playing the mic back
    mic.connect(this.worklet)
    this.worklet.connect(silent).connect(this.ctx.destination)

    this.ws = new WebSocket(wsUrl('/ws/voice'))
    this.ws.binaryType = 'arraybuffer'
    this.timeout = setTimeout(() => !this.ready && this.fail('The assistant took too long to answer. Check that the backend and Ollama are running.'), 60000)
    this.ws.onmessage = (e) => (typeof e.data === 'string' ? this.onControl(JSON.parse(e.data)) : this.playPcm(e.data))
    this.ws.onerror = () => this.fail('Cannot reach the voice server. Is the backend running on port 8000?')
    this.ws.onclose = () => {
      if (this.closedByUser || this.failed) return
      this.cleanup()
      this.cb.onStatus(this.ready ? 'ended' : 'error')
    }
  }

  onControl(msg) {
    if (msg.type === 'ready') {
      this.ready = true
      clearTimeout(this.timeout)
      this.cb.onStatus('connected')
    } else if (msg.type === 'transcript') this.cb.onTranscript(msg.role, msg.text)
    else if (msg.type === 'tool') this.cb.onTool(msg)
    else if (msg.type === 'interrupt') this.stopPlayback()
    else if (msg.type === 'error') this.fail(msg.message)
  }

  playPcm(arrayBuffer) {
    if (!this.ctx || arrayBuffer.byteLength < 2) return
    const pcm = new Int16Array(arrayBuffer, 0, Math.floor(arrayBuffer.byteLength / 2))
    const buf = this.ctx.createBuffer(1, pcm.length, OUT_RATE)
    const data = buf.getChannelData(0)
    for (let i = 0; i < pcm.length; i++) data[i] = pcm[i] / 32768
    const src = this.ctx.createBufferSource()
    src.buffer = buf
    src.connect(this.botAnalyser)
    const startAt = Math.max(this.ctx.currentTime + 0.03, this.nextTime)
    this.nextTime = startAt + buf.duration
    this.sources.add(src)
    this.cb.onSpeaking(true)
    src.onended = () => {
      this.sources.delete(src)
      if (this.sources.size === 0) this.cb.onSpeaking(false)
    }
    src.start(startAt)
  }

  stopPlayback() {
    this.sources.forEach((s) => { try { s.stop() } catch { /* already stopped */ } })
    this.sources.clear()
    this.nextTime = 0
    this.cb.onSpeaking(false)
  }

  makeAnalyser() {
    const a = this.ctx.createAnalyser()
    a.fftSize = 1024
    a.smoothingTimeConstant = 0.6
    return a
  }

  /** Source for the waveform: the assistant while it talks, otherwise your mic. */
  activeSource() {
    if (!this.ctx) return null
    if (this.sources.size > 0) return { analyser: this.botAnalyser, kind: 'bot', gain: 1.6 }
    if (this.ready && !this.muted) return { analyser: this.micAnalyser, kind: 'user', gain: 3 }
    return null
  }

  setMuted(m) { this.muted = m }

  fail(message) {
    if (this.failed) return
    this.failed = true
    this.cleanup()
    this.cb.onError(message)
    this.cb.onStatus('error')
  }

  stop() {
    this.closedByUser = true
    this.cleanup()
    this.cb.onStatus('ended')
  }

  cleanup() {
    clearTimeout(this.timeout)
    this.stopPlayback()
    try { this.ws?.close() } catch { /* ignore */ }
    this.stream?.getTracks().forEach((t) => t.stop())
    try { this.worklet?.disconnect() } catch { /* ignore */ }
    this.ctx?.close().catch(() => {})
    this.ctx = null
  }
}
