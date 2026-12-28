// Longwave Rain, the sound: a port of app/src/main/java/page/errata/rain/Engine.kt. Pure code, no Web Audio here:
// the same class runs in an AudioWorklet, in a Worker and in Node (web/test.js compares it with the Kotlin one).
export const PLACES = {          // body wash hiss drops rate cutoff level sea
  OPEN: [1, 1, 1, 1, 1, 18000, 1, 11000], ROOF: [.55, .30, .25, 3.4, .8, 7000, 2.3, 5500],
  TENT: [.8, .38, .15, 3.4, .7, 3000, 1.8, 3800], WINDOW: [1, .45, .08, 1.9, .4, 1100, 1.65, 1500],
};
const { PI, sin, exp, sqrt, min, max, tan } = Math, TAU = 2 * PI;

export const Weather = {
  wave: m => .40 * sin(TAU * m / 97) + .28 * sin(TAU * m / 41 + 1.3) + .20 * sin(TAU * m / 23.7 + 4.1) + .12 * sin(TAU * m / 11.3 + 2.2),
  strength: (base, drift, m) => base <= 0 ? 0 : min(1, max(.05, base + (drift ? .36 * Weather.wave(m) : 0))),
  level: s => s > .78 ? 4 : s > .62 ? 3 : s > .42 ? 2 : s > .26 ? 1 : 0,
  next(base, m) { const now = Weather.level(Weather.strength(base, true, m)); for (let k = 1; k <= 60; k++) { const l = Weather.level(Weather.strength(base, true, m + k)); if (l !== now) return [k, l > now] } return null },
};

class Noise {                    // xorshift32
  constructor(seed) { this.s = (Math.imul(seed | 0, 0x9E3779B1) ^ 0x5bd1e995) | 0 || 1 }
  bits() { let s = this.s; s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return this.s = s }
  white() { return this.bits() * 8.0656e-10 }
  unit() { return (this.bits() >>> 8) / 16777216 }
}
class Band {
  constructor(lo, hi, sr) {
    const l = tan(PI * lo / sr), h = tan(PI * min(hi, sr * .45) / sr), bw = h - l, w2 = l * h, n = 1 + bw + w2;
    this.b0 = bw / n; this.a1 = 2 * (w2 - 1) / n; this.a2 = (1 - bw + w2) / n; this.z1 = this.z2 = 0;
  }
  next(x) { const y = this.b0 * x + this.z1; this.z1 = this.z2 - this.a1 * y; this.z2 = -this.b0 * x - this.a2 * y; return y }
}

export function bank(place, sr, count = 220) {
  const order = Object.keys(PLACES).indexOf(place), r = new Noise(1927 + order), out = [];
  for (let k = 0; k < count; k++) {
    const size = r.unit() ** 2.2, wobble = .75 + .55 * r.unit(), u = r.unit(); let f, d, ring, splash, second = 0;
    if (place === 'OPEN') { f = 3600 * (1 - .78 * size) * wobble; d = (.003 + .005 * u) * (1 + 1.6 * size); ring = .35; splash = .9 }
    else if (place === 'ROOF') { f = 2300 * (1 - .72 * size) * wobble; d = (.008 + .014 * u) * (1 + size); ring = .85; splash = .55; second = .5 }
    else if (place === 'TENT') { f = 820 * (1 - .70 * size) * wobble; d = (.005 + .006 * u) * (1 + .8 * size); ring = .45; splash = .9 }
    else { f = 4300 * (1 - .66 * size) * wobble; d = (.0015 + .003 * u) * (1 + 1.4 * size); ring = .4; splash = .8; second = .2 }
    const n = min(.12 * sr | 0, 9 * d * sr | 0), band = new Band(f * .5, min(f * 2.4, 11000), sr), g = new Float32Array(n);
    const kr = exp(-1 / (d * sr)), ks = exp(-1 / (d * .7 * sr)), ka = exp(-1 / (.0006 * sr)), kc = exp(-1 / (.004 * sr));
    let e = 0, ringing = 1, splashing = 1, attack = 1, chirp = 1;
    for (let i = 0; i < n; i++) {
      const t = i / sr; let tone = sin(TAU * f * (t - .0009 * (1 - chirp))); if (second) tone += second * sin(TAU * f * 2.76 * t) * ringing;
      const v = (ring * tone * ringing + splash * band.next(r.white()) * splashing) * (1 - attack) * min(1, (n - 1 - i) / (.002 * sr));
      ringing *= kr; splashing *= ks; attack *= ka; chirp *= kc; g[i] = v; e += v * v;
    }
    const q = (.35 + 1.5 * size) / sqrt(max(e, 1e-12)); for (let i = 0; i < n; i++) g[i] *= q; out.push(g);
  }
  return out;
}

class Sea {
  constructor(r, sr) {
    this.r = r; this.sr = sr; this.waves = []; this.g = new Float64Array(6); this.d = new Float64Array(6); this.fizz = this.lpL = this.lpR = this.l = this.q = 0;
    this.b = [[45, 190], [45, 190], [190, 1300], [190, 1300], [1300, 7500], [1300, 7500]].map(([a, z]) => new Band(a, z, sr)); this.launch(-1.5); this.wait = 5;
  }
  launch(u) { if (this.waves.length < 6) this.waves.push({ u, size: .42 + .40 * this.r.unit() + (this.r.unit() < .16 ? .22 : 0), pan: (this.r.unit() - .5) * 1.1, slow: .85 + .5 * this.r.unit() }) }
  plan(n, cutoff) {
    const dt = n / this.sr, to = [.20, .20, .13, .13, .07, .07]; this.k = 1 - exp(-TAU * cutoff / this.sr);
    if ((this.wait -= dt) <= 0) { this.launch(-6); this.wait = 6.2 + 5.3 * this.r.unit() }
    for (const w of this.waves) {
      w.u += dt; const u = w.u / w.slow; if (u > 13) { w.gone = true; continue }
      const low = u < 0 ? exp(u / 1.3) : exp(-u / 1.7), mid = u < 0 ? exp(u / .75) : exp(-u / 1.4), foam = u < 0 ? .45 * exp(u / .5) : (.45 + .55 * min(1, u / .9)) * exp(-u / 2.4);
      const a = w.size * (1 - .45 * w.pan), b = w.size * (1 + .45 * w.pan);
      to[0] += low * a; to[1] += low * b; to[2] += mid * a; to[3] += mid * b; to[4] += foam * a; to[5] += foam * b;
    }
    if (this.waves.some(w => w.gone)) this.waves = this.waves.filter(w => !w.gone);
    for (let i = 0; i < 6; i++) this.d[i] = (to[i] - this.g[i]) / n;
  }
  next() {
    const g = this.g, d = this.d, B = this.b, r = this.r; for (let i = 0; i < 6; i++) g[i] += d[i];
    const a = r.white(), b = r.white(); this.fizz += .02 * (r.white() - this.fizz); const f = 1 + 3.2 * this.fizz;
    const x = B[0].next(a) * g[0] * 1.5 + B[2].next(b) * g[2] * .62 + B[4].next(a) * g[4] * .17 * f;
    const y = B[1].next(.35 * a + .94 * b) * g[1] * 1.5 + B[3].next(.2 * b + .98 * a) * g[3] * .62 + B[5].next(b) * g[5] * .17 * f;
    this.l = this.lpL += this.k * (x - this.lpL); this.q = this.lpR += this.k * (y - this.lpR);
  }
}

const soft = x => x > 3 ? 1 : x < -3 ? -1 : x * (27 + x * x) / (27 + 9 * x * x);

export class Engine {
  constructor(sr = 48000, seed = Math.random() * 2 ** 31) {
    this.sr = sr; this.r = new Noise(seed); this.sea_ = new Sea(new Noise(seed ^ 0x5ea), sr); this.banks = {};
    this.set = { strength: .55, sea: 0, brown: 0, wind: 0, thunder: 0, place: 'OPEN' };
    this.B = [[45, 260], [45, 260], [380, 2600], [380, 2600], [3200, 8500], [3200, 8500]].map(([a, z]) => new Band(a, z, sr));
    this.voices = []; this.clock = this.r.unit() * 1000; this.until = 0; this.lpL = this.lpR = this.b1 = this.b2 = 0;
    this.w = new Float64Array(6); this.r1 = new Band(38, 120, sr); this.r2 = new Band(90, 420, sr); this.air = this.swell = this.swellTo = 0;
    this.untilThunder = (20 + 40 * this.r.unit()) * sr | 0; this.rumble = 0; this.p = null;
  }
  bank(p) { return this.banks[p] ||= bank(p, this.sr) }
  strike() { if (this.rumble <= 0) this.untilThunder = this.sr * .4 | 0 }
  gust(a, b, c) { return 1 + .10 * sin(TAU * this.clock / a + c) + .07 * sin(TAU * this.clock / b + 2 * c) }
  gustiness() { const c = this.clock; return min(1, max(0, .46 + .24 * sin(TAU * c / 23.3 + 1.7 * sin(TAU * c / 61)) + .18 * sin(TAU * c / 9.1 + 2.1 * sin(TAU * c / 31)) + .10 * sin(TAU * c / 3.7 + 2 * sin(TAU * c / 13)))) }

  /** Fills two channels. Any length: a worklet asks for 128 at a time. */
  render(L, R, n = L.length) { for (let i = 0; i < n; i += 480) this.chunk(L, R, i, min(480, n - i)) }

  chunk(L, R, from, n) {
    const S = this.set, P = PLACES[S.place], sr = this.sr, k = 1 - exp(-n / (.35 * sr)), r = this.r, B = this.B, w = this.w, sea = this.sea_, bk = this.bank(S.place).length && this.banks[S.place];
    if (!this.p) { this.p = P.slice(); this.s = S.strength || .55; this.on = S.strength > 0 ? 1 : 0; this.se = S.sea; this.br = S.brown; this.wi = S.wind; this.th = S.thunder }
    const p = this.p; for (let i = 0; i < 8; i++) p[i] += (P[i] - p[i]) * k;
    if (S.strength > 0) this.s += (S.strength - this.s) * k;
    this.on += ((S.strength > 0 ? 1 : 0) - this.on) * k; if (S.strength <= 0 && this.on < 1e-4 && this.on) { this.on = 0; this.voices.length = 0 }
    this.se += (S.sea - this.se) * k; if (S.sea <= 0 && this.se < 1e-3) this.se = 0; this.br += (S.brown - this.br) * k; if (S.brown <= 0 && this.br < 1e-3) this.br = 0;
    this.wi += (S.wind - this.wi) * k; this.th += (S.thunder - this.th) * k; this.clock += n / sr;
    const { s, on, se, br, wi, th } = this, gu = this.gustiness(), gs = se * sqrt(se), gn = br * sqrt(br) * .0112 * sqrt(48000 / sr); if (se > 0) sea.plan(n, p[7]);
    const gb = p[0] * .50 * (.35 + .65 * s) * this.gust(29, 71, .4), gw = p[1] * .118 * (.40 + .60 * s) * this.gust(19, 53, 1.7) * (1 + .25 * wi * gu), gh = p[2] * .038 * (.30 + .70 * s) * this.gust(37, 13, 3);
    const lp = 1 - exp(-TAU * p[5] / sr), perSample = (22 + 150 * s) * p[4] / sr, level = p[6] * 1.3, leak = 1 - 168 / sr;
    const wf = 2 * sin(PI * (210 + 520 * gu * (.35 + .65 * wi) + 25 * sin(TAU * this.clock / 1.9)) / sr), wh = wf * 2.31, wg = wi * (.5 + .5 * gu) * (.11 + .156 * wi * wi);
    const e1 = se * se, e2 = br * br, e3 = wi * wi, room = 1 / sqrt(1 + .5 * (on + e1 + e2 + e3 - max(on, e1, e2, e3)));
    for (let i = 0; i < n; i++) {
      const a = r.white(), b = r.white() * .99 + a * .12, c = r.white(), d = r.white() * .99 + c * .12; let l = 0, q = 0;
      if (on > 0) {
        this.lpL += lp * ((B[0].next(a) * gb + B[2].next(c) * gw + B[4].next(b) * gh) * on - this.lpL); this.lpR += lp * ((B[1].next(b) * gb + B[3].next(d) * gw + B[5].next(a) * gh) * on - this.lpR); l = this.lpL; q = this.lpR;
        if ((this.until -= perSample) <= 0) {
          this.until -= Math.log(max(r.unit(), 1e-6));
          if (this.voices.length < 64) { const u = r.unit(), amp = (.12 * u * u * sqrt(u) + .018) * p[3] * on, pan = (r.unit() - .5) * 1.7; this.voices.push({ g: bk[r.unit() * bk.length | 0], i: 0, l: amp * sqrt((1 - pan) / 2), r: amp * sqrt((1 + pan) / 2) }) }
        }
        for (let j = this.voices.length - 1; j >= 0; j--) { const v = this.voices[j], x = v.g[v.i]; l += x * v.l; q += x * v.r; if (++v.i >= v.g.length) { const z = this.voices.pop(); if (z !== v) this.voices[j] = z } }
      }
      l *= level; q *= level;
      if (wg > 1e-5) {
        w[0] += wf * w[1]; w[1] += wf * (a - w[0] - .34 * w[1]); w[2] += wf * w[3]; w[3] += wf * (d - w[2] - .34 * w[3]); w[4] += wh * w[5]; w[5] += wh * (c - w[4] - .12 * w[5]);
        const x = w[5] * wi * .11; l += (w[1] * .8 + x * 1.1) * wg; q += (w[3] * .65 + w[1] * .15 + x * .9) * wg;
      }
      if (th > .01 || this.rumble > 0) {
        if (--this.untilThunder <= 0 && this.rumble <= 0) { this.len = this.rumble = (6 + 8 * r.unit()) * sr | 0; this.amp = .45 + .55 * r.unit(); this.pan = (r.unit() - .5) * 1.2; this.swell = 0; this.untilThunder = ((45 + 200 * r.unit() * (1.3 - th)) * sr | 0) + this.len }
        if (this.rumble > 0) {
          const done = 1 - this.rumble / this.len; if (this.rumble % 7200 === 0) this.swellTo = .25 + .75 * r.unit(); this.swell += (this.swellTo - this.swell) * .00009;
          const env = min(1, done * 14) * (1 - done) * (1 - done) * this.swell * this.amp * th * 1.3; this.air += .02 * (c - this.air);
          const x = (this.r1.next(b) * 5.2 + this.r2.next(this.air) * 9) * env; l += x * (1 - this.pan * .5) * .6; q += x * (1 + this.pan * .5) * .6; this.rumble--;
        }
      }
      if (se > 0) { sea.next(); l += sea.l * gs; q += sea.q * gs }
      if (br > 0) { this.b1 = this.b1 * leak + r.white(); this.b2 = this.b2 * leak + r.white(); l += (this.b1 + .4 * this.b2) * gn; q += (this.b2 + .4 * this.b1) * gn }
      L[from + i] = soft(l * room); R[from + i] = soft(q * room);
    }
  }
}
