// The source of truth of the LUT fit, with lm.ts. web/scripts/fit_lut_lm.py repeats both; cli/tests/test_lut_parity.py compares them.
// Fit a LUT as a film simulation: a port of experiments/2026-11-22-lut-import/scripts/fit_lut.py (input sRGB; model
// only, no camera reading). The target of each patch of the test RAW is the LUT applied to stock Natural's JPEG of it;
// the fit finds the colour stages whose predicted JPEG is nearest in ΔE2000. Same parameters, bounds, weights,
// starts and rounding as the Python; the optimiser is lm.ts instead of scipy.

import { de2000, srgbToLab } from './color'
import { hypot } from './dmath'
import { HIGHLIGHT_L, KIND, score, type Score } from './groups'
import { lm } from './lm'
import {
  chromaFloat,
  chromaStored,
  CURVE_POINTS,
  findA,
  interp,
  M5300,
  qOf,
  quantise,
  renderPre,
  renormalise,
  rint,
  tab,
  XK,
  ysOf,
  type Model,
  type ModelData,
  type Stages,
  type StoredCurve,
} from './model'

const KN = 16
const KX = Array.from({ length: KN }, (_, k) => (k * (CURVE_POINTS - 1)) / (KN - 1))
const I_SAT = 3 * KN
const I_S = I_SAT + 1
const I_H = I_S + 6
const I_P = I_H + 6
const I_Q = I_P + 6
const N_PARAMS = I_Q + 16

export interface FitOptions {
  edgeWeight?: number
  robust?: number
  /** Two starts (neutral and the LUT's grays) instead of three. */
  fast?: boolean
  onProgress?: (stage: string, nfev: number, cost: number) => void
}

export interface Fit {
  G: Float64Array[]
  gain: number
  S: number[]
  H: number[]
  /** Art table ×256, by rows. */
  A: number[]
  cb: StoredCurve
  cr: StoredCurve
  mono: boolean
  score: Score
  /** The model's prediction of each patch, 8-bit RGB (n × 3), and the patches' Natural JPEG: for the preview. */
  predicted: Float64Array
  /** Per-patch ΔE between prediction and target. */
  de: Float64Array
  costs: Record<string, number>
  /** How much lighter the camera makes the LUT's near-white grays (target L* above 85), in L*: negative is darker. */
  highlightShift: number
  /** Whether the saturation gain or a six-axis value is at the end of its range: the LUT asks for more than the camera gives. */
  atLimit: boolean
}

/** fit_xp9.curves: 16 knots per channel (square roots of the rises) to 1,024-point curves. */
export function curvesOf(p: ArrayLike<number>): Float64Array[] {
  return [0, 1, 2].map((c) => {
    const ys: number[] = []
    let s = 0
    for (let k = 0; k < KN; k++) {
      const q = p[c * KN + k] ?? 0
      ys.push(Math.min((s += q * q), 1023))
    }
    return Float64Array.from({ length: CURVE_POINTS }, (_, n) => interp(n, KX, ys))
  })
}

function knotsOf(G: ArrayLike<number>[]): number[] {
  return G.flatMap((curve) => {
    let prev = 0
    return KX.map((x) => {
      const y = tab(curve, x)
      const d = Math.sqrt(Math.max(y - prev, 1e-3))
      prev = y
      return d
    })
  })
}

/** Six off-diagonals (×128) to the applied matrix (/128). */
function pOf(o: ArrayLike<number>): number[] {
  const [a = 0, b = 0, c = 0, d = 0, e = 0, f = 0] = Array.from(o)
  return [128 - a - b, a, b, c, 128 - c - d, d, e, f, 128 - e - f].map((v) => v / 128)
}

const off = (P: ArrayLike<number>) => [1, 2, 3, 5, 6, 7].map((i) => P[i] ?? 0)

/** The fit of a LUT (a function of RGB 0 to 1 that returns RGB 0 to 1, not yet clipped). */
export function fitLut(
  model: Model,
  data: ModelData,
  lut: (r: number, g: number, b: number) => [number, number, number],
  options: FitOptions = {},
): Fit {
  const edgeWeight = options.edgeWeight ?? 0.25
  const fScale = options.robust ?? 3
  const { u, jpg, kind, weight } = data.patches
  const n = kind.length
  const lab = new Float64Array(3)
  // the target: the LUT applied to Natural's JPEG of each patch
  const target = new Float64Array(3 * n)
  const chroma: number[] = []
  for (let i = 0; i < n; i++) {
    const out = lut((jpg[3 * i] ?? 0) / 255, (jpg[3 * i + 1] ?? 0) / 255, (jpg[3 * i + 2] ?? 0) / 255)
    const [r, g, b] = out.map((v) => Math.min(Math.max(v, 0), 1) * 255) as [number, number, number]
    srgbToLab(r, g, b, target, 3 * i)
    chroma.push(hypot(target[3 * i + 1] ?? 0, target[3 * i + 2] ?? 0))
  }
  chroma.sort((a, b) => a - b)
  const c99 = (() => {
    const p = 0.99 * (n - 1)
    const i = Math.floor(p)
    return (chroma[i] ?? 0) + (p - i) * ((chroma[Math.min(i + 1, n - 1)] ?? 0) - (chroma[i] ?? 0))
  })()
  const mono = c99 < 3
  // the patches the fit uses, with fit_lut.py's weights
  const sel: number[] = []
  const sw: number[] = []
  for (let i = 0; i < n; i++) {
    const k = kind[i] ?? -1
    const w = weight[i] ?? 0
    const wa = w > 0 ? w : k === 8 ? 20 : k === 3 ? 4 : k === 2 ? 20 : k === 10 ? edgeWeight : 0
    if (wa > 0) {
      sel.push(i)
      sw.push(Math.sqrt(wa))
    }
  }
  const ns = sel.length
  const pre = new Float64Array(3 * ns)
  const work = new Float64Array(3)

  const unpack = (p: ArrayLike<number>): Stages => {
    const H = Array.from({ length: 6 }, (_, k) => (k === 0 ? 0 : (p[I_H + k] ?? 0)))
    return {
      G: curvesOf(p),
      sat: p[I_SAT] ?? 0,
      S: Array.from({ length: 6 }, (_, k) => p[I_S + k] ?? 0),
      H,
      P: pOf(Array.from({ length: 6 }, (_, k) => p[I_P + k] ?? 0)),
    }
  }
  const lo = [
    ...Array<number>(3 * KN).fill(0),
    mono ? 0 : 0.6,
    ...Array<number>(6).fill(-40),
    ...Array<number>(6).fill(-20),
    ...Array<number>(6).fill(-64),
  ]
  const hi = [
    ...Array<number>(3 * KN).fill(40),
    1.5,
    ...Array<number>(6).fill(40),
    ...Array<number>(6).fill(20),
    ...Array<number>(6).fill(64),
  ]
  const sq = [1, 2, 3, 4, 7, 8, 9, 10].map((i) => Math.sqrt((XK[i] ?? 0) - (XK[i - 1] ?? 0)))
  const LO = [...lo, ...sq.map((v) => v * Math.sqrt(0.35)), ...sq.map((v) => v * Math.sqrt(0.35))]
  const HI = [...hi, ...sq.map((v) => v * Math.sqrt(1.6)), ...sq.map((v) => v * Math.sqrt(1.6))]

  // residuals: weighted ΔE per patch, curve smoothness, six-axis size, chroma-curve smoothness (fit_lut.res)
  const curveRes = (G: Float64Array[], out: Float64Array, at: number) => {
    for (const curve of G)
      for (let j = 0; j < 30; j++)
        out[at++] = 0.05 * ((curve[32 * j + 64] ?? 0) - 2 * (curve[32 * j + 32] ?? 0) + (curve[32 * j] ?? 0))
    return at
  }
  const patchRes = (out: Float64Array, curve: (at: number) => void) => {
    for (let s = 0; s < ns; s++) {
      work.set(pre.subarray(3 * s, 3 * s + 3))
      curve(0)
      const i = sel[s] ?? 0
      srgbToLab(work[0] ?? 0, work[1] ?? 0, work[2] ?? 0, lab, 0)
      out[s] =
        (sw[s] ?? 0) *
        de2000(
          lab[0] ?? 0,
          lab[1] ?? 0,
          lab[2] ?? 0,
          target[3 * i] ?? 0,
          target[3 * i + 1] ?? 0,
          target[3 * i + 2] ?? 0,
        )
    }
  }
  const renderAll = (st: Stages) => {
    for (let s = 0; s < ns; s++) {
      const i = sel[s] ?? 0
      renderPre(model, st, u[3 * i] ?? 0, u[3 * i + 1] ?? 0, u[3 * i + 2] ?? 0, pre, 3 * s)
    }
  }
  const slopeDiffs = (ys: number[], out: Float64Array, at: number) => {
    const sl = ys.slice(1).map((y, i) => (y - (ys[i] ?? 0)) / ((XK[i + 1] ?? 0) - (XK[i] ?? 0)))
    for (let i = 0; i < sl.length - 1; i++) out[at++] = 0.3 * ((sl[i + 1] ?? 0) - (sl[i] ?? 0))
    return at
  }
  const m1 = ns + 90 + 12 + 18
  const res1 = (p: Float64Array, out: Float64Array, cheap: boolean) => {
    const st = unpack(p)
    if (!cheap) renderAll(st) // a chroma column of the Jacobian: the stages before the chroma curves are unchanged
    const cb = ysOf(p.subarray(I_Q, I_Q + 8))
    const cr = ysOf(p.subarray(I_Q + 8, I_Q + 16))
    patchRes(out, () => {
      chromaFloat(work, 0, cb, cr)
    })
    let at = curveRes(st.G, out, ns)
    for (let k = 0; k < 12; k++) out[at++] = 0.1 * (p[I_S + k] ?? 0)
    at = slopeDiffs(cb, out, at)
    slopeDiffs(cr, out, at)
  }

  const costs: Record<string, number> = {}
  const progress = (stage: string) => (nfev: number, cost: number) => options.onProgress?.(stage, nfev, cost)
  const neutral = [
    ...knotsOf([0, 1, 2].map(() => Float64Array.from({ length: CURVE_POINTS }, (_, i) => i))),
    mono ? 0.05 : 1,
    ...Array<number>(12).fill(0),
    ...off(M5300.map((v) => rint(v * 128))),
    ...qOf(XK),
    ...qOf(XK),
  ]
  // the LUT's grays as tone curves: a start near a strong tone change (a dimmed white), which neutral and Portra miss
  const grays = [0, 1, 2].map((c) => {
    let top = -Infinity
    return Float64Array.from({ length: CURVE_POINTS }, (_, x) => {
      const v = Math.min(Math.max(1023 * (lut(x / 1023, x / 1023, x / 1023)[c] ?? 0), 0), 1023)
      return (top = Math.max(top, v))
    })
  })
  const starts: [string, number[]][] = [
    ['neutral', neutral],
    ['LUT', [...knotsOf(grays), ...neutral.slice(3 * KN)]],
  ]
  if (!options.fast) {
    const z = data.portraStart
    const G = [0, 1, 2].map((c) => z.G.slice(c * CURVE_POINTS, (c + 1) * CURVE_POINTS))
    starts.push([
      'Portra',
      [
        ...knotsOf(G),
        z.gain * model.satPerGain,
        ...z.S,
        ...z.H,
        ...off(z.P.map((v) => v * 128)),
        ...qOf(z.cb),
        ...qOf(z.cr),
      ],
    ])
  }
  let best: { x: Float64Array; cost: number } | null = null
  for (const [name, p0] of starts) {
    const x0 = p0.map((v, j) => Math.min(Math.max(v, (LO[j] ?? 0) + 1e-6), (HI[j] ?? 0) - 1e-6))
    const r = lm(res1, m1, x0, {
      lo: LO,
      hi: HI,
      maxNfev: 300,
      fScale,
      cheapFrom: I_Q,
      onIteration: progress(`start ${name}`),
    })
    costs[name] = r.cost
    if (!best || r.cost < best.cost) best = r
  }
  if (best?.x.length !== N_PARAMS) throw new Error('no fit')
  const x = best.x
  const st = unpack(x)
  const S = Array.from(st.S, rint)
  const H = Array.from(st.H, rint)
  const A = findA(st.P)
  const Pq = renormalise(A).map((v) => v / 128)
  const cb = quantise(ysOf(x.subarray(I_Q, I_Q + 8)))
  const cr = quantise(ysOf(x.subarray(I_Q + 8, I_Q + 16)))

  // polish the curves and the saturation with the rounded values fixed (fit_lut.py's second least_squares)
  const n0 = I_SAT + 1
  const m2 = ns + 90 + 12
  const res2 = (p: Float64Array, out: Float64Array) => {
    renderAll({ G: curvesOf(p), sat: p[I_SAT] ?? 0, S, H, P: Pq })
    patchRes(out, () => {
      chromaStored(work, 0, cb, cr)
    })
    let at = curveRes(curvesOf(p), out, ns)
    for (const v of [...S, ...H]) out[at++] = 0.1 * v
  }
  const r2 = lm(res2, m2, x.subarray(0, n0), {
    lo: LO.slice(0, n0),
    hi: HI.slice(0, n0),
    maxNfev: 100,
    fScale,
    onIteration: progress('polish'),
  })
  costs.polish = r2.cost
  const G = curvesOf(r2.x)
  const gain = rint((r2.x[I_SAT] ?? 0) / model.satPerGain)

  // the prediction of every patch with the values as written
  const final: Stages = { G, sat: gain * model.satPerGain, S, H, P: Pq }
  const predicted = new Float64Array(3 * n)
  const de = new Float64Array(n)
  for (let i = 0; i < n; i++) {
    renderPre(model, final, u[3 * i] ?? 0, u[3 * i + 1] ?? 0, u[3 * i + 2] ?? 0, predicted, 3 * i)
    chromaStored(predicted, 3 * i, cb, cr)
    for (let c = 0; c < 3; c++) predicted[3 * i + c] = Math.min(Math.max(predicted[3 * i + c] ?? 0, 0), 255)
    srgbToLab(predicted[3 * i] ?? 0, predicted[3 * i + 1] ?? 0, predicted[3 * i + 2] ?? 0, lab, 0)
    de[i] = de2000(
      lab[0] ?? 0,
      lab[1] ?? 0,
      lab[2] ?? 0,
      target[3 * i] ?? 0,
      target[3 * i + 1] ?? 0,
      target[3 * i + 2] ?? 0,
    )
  }
  let shift = 0
  let bright = 0
  for (let i = 0; i < n; i++) {
    if (kind[i] !== KIND.grayRamp || (target[3 * i] ?? 0) <= HIGHLIGHT_L) continue
    srgbToLab(predicted[3 * i] ?? 0, predicted[3 * i + 1] ?? 0, predicted[3 * i + 2] ?? 0, lab, 0)
    shift += (lab[0] ?? 0) - (target[3 * i] ?? 0)
    bright++
  }
  const atLimit =
    gain >= rint((hi[I_SAT] ?? 0) / model.satPerGain) ||
    S.some((v) => Math.abs(v) >= (hi[I_S] ?? 0)) ||
    H.some((v) => Math.abs(v) >= (hi[I_H] ?? 0))
  return {
    G,
    gain,
    S,
    H,
    A,
    cb,
    cr,
    mono,
    score: score(target, kind, de),
    predicted,
    de,
    costs,
    highlightShift: bright ? shift / bright : 0,
    atLimit,
  }
}
