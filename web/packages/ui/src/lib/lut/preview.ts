// An approximate preview of a fit on photos developed with stock Natural. The model predicts the camera from raw
// values, which a JPEG no longer has, so the preview moves each pixel by the change the fit makes to the test patches
// of nearby Natural colour (inverse-distance mean of the nearest patches, on a 17³ grid, trilinear between nodes).

import { GROUPS, hueDistance } from './groups'

export const GRID = 17
const NEAREST = 8

/** The change (camera estimate minus Natural, 8-bit RGB) at each grid node of Natural RGB; red changes fastest. */
export function changeGrid(jpg: ArrayLike<number>, predicted: ArrayLike<number>): Float32Array {
  const n = Math.floor(jpg.length / 3)
  const grid = new Float32Array(3 * GRID ** 3)
  const best = new Float64Array(NEAREST)
  const idx = new Int32Array(NEAREST)
  const step = 255 / (GRID - 1)
  for (let node = 0; node < GRID ** 3; node++) {
    const r = (node % GRID) * step
    const g = (Math.floor(node / GRID) % GRID) * step
    const b = Math.floor(node / GRID ** 2) * step
    best.fill(Infinity)
    for (let i = 0; i < n; i++) {
      const d = ((jpg[3 * i] ?? 0) - r) ** 2 + ((jpg[3 * i + 1] ?? 0) - g) ** 2 + ((jpg[3 * i + 2] ?? 0) - b) ** 2
      if (d >= (best[NEAREST - 1] ?? 0)) continue
      let k = NEAREST - 1
      while (k > 0 && (best[k - 1] ?? 0) > d) {
        best[k] = best[k - 1] ?? 0
        idx[k] = idx[k - 1] ?? 0
        k--
      }
      best[k] = d
      idx[k] = i
    }
    const sum = [0, 0, 0]
    let wsum = 0
    for (let k = 0; k < NEAREST; k++) {
      const i = idx[k] ?? 0
      const w = 1 / (Math.sqrt(best[k] ?? 0) + 1)
      wsum += w
      for (let c = 0; c < 3; c++) sum[c] = (sum[c] ?? 0) + w * ((predicted[3 * i + c] ?? 0) - (jpg[3 * i + c] ?? 0))
    }
    for (let c = 0; c < 3; c++) grid[3 * node + c] = (sum[c] ?? 0) / wsum
  }
  return grid
}

/** Apply a change grid to RGBA pixels in place. */
export function applyGrid(grid: Float32Array, pixels: Uint8ClampedArray): void {
  const s = (GRID - 1) / 255
  for (let p = 0; p < pixels.length; p += 4) {
    const fr = (pixels[p] ?? 0) * s
    const fg = (pixels[p + 1] ?? 0) * s
    const fb = (pixels[p + 2] ?? 0) * s
    const r0 = Math.min(Math.floor(fr), GRID - 2)
    const g0 = Math.min(Math.floor(fg), GRID - 2)
    const b0 = Math.min(Math.floor(fb), GRID - 2)
    const dr = fr - r0
    const dg = fg - g0
    const db = fb - b0
    for (let c = 0; c < 3; c++) {
      let v = 0
      for (let k = 0; k < 8; k++) {
        const ir = k & 1
        const ig = (k >> 1) & 1
        const ib = (k >> 2) & 1
        const w = (ir ? dr : 1 - dr) * (ig ? dg : 1 - dg) * (ib ? db : 1 - db)
        if (w) v += w * (grid[3 * (r0 + ir + GRID * (g0 + ig + GRID * (b0 + ib))) + c] ?? 0)
      }
      pixels[p + c] = (pixels[p + c] ?? 0) + v
    }
  }
}

/** How many example colours each group's row shows. */
export const SWATCHES = 5

/**
 * The example patches of a group's row (`members`, the patches of its numbers). A hue group takes its colourful
 * members (chroma 20 and up in the LUT's rendering) nearest the middle of its hue range, so that the examples read as
 * the group; then SWATCHES of them, evenly picked from dark to light. `lab`: the LUT's Lab of each patch.
 */
export function swatchPatches(id: string, members: number[], lab: ArrayLike<number>): number[] {
  const C = (i: number) => Math.hypot(lab[3 * i + 1] ?? 0, lab[3 * i + 2] ?? 0)
  const H = (i: number) => ((Math.atan2(lab[3 * i + 2] ?? 0, lab[3 * i + 1] ?? 0) * 180) / Math.PI + 360) % 360
  const vivid = members.filter((i) => C(i) >= 20)
  let pool = vivid.length >= SWATCHES ? vivid : members
  if (GROUPS.find((g) => g.id === id)?.hues)
    pool = [...pool]
      .sort((a, b) => hueDistance(id, H(a)) - hueDistance(id, H(b)))
      .slice(0, Math.max(SWATCHES, Math.ceil(pool.length / 3)))
  pool = [...pool].sort((a, b) => (lab[3 * a] ?? 0) - (lab[3 * b] ?? 0))
  if (pool.length <= SWATCHES) return pool
  return Array.from({ length: SWATCHES }, (_, k) => pool[Math.floor(((k + 0.5) * pool.length) / SWATCHES)] ?? 0)
}
