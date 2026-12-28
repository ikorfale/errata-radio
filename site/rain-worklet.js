// Runs on the audio thread: keeps the weather and the sleep timer itself, because a page asleep in a pocket has slow timers.
import { Engine, Weather, PLACES } from '/rain-engine.js?v=ccda6ef2';
registerProcessor('rain', class extends AudioWorkletProcessor {
  constructor(o) {
    super(); this.e = new Engine(sampleRate); for (const p in PLACES) this.e.bank(p);       // now, not in the middle of the rain
    this.m = o.processorOptions.mix; this.t0 = o.processorOptions.minutes; this.f0 = currentFrame; this.end = 0; this.span = 1; this.g = 0; this.goal = 1; this.tick = 0;
    this.port.onmessage = ({ data: d }) => {
      if (d.mix) { if (d.mix.thunder > .02 && this.m.thunder <= .02) this.e.strike(); this.m = d.mix }
      if ('timer' in d) { this.span = Math.min(600, d.timer * 20) || 1; this.end = d.timer ? currentTime + d.timer * 60 : 0 }
      if (d.stop) this.goal = 0;
    };
  }
  process(_, [out]) {
    const L = out[0], R = out[1] || new Float32Array(L.length), s = this.e.set, m = this.m;
    if (this.tick-- <= 0) { this.tick = 60; s.strength = Weather.strength(m.rain, m.drift, this.t0 + (currentFrame - this.f0) / sampleRate / 60) }
    s.sea = m.sea; s.wind = m.wind; s.brown = m.brown; s.thunder = m.thunder; s.place = m.place; this.e.render(L, R);
    let to = this.goal; if (to && this.end) { const x = Math.min(1, Math.max(0, (this.end - currentTime) / this.span)); to = x * x }
    const step = (this.goal ? .6 : 3) / sampleRate;
    for (let i = 0; i < L.length; i++) { this.g = this.g < to ? Math.min(to, this.g + step) : Math.max(to, this.g - step); L[i] *= this.g; R[i] *= this.g }
    if (this.g === 0 && (!this.goal || this.end && currentTime >= this.end)) { this.port.postMessage(this.goal ? 'timer' : 'stopped'); return false }
    return true;
  }
});
