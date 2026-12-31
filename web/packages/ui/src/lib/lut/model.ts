// The camera model: a port of experiments/2026-11-09-film-portra/model2.py (render), chroma.py and the matrix helpers
// of fit_xp9.py (renormalise, find_A). Given the colour stages of a look it predicts the camera's JPEG colour of a
// white-balanced raw value. Keep it in step with the Python: experiments/2026-12-01-lut-camera-test/scripts/compare_lut_fit.py compares the two.
import { regionsOf, regionStage, REGION_WORDS, type Region } from './regions'

/** The committed model data (data/films/lut-model.json, web/scripts/export_lut_model.py). */
export interface ModelData {
  Xv: number[]
  K: number
  satPerGain: number
  clamp: number
  /** The patches of the test RAW. weight: how much its color fills in photographs (web/scripts/export_lut_model.py). */
  patches: { u: number[]; jpg: number[]; kind: number[]; weight: number[] }
}

/** The stock tables of the firmware that the model needs (never committed: firmwareFile.ts reads them from the reader's file). */
export interface FirmwareTables {
  base: number[]
  identity: number[]
  /** Natural's 12-region table (regions.ts), 1,514 words. */
  regions: number[]
}

export interface Model {
  xv: Float64Array
  K: number
  satPerGain: number
  clamp: number
  base: Float64Array
  ident: Float64Array
  regions: Region[]
}

/** The colour stages of a look, as the model takes them. */
export interface Stages {
  /** Three tone curves of 1,024 points. */
  G: Float64Array[]
  /** Saturation (gain × satPerGain). */
  sat: number
  S: ArrayLike<number>
  H: ArrayLike<number>
  /** The matrix the camera applies, 3 × 3 by rows (the art table renormalised, / 128). */
  P: ArrayLike<number>
  /** Whether Natural's 12-region table is on. */
  naturalRegions: boolean
}

/** A chroma curve as stored: x[16], y[16], slope[17]. */
export interface StoredCurve {
  x: number[]
  y: number[]
  s: number[]
}

export const CURVE_POINTS = 1024
/** The knots of the chroma curves (chroma.py XK). */
export const XK = [0, 28, 58, 88, 108, 128, 148, 168, 198, 228, 255]
export const M5300 = [418, -140, -22, -56, 360, -48, 14, -132, 374].map((v) => v / 256)
const SEC = [-1, 3, 5, 3, -1, 4, 5, 4, -1]

export function makeModel(data: ModelData, fw: FirmwareTables): Model {
  if (fw.base.length !== 256 || fw.identity.length !== 256 || fw.regions.length !== REGION_WORDS)
    throw new Error('the firmware tables have 256, 256 and 1,514 entries')
  return {
    xv: Float64Array.from(data.Xv),
    K: data.K,
    satPerGain: data.satPerGain,
    clamp: data.clamp,
    base: Float64Array.from(fw.base),
    ident: Float64Array.from(fw.identity),
    regions: regionsOf(fw.regions),
  }
}

/** numpy's round: halves to even. */
export function rint(x: number): number {
  const r = Math.round(x)
  return r - x === 0.5 && r % 2 !== 0 ? r - 1 : r
}

/** np.interp(x, arange(len(t)), t). */
export function tab(t: ArrayLike<number>, x: number): number {
  const n = t.length - 1
  if (!(x > 0)) return t[0] ?? 0
  if (x >= n) return t[n] ?? 0
  const i = Math.floor(x)
  const a = t[i] ?? 0
  return a + (x - i) * ((t[i + 1] ?? 0) - a)
}

/** np.interp(x, xp, fp) for rising xp. */
export function interp(x: number, xp: ArrayLike<number>, fp: ArrayLike<number>): number {
  const n = xp.length - 1
  if (x <= (xp[0] ?? 0)) return fp[0] ?? 0
  if (x >= (xp[n] ?? 0)) return fp[n] ?? 0
  let i = 0
  while ((xp[i + 1] ?? 0) < x) i++
  const x0 = xp[i] ?? 0
  const f0 = fp[i] ?? 0
  return f0 + ((x - x0) * ((fp[i + 1] ?? 0) - f0)) / ((xp[i + 1] ?? 0) - x0)
}

/** A channel less than this below 0 (raw codes) is 0 to the camera's tone curves (measured: experiments/2026-12-30-lut-natural-table). */
const BELOW_ZERO = 1.25
const zeroed = (v: number) => (v < 0 && v > -BELOW_ZERO ? 0 : v)

/** The table as an odd function: at 0 its first value, just below 0 minus that value. */
const odd = (t: ArrayLike<number>, x: number) => (x < 0 ? -tab(t, -x) : tab(t, x))

/**
 * model2.render(u, ..., chroma=None, clip=False) for one raw value: matrix, six-axis, tone curves, look table and
 * saturation, 12 regions; the RGB before the chroma curves, not clipped. Writes to out[at..at+2].
 */
export function renderPre(m: Model, st: Stages, u0: number, u1: number, u2: number, out: Float64Array, at: number) {
  const P = st.P
  const v = [
    (P[0] ?? 0) * u0 + (P[1] ?? 0) * u1 + (P[2] ?? 0) * u2,
    (P[3] ?? 0) * u0 + (P[4] ?? 0) * u1 + (P[5] ?? 0) * u2,
    (P[6] ?? 0) * u0 + (P[7] ?? 0) * u1 + (P[8] ?? 0) * u2,
  ] as [number, number, number]
  // six-axis (mocklib.comps): the largest channel's share and the secondary colour's share
  const at3 = (i: number) => (i === 0 ? v[0] : i === 1 ? v[1] : v[2])
  let o0 = 0
  if (v[1] > at3(o0)) o0 = 1
  if (v[2] > at3(o0)) o0 = 2
  const oa = (o0 + 1) % 3
  const ob = (o0 + 2) % 3
  const [o1, o2] = at3(oa) >= at3(ob) ? [oa, ob] : [ob, oa]
  const w1 = at3(o0) - at3(o1)
  const w2 = at3(o1) - at3(o2)
  const k2 = SEC[3 * o0 + o1] ?? 0
  const xv = m.xv
  const add = (k: number, w: number) => {
    if (!w) return
    const s = st.S[k] ?? 0
    const h = st.H[k] ?? 0
    for (let c = 0; c < 3; c++) v[c as 0 | 1 | 2] += w * (s * (xv[6 * k + c] ?? 0) + h * (xv[6 * k + 3 + c] ?? 0))
  }
  add(o0, w1)
  add(k2, w2)
  // tone: base gamma, then the look's curves (both odd), then the look table on luma
  const b0 = odd(st.G[0] ?? [], odd(m.base, m.K * zeroed(v[0]))) / 4
  const b1 = odd(st.G[1] ?? [], odd(m.base, m.K * zeroed(v[1]))) / 4
  const b2 = odd(st.G[2] ?? [], odd(m.base, m.K * zeroed(v[2]))) / 4
  const y = 0.299 * b0 + 0.587 * b1 + 0.114 * b2
  const yl = tab(m.ident, Math.max(y, 0)) / 4
  const cl = m.clamp
  YCC[0] = yl
  YCC[1] = Math.min(Math.max(0.564 * st.sat * (b2 - y), -cl), cl)
  YCC[2] = Math.min(Math.max(0.713 * st.sat * (b0 - y), -cl), cl)
  if (st.naturalRegions) regionStage(m.regions, YCC)
  ycc2rgb(YCC[0], YCC[1] + 128, YCC[2] + 128, out, at)
}
const YCC = new Float64Array(3)

function ycc2rgb(y: number, cb: number, cr: number, out: Float64Array, at: number) {
  const r = y + (cr - 128) * 1.402
  const b = y + (cb - 128) * 1.772
  out[at] = r
  out[at + 1] = (y - 0.299 * r - 0.114 * b) / 0.587
  out[at + 2] = b
}

/** chroma.apply with float curves (y at the knots XK), in place at out[at..at+2]. */
export function chromaFloat(out: Float64Array, at: number, cbYs: ArrayLike<number>, crYs: ArrayLike<number>) {
  const r = out[at] ?? 0
  const g = out[at + 1] ?? 0
  const b = out[at + 2] ?? 0
  const y = 0.299 * r + 0.587 * g + 0.114 * b
  ycc2rgb(y, interp(128 + (b - y) * 0.564, XK, cbYs), interp(128 + (r - y) * 0.713, XK, crYs), out, at)
}

function evBytes(c: number, k: StoredCurve): number {
  let i = 0
  while (i < 16 && (k.x[i] ?? 0) < c) i++
  if (i > 15) i = 15
  return (k.y[i] ?? 0) + ((k.s[i] ?? 0) * (c - (k.x[i] ?? 0))) / 128
}

/** chroma.apply with stored curves, as the camera evaluates them, in place. */
export function chromaStored(out: Float64Array, at: number, cb: StoredCurve, cr: StoredCurve) {
  const r = out[at] ?? 0
  const g = out[at + 1] ?? 0
  const b = out[at + 2] ?? 0
  const y = 0.299 * r + 0.587 * g + 0.114 * b
  ycc2rgb(y, evBytes(128 + (b - y) * 0.564, cb), evBytes(128 + (r - y) * 0.713, cr), out, at)
}

/** chroma.ys_of: 8 segment heights (as square roots) to y at the 11 knots. */
export function ysOf(q: ArrayLike<number>): number[] {
  const h = Array.from(q, (v) => v * v)
  const lo: number[] = []
  let s = 108
  for (let i = 3; i >= 0; i--) lo.unshift((s -= h[i] ?? 0))
  const hi: number[] = []
  s = 148
  for (let i = 4; i < 8; i++) hi.push((s += h[i] ?? 0))
  return [...lo, 108, 128, 148, ...hi]
}

/** chroma.q_of: y at the knots to the 8 segment heights. */
export function qOf(ys: ArrayLike<number>): number[] {
  const q: number[] = []
  for (let i = 0; i < 4; i++) q.push(Math.sqrt((ys[i + 1] ?? 0) - (ys[i] ?? 0)))
  for (let i = 6; i < 10; i++) q.push(Math.sqrt((ys[i + 1] ?? 0) - (ys[i] ?? 0)))
  return q
}

/** chroma.quantise: the bytes as stored, mutually consistent. */
export function quantise(ys: ArrayLike<number>): StoredCurve {
  const y = Array.from(ys, (v) => Math.min(Math.max(rint(v), 0), 255))
  y[4] = 108
  y[5] = 128
  y[6] = 148
  for (let i = 1; i < y.length; i++) y[i] = Math.max(y[i] ?? 0, y[i - 1] ?? 0)
  const sl = [0]
  for (let i = 1; i < XK.length; i++)
    sl.push(
      Math.min(Math.max(rint((128 * ((y[i] ?? 0) - (y[i - 1] ?? 0))) / ((XK[i] ?? 0) - (XK[i - 1] ?? 0))), 0), 255),
    )
  const pad = 16 - XK.length
  const last = (a: number[]) => a[a.length - 1] ?? 0
  return {
    x: [...XK, ...Array<number>(pad).fill(255)],
    y: [...y, ...Array<number>(pad).fill(last(y))],
    s: [...sl, ...Array<number>(pad + 1).fill(last(sl))],
  }
}

// ---- the art matrix (fit_xp9.renormalise, find_A) ----

const M7 = M5300.map((v) => rint(v * 128))

function mul3(a: ArrayLike<number>, b: ArrayLike<number>): number[] {
  const out: number[] = []
  for (let i = 0; i < 3; i++)
    for (let j = 0; j < 3; j++) {
      let s = 0
      for (let k = 0; k < 3; k++) s += (a[3 * i + k] ?? 0) * (b[3 * k + j] ?? 0)
      out.push(s)
    }
  return out
}

function inv3(m: number[]): number[] {
  const [a = 0, b = 0, c = 0, d = 0, e = 0, f = 0, g = 0, h = 0, i = 0] = m
  const A = e * i - f * h
  const B = -(d * i - f * g)
  const C = d * h - e * g
  const det = a * A + b * B + c * C
  return [
    A,
    -(b * i - c * h),
    b * f - c * e,
    B,
    a * i - c * g,
    -(a * f - c * d),
    C,
    -(a * h - b * g),
    a * e - b * d,
  ].map((v) => v / det)
}

const MINV = inv3(M5300)

/** Art table (×256) to the 7-bit matrix the camera loads (×128), as the code at 0x7E56C4C2 does it. */
export function renormalise(A256: ArrayLike<number>): number[] {
  const p = mul3(A256, M7).map((v) => Math.floor(v / 256))
  p[1] = (p[1] ?? 0) & ~1
  if (((p[3] ?? 0) + (p[5] ?? 0)) & 1) {
    p[3] = (p[3] ?? 0) & ~1
    p[5] = (p[5] ?? 0) & ~1
  }
  p[7] = (p[7] ?? 0) & ~1
  for (let i = 0; i < 3; i++)
    p[4 * i] = 128 - ((p[3 * i] ?? 0) + (p[3 * i + 1] ?? 0) + (p[3 * i + 2] ?? 0) - (p[4 * i] ?? 0))
  return p
}

/** Integer art table (×256, rows summing to 256) whose renormalised matrix is nearest the wanted one (P, /128). */
export function findA(Pt: ArrayLike<number>): number[] {
  const A = mul3(Pt, MINV).map((v) => rint(v * 256))
  for (let i = 0; i < 3; i++)
    A[4 * i] = (A[4 * i] ?? 0) + 256 - ((A[3 * i] ?? 0) + (A[3 * i + 1] ?? 0) + (A[3 * i + 2] ?? 0))
  const error = (T: number[]) => renormalise(T).reduce((s, v, k) => s + Math.abs(v - (Pt[k] ?? 0) * 128), 0)
  let best = 1e9
  let bA = A
  for (let round = 0; round < 4; round++) {
    let improved = false
    for (let i = 0; i < 3; i++)
      for (let j = 0; j < 3; j++) {
        if (i === j) continue
        for (const d of [-2, -1, 1, 2]) {
          const T = [...bA]
          T[3 * i + j] = (T[3 * i + j] ?? 0) + d
          T[4 * i] = (T[4 * i] ?? 0) - d
          const e = error(T)
          if (e < best - 1e-9) {
            best = e
            bA = T
            improved = true
          }
        }
      }
    if (!improved) break
  }
  return bA
}
