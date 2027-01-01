// The camera's 12-region color stage, which changes hue, saturation and lightness by hue, chroma and luma. Natural has it on for photos, and a
// film simulation can keep it (gen/natural-regions). cli/src/epm2mod/lutfit.py (regions_of, region_stage) is the same: keep them in step.
import { atan2, cos, PI, sin } from './dmath'

/** The 16-bit words of a 12-region table. */
export const REGION_WORDS = 1514
/** The angle units of the table in one radian, and the hue zero of the camera's stage (measured: 0.13 degrees). */
const HUE_UNITS = 32768 / (2 * PI)
const HUE_ZERO = (0.13 * 32768) / 360
/** Where the two groups of six regions keep their curves, in words of the table, and the word of the on bits. */
const CURVES = [
  [168, 360, 552, 648, 744],
  [840, 1032, 1224, 1320, 1416],
] as const
const ON = 1512

export interface Region {
  group: number
  /** Hue, chroma and luma: start, width, scale. */
  windows: [number, number, number][]
  /** Hue shift, saturation, lightness. */
  effects: [number, number, number]
  /** Seven curves of 16 levels and 16 slopes: saturation and hue shift over hue, lightness and saturation over chroma, hue shift over chroma, the
   * weight over luma, and lightness over hue. */
  levels: number[][]
  slopes: number[][]
}

/** The regions that are on in a table. */
export function regionsOf(words: ArrayLike<number>): Region[] {
  const w = (i: number) => words[i] ?? 0
  const signed = (v: number) => (v > 32767 ? v - 65536 : v)
  const out: Region[] = []
  for (let i = 0; i < 12; i++) {
    if (!((w(ON) >> i) & 1)) continue
    const r = 14 * i
    const j = 16 * (i % 6)
    const [a, b, c, d, e] = CURVES[i < 6 ? 0 : 1]
    const points = [a + 2 * j, a + 2 * j + 1, b + 2 * j, b + 2 * j + 1, c + j, d + j, e + j].map((start, n) =>
      Array.from({ length: 16 }, (_, k) => w(start + (n < 4 ? 2 * k : k))),
    )
    out.push({
      group: i < 6 ? 0 : 1,
      windows: [0, 1, 2].map((k) => [
        w(r + 2 * k),
        w(r + 2 * k + 1),
        (w(r + 10 + k) & 255) / 2 ** (w(r + 10 + k) >> 8),
      ]),
      effects: [signed(w(r + 6)), signed(w(r + 7)), signed(w(r + 8))],
      levels: points.map((p) => p.map((v) => v >> 8)),
      slopes: points.map((p) => p.map((v) => ((v & 255) ^ 128) - 128)),
    })
  }
  return out
}

/** The place of a value in a window, 0 to 256, or -1 outside. */
function place(window: [number, number, number] | undefined, value: number, turns: boolean): number {
  const [start, width, scale] = window ?? [0, 0, 0]
  let d = value - start
  if (turns) d -= 32768 * Math.floor(d / 32768)
  const p = d * scale
  return d >= 0 && (d <= width || width === 0) && p < 256 ? p : -1
}

function curve(r: Region, n: number, p: number): number {
  const i = Math.min(Math.max(Math.floor(p / 16), 0), 15)
  return ((r.levels[n]?.[i] ?? 0) + ((r.slopes[n]?.[i] ?? 0) * (p - 16 * i)) / 16) / 64
}

/**
 * The stage on ycc = [luma, Cb, Cr] without the 128 of Cb and Cr, in place. Of each group a color takes only the first region that it is in, and
 * the two groups add up. The lightness of a region reads the hue that the region has shifted (measured on the camera).
 */
export function regionStage(regions: readonly Region[], ycc: Float64Array) {
  const [y = 0, cb = 0, cr = 0] = ycc
  const chroma = Math.sqrt(cb * cb + cr * cr)
  let angle = 0
  let hue = NaN
  let turn = 0
  let more = 0
  let light = 0
  let taken = 0
  for (const r of regions) {
    if (taken & (1 << r.group)) continue
    const pc = place(r.windows[1], chroma * 4, false)
    const py = place(r.windows[2], y * 4, false)
    if (pc < 0 || py < 0) continue
    if (hue !== hue) hue = (angle = atan2(cr, cb)) * HUE_UNITS + HUE_ZERO
    const ph = place(r.windows[0], hue, true)
    if (ph < 0) continue
    taken |= 1 << r.group
    const byLuma = curve(r, 5, py)
    const shift = curve(r, 1, ph) * curve(r, 4, pc) * byLuma * r.effects[0]
    const ps = place(r.windows[0], hue + shift, true)
    turn += shift
    more += (curve(r, 0, ph) * curve(r, 3, pc) * byLuma * r.effects[1]) / 4
    if (ps >= 0) light += (curve(r, 6, ps) * curve(r, 2, pc) * byLuma * r.effects[2]) / 4
  }
  if (!taken) return
  const c = Math.max(chroma + more, 0)
  const a = angle + turn / HUE_UNITS
  ycc[0] = y + light
  ycc[1] = c * cos(a)
  ycc[2] = c * sin(a)
}
