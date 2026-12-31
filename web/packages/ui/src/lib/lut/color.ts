// Colour difference, as experiments/2026-11-09-film-portra/fit_look.py (srgb_to_lab, de2000), with the elementary
// functions of dmath.ts so that web/scripts/fit_lut_lm.py gets the same bits.
import { atan2, cbrt, cos, exp, hypot, pow24, pow7, sin } from './dmath'

const D2R = Math.PI / 180
const P25_7 = 25 ** 7

function decode(c: number): number {
  const x = Math.min(Math.max(c, 0), 255) / 255
  return x <= 0.04045 ? x / 12.92 : pow24((x + 0.055) / 1.055)
}

function f(t: number): number {
  return t > 216 / 24389 ? cbrt(t) : ((24389 / 27) * t + 16) / 116
}

/** CIELAB (D65) of an 8-bit sRGB colour; writes L, a, b to `out` at `at`. */
export function srgbToLab(r: number, g: number, b: number, out: Float64Array, at: number): void {
  const R = decode(r)
  const G = decode(g)
  const B = decode(b)
  const fx = f((0.4124564 * R + 0.3575761 * G + 0.1804375 * B) / 0.95047)
  const fy = f(0.2126729 * R + 0.7151522 * G + 0.072175 * B)
  const fz = f((0.0193339 * R + 0.119192 * G + 0.9503041 * B) / 1.08883)
  out[at] = 116 * fy - 16
  out[at + 1] = 500 * (fx - fy)
  out[at + 2] = 200 * (fy - fz)
}

/** CIEDE2000 between two Lab colors; kl: how much less lightness counts. */
export function de2000(L1: number, a1: number, b1: number, L2: number, a2: number, b2: number, kl = 1): number {
  const Cm = (hypot(a1, b1) + hypot(a2, b2)) / 2
  const Cm7 = pow7(Cm)
  const G = 0.5 * (1 - Math.sqrt(Cm7 / (Cm7 + P25_7)))
  const a1p = (1 + G) * a1
  const a2p = (1 + G) * a2
  const C1p = hypot(a1p, b1)
  const C2p = hypot(a2p, b2)
  const h1 = (((atan2(b1, a1p) / D2R) % 360) + 360) % 360
  const h2 = (((atan2(b2, a2p) / D2R) % 360) + 360) % 360
  const dL = L2 - L1
  const dC = C2p - C1p
  const zero = C1p * C2p === 0
  let dh = h2 - h1
  if (dh > 180) dh -= 360
  else if (dh < -180) dh += 360
  if (zero) dh = 0
  const dH = 2 * Math.sqrt(C1p * C2p) * sin((dh * D2R) / 2)
  const Lm = (L1 + L2) / 2
  const Cpm = (C1p + C2p) / 2
  const hs = h1 + h2
  let hm = Math.abs(h1 - h2) <= 180 ? hs / 2 : hs < 360 ? (hs + 360) / 2 : (hs - 360) / 2
  if (zero) hm = hs
  const T =
    1 -
    0.17 * cos((hm - 30) * D2R) +
    0.24 * cos(2 * hm * D2R) +
    0.32 * cos((3 * hm + 6) * D2R) -
    0.2 * cos((4 * hm - 63) * D2R)
  const Lm50 = (Lm - 50) * (Lm - 50)
  const Sl = 1 + (0.015 * Lm50) / Math.sqrt(20 + Lm50)
  const Sc = 1 + 0.045 * Cpm
  const Sh = 1 + 0.015 * Cpm * T
  const Cpm7 = pow7(Cpm)
  const e = (hm - 275) / 25
  const Rt = -2 * Math.sqrt(Cpm7 / (Cpm7 + P25_7)) * sin(60 * exp(-(e * e)) * D2R)
  const l = dL / (kl * Sl)
  const c = dC / Sc
  const h = dH / Sh
  return Math.sqrt(l * l + c * c + h * h + Rt * c * h)
}
