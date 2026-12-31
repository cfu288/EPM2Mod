// Fit a LUT as a film simulation. cli/src/epm2mod/lutfit.py (fit_lut) is the same fit in Python: cli/tests/component/test_lut_parity.py compares them.
// The target of each patch of the test RAW is the LUT applied to stock Natural's JPEG of it. The fit finds the color stages whose predicted JPEG is
// nearest over photographs: each patch weighs as much as its color fills in them, with lightness errors counted less (KL).

import { HIGHLIGHT_MISS } from './accuracy'
import { de2000, srgbToLab } from './color'
import { SETTINGS, type FitSettings } from './settings'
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

/** How much less lightness counts than color: kL of CIEDE2000 for photographs (Liu et al. 2013). */
const KL = 2.3
/** The largest mean miss of each group of grays, in the score's ΔE: what half of the people see in a photograph. */
const GRAY_LIMIT = 1.25
/** The part of its limit that a group of grays may reach in a fit. Photographs that no fit saw miss by up to a tenth more. */
const GRAY_MOST = 0.9
/** The wall that keeps the grays inside: a cost that is 0 up to this part of a limit and rises from there, in two runs of rising steepness. It starts
 * below GRAY_MOST, because rounding to the stored values moves the grays. */
const GRAY_WALL = { from: 0.8, steep: [300, 3000] }

export interface FitOptions {
  onProgress?: (stage: string, nfev: number, cost: number) => void
  /** Settings in place of data/films/lut-fit-settings.json's. */
  settings?: Partial<FitSettings>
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
  /** Whether the film simulation keeps Natural's 12-region table on. */
  naturalRegions: boolean
  /** The largest miss of the grays, as a part of its limit: from 1, a group of grays is visibly off. */
  gray: number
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
  /** The best fit without Natural's 12-region table, when this one keeps the table on. */
  base?: Fit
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
  const set = { ...SETTINGS, ...options.settings }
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
  // the photo score: each patch weighs as much as its color fills photographs
  const sel: number[] = []
  const sw: number[] = []
  // the grays: the dark, middle and light third of the test RAW's ramp, and the colors that Natural shows with a chroma below 5; `ramp` is
  // the third or -1, and `near` the weight in photographs
  const grays: { s: number; ramp: number; near: number; bright: boolean }[] = []
  const sums = [0, 0, 0, 0, 0]
  const jl = new Float64Array(3)
  for (let i = 0; i < n; i++) {
    const w = weight[i] ?? 0
    srgbToLab(jpg[3 * i] ?? 0, jpg[3 * i + 1] ?? 0, jpg[3 * i + 2] ?? 0, jl, 0)
    const near = (jl[1] ?? 0) * (jl[1] ?? 0) + (jl[2] ?? 0) * (jl[2] ?? 0) < 25 ? w : 0
    const ramp = kind[i] === KIND.grayRamp ? Math.min(Math.floor((3 * (jl[0] ?? 0)) / 100), 2) : -1
    const bright = ramp >= 0 && (target[3 * i] ?? 0) > HIGHLIGHT_L
    if (ramp >= 0 || near > 0) grays.push({ s: sel.length, ramp, near, bright })
    if (ramp >= 0) sums[ramp] = (sums[ramp] ?? 0) + 1
    sums[3] = (sums[3] ?? 0) + near
    if (bright) sums[4] = (sums[4] ?? 0) + 1
    if (w > 0 || ramp >= 0) {
      sel.push(i)
      sw.push(Math.sqrt(w))
    }
  }
  const ns = sel.length
  const pre = new Float64Array(3 * ns)
  const work = new Float64Array(3)
  const miss = new Float64Array(ns)
  const light = new Float64Array(ns)
  let wall = 0

  const unpack = (p: ArrayLike<number>, naturalRegions: boolean): Stages => {
    const H = Array.from({ length: 6 }, (_, k) => (k === 0 ? 0 : (p[I_H + k] ?? 0)))
    return {
      G: curvesOf(p),
      sat: p[I_SAT] ?? 0,
      S: Array.from({ length: 6 }, (_, k) => p[I_S + k] ?? 0),
      H,
      P: pOf(Array.from({ length: 6 }, (_, k) => p[I_P + k] ?? 0)),
      naturalRegions,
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
      light[s] = (lab[0] ?? 0) - (target[3 * i] ?? 0)
      miss[s] = de2000(
        lab[0] ?? 0,
        lab[1] ?? 0,
        lab[2] ?? 0,
        target[3 * i] ?? 0,
        target[3 * i + 1] ?? 0,
        target[3 * i + 2] ?? 0,
        KL,
      )
      out[s] = (sw[s] ?? 0) * (miss[s] ?? 0)
    }
    const g = grayMisses()
    for (let k = 0; k < g.length; k++) out[ns + k] = wall * Math.max((g[k] ?? 0) - GRAY_WALL.from, 0)
    return ns + g.length
  }
  /** The misses of the last colors that patchRes read, each as a part of its limit: the mean ΔE of the ramp's thirds and of the near-gray colors
   * of photographs, and how far the near-white grays are too light or too dark. */
  const grayMisses = () => {
    const total = [0, 0, 0, 0, 0]
    for (const g of grays) {
      const e = miss[g.s] ?? 0
      if (g.ramp >= 0) total[g.ramp] = (total[g.ramp] ?? 0) + e
      total[3] = (total[3] ?? 0) + e * g.near
      if (g.bright) total[4] = (total[4] ?? 0) + (light[g.s] ?? 0)
    }
    return total.map((v, k) => Math.abs(v) / Math.max(sums[k] ?? 0, 1e-12) / (k === 4 ? HIGHLIGHT_MISS : GRAY_LIMIT))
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
  const m1 = ns + 5 + 90 + 12 + 18
  const res1 = (naturalRegions: boolean) => (p: Float64Array, out: Float64Array, cheap: boolean) => {
    const st = unpack(p, naturalRegions)
    if (!cheap) renderAll(st) // a chroma column of the Jacobian: the stages before the chroma curves are unchanged
    const cb = ysOf(p.subarray(I_Q, I_Q + 8))
    const cr = ysOf(p.subarray(I_Q + 8, I_Q + 16))
    let at = patchRes(out, () => {
      chromaFloat(work, 0, cb, cr)
    })
    at = curveRes(st.G, out, at)
    for (let k = 0; k < 12; k++) out[at++] = 0.1 * (p[I_S + k] ?? 0)
    at = slopeDiffs(cb, out, at)
    slopeDiffs(cr, out, at)
  }

  const costs: Record<string, number> = {}
  const progress = (stage: string) => (nfev: number, cost: number) => options.onProgress?.(stage, nfev, cost)
  // two starts, both with the LUT's grays as tone curves: Natural's saturation, and the LUT's
  const curves = [0, 1, 2].map((c) => {
    let top = -Infinity
    return Float64Array.from({ length: CURVE_POINTS }, (_, x) => {
      const v = Math.min(Math.max(1023 * (lut(x / 1023, x / 1023, x / 1023)[c] ?? 0), 0), 1023)
      return (top = Math.max(top, v))
    })
  })
  // the LUT's saturation: the mean chroma of the natural colors in the target against Natural's
  let tc = 0
  let jc = 0
  for (let i = 0; i < n; i++) {
    if (kind[i] !== KIND.natural) continue
    srgbToLab(jpg[3 * i] ?? 0, jpg[3 * i + 1] ?? 0, jpg[3 * i + 2] ?? 0, jl, 0)
    tc += hypot(target[3 * i + 1] ?? 0, target[3 * i + 2] ?? 0)
    jc += hypot(jl[1] ?? 0, jl[2] ?? 0)
  }
  const fromLut = [
    ...knotsOf(curves),
    mono ? 0.05 : 1,
    ...Array<number>(12).fill(0),
    ...off(M5300.map((v) => rint(v * 128))),
    ...qOf(XK),
    ...qOf(XK),
  ]
  const saturated = [...fromLut]
  saturated[I_SAT] = mono ? 0.05 : Math.min(Math.max(tc / Math.max(jc, 1e-9), 0.6), 1.5)

  /** Fit from a start: the least squares, then the curves and the saturation again with the other values rounded as the camera stores them. */
  const run = (name: string, p0: ArrayLike<number>, naturalRegions: boolean) => {
    const x0 = Array.from(p0, (v, j) => Math.min(Math.max(v, (LO[j] ?? 0) + 1e-6), (HI[j] ?? 0) - 1e-6))
    const { x } = lm(res1(naturalRegions), m1, x0, {
      lo: LO,
      hi: HI,
      maxNfev: set.fitNfev,
      cheapFrom: I_Q,
      onIteration: progress(name),
    })
    if (x.length !== N_PARAMS) throw new Error('no fit')
    const st = unpack(x, naturalRegions)
    const S = Array.from(st.S, rint)
    const H = Array.from(st.H, rint)
    const A = findA(st.P)
    const P = renormalise(A).map((v) => v / 128)
    const cb = quantise(ysOf(x.subarray(I_Q, I_Q + 8)))
    const cr = quantise(ysOf(x.subarray(I_Q + 8, I_Q + 16)))
    const n0 = I_SAT + 1
    const m2 = ns + 5 + 90 + 12
    const res2 = (p: Float64Array, out: Float64Array) => {
      const G = curvesOf(p)
      renderAll({ G, sat: p[I_SAT] ?? 0, S, H, P, naturalRegions })
      let at = patchRes(out, () => {
        chromaStored(work, 0, cb, cr)
      })
      at = curveRes(G, out, at)
      for (const v of [...S, ...H]) out[at++] = 0.1 * v
    }
    const r2 = lm(res2, m2, x.subarray(0, n0), {
      lo: LO.slice(0, n0),
      hi: HI.slice(0, n0),
      maxNfev: 100,
      onIteration: progress(`polish ${name}`),
    })
    costs[name] = r2.cost
    const gain = rint((r2.x[I_SAT] ?? 0) / model.satPerGain)
    const final: Stages = { G: curvesOf(r2.x), sat: gain * model.satPerGain, S, H, P, naturalRegions }
    renderAll(final)
    patchRes(new Float64Array(m2), () => {
      chromaStored(work, 0, cb, cr)
    })
    return { x, cost: r2.cost, gray: Math.max(...grayMisses()), final, gain, S, H, A, cb, cr }
  }

  // from every start without Natural's 12-region table, then with it from where that fit ended
  const fits = (
    [
      ['LUT', fromLut],
      ['LUT saturation', saturated],
    ] as const
  ).flatMap(([name, p0]) => {
    const without = run(name, p0, false)
    return [without, run(`${name}, table`, without.x, true)]
  })
  const best = (from: typeof fits): Fit => {
    const found = [...from]
    // when the grays of the lowest cost are visibly off, that fit goes on with the wall
    const lowest = found.reduce((a, b) => (b.cost < a.cost ? b : a))
    if (lowest.gray >= GRAY_MOST) {
      let { x } = lowest
      for (wall of GRAY_WALL.steep) {
        const fit = run(`grays, ${String(wall)}`, x, lowest.final.naturalRegions)
        found.push(fit)
        x = fit.x
      }
    }
    // of the fits whose grays pass, the one with the lowest cost, and if none passes, the one with the smallest miss of the grays
    const good = found.filter((f) => f.gray < GRAY_MOST)
    const { gray, final, gain, S, H, A, cb, cr } = (good.length ? good : found).reduce((a, b) =>
      (good.length ? b.cost < a.cost : b.gray < a.gray) ? b : a,
    )

    // the prediction of every patch with the values as written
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
      G: final.G,
      gain,
      S,
      H,
      A,
      cb,
      cr,
      naturalRegions: final.naturalRegions,
      gray,
      mono,
      score: score(target, kind, de),
      predicted,
      de,
      costs,
      highlightShift: bright ? shift / bright : 0,
      atLimit,
    }
  }
  const all = best(fits)
  return all.naturalRegions ? { ...all, base: best(fits.filter((f) => !f.final.naturalRegions)) } : all
}
