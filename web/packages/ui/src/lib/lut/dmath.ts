// Elementary functions from +, −, ×, ÷, sqrt and floor only. These operations are exactly rounded in every language,
// so web/scripts/fit_lut_lm.py (which repeats this code) gets the same bits as the browser; Math.pow, Math.cbrt,
// Math.atan2, Math.sin, Math.cos and Math.exp differ between JavaScript engines and C libraries in the last bit, and
// a fit amplifies that. Accuracy: a few units in the last place over the ranges the colour difference uses.

export const PI = 3.141592653589793
const LN2_HI = 0.6931471803691238
const LN2_LO = 1.9082149292705877e-10
const PIO2_HI = 1.5707963267341256
const PIO2_LO = 6.077100506506192e-11

// the series' coefficients: 1/k! (exp), (−1)^k/(2k+1)! (sin), (−1)^k/(2k)! (cos), (−1)^k/(2k+1) (atan)
const EXP_ = [1]
const SIN_ = [1]
const COS_ = [1]
const ATAN_ = [1]
for (let k = 1; k < 16; k++) EXP_.push((EXP_[k - 1] ?? 0) / k)
for (let k = 1; k < 10; k++) {
  SIN_.push(-(SIN_[k - 1] ?? 0) / (2 * k * (2 * k + 1)))
  COS_.push(-(COS_[k - 1] ?? 0) / ((2 * k - 1) * (2 * k)))
}
for (let k = 1; k < 13; k++) ATAN_.push((k % 2 ? -1 : 1) / (2 * k + 1))
const [EXP, SIN, COS, ATAN] = [EXP_, SIN_, COS_, ATAN_].map((c) => Float64Array.from(c)) as [
  Float64Array,
  Float64Array,
  Float64Array,
  Float64Array,
]

// 2^k for k = −1100..1100, by exact doubling and halving (the same values as ldexp)
const POW2 = new Float64Array(2201)
POW2[1100] = 1
for (let k = 1; k <= 1100; k++) {
  POW2[1100 + k] = (POW2[1099 + k] ?? 0) * 2
  POW2[1100 - k] = (POW2[1101 - k] ?? 0) * 0.5
}

function horner(c: Float64Array, x: number): number {
  let s = 0
  for (let k = c.length - 1; k >= 0; k--) s = (c[k] ?? 0) + x * s
  return s
}

/** x = M · 2^C with M in [0.5, 1), read from the bits (frexp; exact): for a normal x > 0. */
let M = 0
let C = 0
const F64 = new Float64Array(1)
const U32 = new Uint32Array(F64.buffer) // little-endian: U32[1] holds the sign, the exponent and the top of the mantissa
function split(x: number) {
  F64[0] = x
  const hi = U32[1] ?? 0
  C = ((hi >>> 20) & 0x7ff) - 1022
  U32[1] = (hi & 0x800fffff) | (1022 << 20)
  M = F64[0]
}

// x^(1/n) for x > 0: split x, a quadratic first guess of m^(1/n) on [0.5, 1] (least squares, relative error below
// 0.0013), three Newton steps, then times 2^(c/n) = 2^q · 2^(r/n), with 2^(r/n) a constant
const CBRT_SCALE = new Float64Array([1, 1.2599210498948732, 1.5874010519681994])
const ROOT5_SCALE = new Float64Array([1, 1.148698354997035, 1.3195079107728942, 1.515716566510398, 1.7411011265922482])

export function cbrt(x: number): number {
  split(x)
  const m = M
  let y = 0.49714322 + m * (0.68823069 + m * -0.1861571)
  for (let k = 0; k < 3; k++) {
    const p = y * y
    y = y - (p * y - m) / (3 * p)
  }
  const q = Math.floor(C / 3)
  return y * (CBRT_SCALE[C - q * 3] ?? 0) * (POW2[q + 1100] ?? 0)
}

function root5(x: number): number {
  split(x)
  const m = M
  let y = 0.67341882 + m * (0.46591424 + m * -0.13996567)
  for (let k = 0; k < 3; k++) {
    const y2 = y * y
    const p = y2 * y2
    y = y - (p * y - m) / (5 * p)
  }
  const q = Math.floor(C / 5)
  return y * (ROOT5_SCALE[C - q * 5] ?? 0) * (POW2[q + 1100] ?? 0)
}

/** x^2.4 for 0 < x ≤ 1 (the sRGB curve): x² · (x^(1/5))². */
export function pow24(x: number): number {
  const r = root5(x)
  return x * x * (r * r)
}

export function pow7(x: number): number {
  const x2 = x * x
  return x2 * x2 * x2 * x
}

export const hypot = (a: number, b: number) => Math.sqrt(a * a + b * b)

export function exp(x: number): number {
  if (x < -700) return 0
  const k = Math.floor(x / (LN2_HI + LN2_LO) + 0.5)
  const r = x - k * LN2_HI - k * LN2_LO
  return horner(EXP, r) * (POW2[k + 1100] ?? 0)
}

/** sin or cos (`cos` true) of x: reduce by π/2 (two-part constant), then the series. */
function sinCos(x: number, cos: boolean): number {
  const k = Math.floor((x * 2) / PI + 0.5)
  const r = x - k * PIO2_HI - k * PIO2_LO
  const r2 = r * r
  const q = (((k % 4) + 4) % 4) + (cos ? 1 : 0)
  const v = q % 2 ? horner(COS, r2) : r * horner(SIN, r2)
  return q % 4 >= 2 ? -v : v
}

export const sin = (x: number) => sinCos(x, false)
export const cos = (x: number) => sinCos(x, true)

/** atan(t) for t ≥ 0: 1/t above 1, two half-angle steps, then the series. */
function atan(t: number): number {
  const inv = t > 1
  if (inv) t = 1 / t
  t = t / (1 + Math.sqrt(1 + t * t))
  t = t / (1 + Math.sqrt(1 + t * t))
  const a = 4 * (t * horner(ATAN, t * t))
  return inv ? PI / 2 - a : a
}

export function atan2(y: number, x: number): number {
  const ay = Math.abs(y)
  let a: number
  if (x > 0) a = atan(ay / x)
  else if (x < 0) a = PI - atan(ay / -x)
  else a = ay > 0 ? PI / 2 : 0
  return y < 0 ? -a : a
}
