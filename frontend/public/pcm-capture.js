// Runs on the audio thread. Converts mic audio (usually 44.1/48 kHz float) to 16 kHz mono PCM16
// by box-filter averaging, and posts ~40 ms chunks to the main thread.
class PCMCapture extends AudioWorkletProcessor {
  constructor(options) {
    super()
    this.ratio = sampleRate / (options.processorOptions?.targetRate || 16000)
    this.pos = 0
    this.sum = 0
    this.n = 0
    this.out = new Int16Array(640)
    this.len = 0
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0]
    if (!ch) return true
    for (let i = 0; i < ch.length; i++) {
      this.sum += ch[i]
      this.n++
      this.pos++
      if (this.pos >= this.ratio) {
        this.pos -= this.ratio
        const v = Math.max(-1, Math.min(1, this.sum / this.n))
        this.out[this.len++] = v < 0 ? v * 0x8000 : v * 0x7fff
        this.sum = 0
        this.n = 0
        if (this.len === this.out.length) {
          const chunk = this.out.slice(0)
          this.port.postMessage(chunk.buffer, [chunk.buffer])
          this.len = 0
        }
      }
    }
    return true
  }
}
registerProcessor('pcm-capture', PCMCapture)
