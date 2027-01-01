// The look record of a fit: a port of cli/src/epm2mod/looks/lookpack.py (colour_look, chroma_record) and lookfile.py
// (encode_record and its checks), for a colour look. docs/reference/look-file-format.md has the layout.

import { NAME_BYTES, nameProblem, RECORD_BYTES } from '../lookfile'
import { rint, type StoredCurve } from './model'

const CURVE_MAX = 1023
const STEP_MAX = 15
const ROW_SUM_SLACK = 8
const I16: [number, number] = [-0x8000, 0x7fff]

export interface ColourLook {
  name: string
  gain: number
  S: readonly number[]
  H: readonly number[]
  /** Art table ×256, 9 values by rows. */
  A: readonly number[]
  cb: StoredCurve
  cr: StoredCurve
  /** Whether the camera keeps Natural's 12-region table on. */
  naturalRegions: boolean
  /** Three float curves of 1,024 points; rounded and kept rising here, as lookpack.colour_look does. */
  G: readonly ArrayLike<number>[]
}

function whole(values: readonly number[], count: number, [low, high]: [number, number], what: string): number[] {
  if (values.length !== count) throw new Error(`${what} must be ${String(count)} numbers, not ${String(values.length)}`)
  for (const v of values)
    if (!Number.isInteger(v) || v < low || v > high)
      throw new Error(`${what} must be whole numbers in ${String(low)}..${String(high)}`)
  return [...values]
}

/** lookpack: the curve rounded, kept rising, clipped to 0..1023; then lookfile's check of the steps. */
export function rising(curve: ArrayLike<number>): number[] {
  const out: number[] = []
  let top = -Infinity
  for (const v of Array.from(curve)) {
    top = Math.max(top, v)
    out.push(Math.min(Math.max(rint(top), 0), CURVE_MAX))
  }
  return out
}

function encodeCurve(curve: number[]): Uint8Array {
  whole(curve, 1024, [0, CURVE_MAX], 'a tone curve')
  const bytes = new Uint8Array(514)
  new DataView(bytes.buffer).setUint16(0, curve[0] ?? 0, true)
  for (let i = 0; i < 1023; i++) {
    const step = (curve[i + 1] ?? 0) - (curve[i] ?? 0)
    if (step < 0 || step > STEP_MAX)
      throw new Error(`a tone curve must rise by 0 to ${String(STEP_MAX)} per point, not ${String(step)}`)
    bytes[2 + (i >> 1)] = (bytes[2 + (i >> 1)] ?? 0) | (i & 1 ? step << 4 : step)
  }
  return bytes
}

function chromaBytes(cb: StoredCurve, cr: StoredCurve): number[] {
  const parts: number[] = []
  for (const [name, k, slopes] of [
    ['Cb', cb, 17],
    ['Cr', cr, 16],
  ] as const) {
    const x = whole(k.x, 16, [0, 255], `'${name}' x`)
    if (x.some((v, i) => i > 0 && v < (x[i - 1] ?? 0))) throw new Error(`the ${name} chroma x values must not fall`)
    parts.push(
      ...x,
      ...whole(k.y, 16, [0, 255], `'${name}' y`),
      ...whole(k.s, 17, [0, 255], `'${name}' slope`).slice(0, slopes),
    )
  }
  return parts
}

/** The 1,708-byte record of a colour look for slot 0 (the look pack sets the slot). Throws if a value does not fit. */
export function encodeColourLook(look: ColourLook): Uint8Array {
  const problem = nameProblem(look.name)
  if (problem) throw new Error(problem)
  if (look.name.length > NAME_BYTES) throw new Error(`a name has at most ${String(NAME_BYTES)} characters`)
  const gain = whole([look.gain], 1, [0, 0xffff], 'the gain')[0] ?? 0
  const S = whole(look.S, 6, I16, 'six-axis saturation')
  const H = whole(look.H, 6, I16, 'six-axis hue')
  const A = whole(look.A, 9, I16, 'the matrix')
  for (let row = 0; row < 3; row++) {
    const total = (A[3 * row] ?? 0) + (A[3 * row + 1] ?? 0) + (A[3 * row + 2] ?? 0)
    if (Math.abs(total - 256) > ROW_SUM_SLACK)
      throw new Error(
        `row ${String(row + 1)} of the matrix sums to ${String(total)}, not 256 +/- ${String(ROW_SUM_SLACK)}`,
      )
  }
  if (look.G.length !== 3) throw new Error('a colour look has three tone curves')
  const record = new Uint8Array(RECORD_BYTES)
  const view = new DataView(record.buffer)
  record[1] = 1 // kind: colour
  for (let i = 0; i < Math.min(look.name.length, NAME_BYTES); i++) record[4 + i] = look.name.charCodeAt(i)
  view.setUint16(20, gain, true)
  S.forEach((v, i) => {
    view.setInt16(22 + 2 * i, v, true)
  })
  H.forEach((v, i) => {
    view.setInt16(34 + 2 * i, v, true)
  })
  A.forEach((v, i) => {
    view.setInt16(46 + 2 * i, v, true)
  })
  record.set(chromaBytes(look.cb, look.cr), 64)
  record[161] = look.naturalRegions ? 1 : 0
  look.G.forEach((curve, c) => {
    record.set(encodeCurve(rising(curve)), 164 + c * 514)
  })
  return record
}
