// How far the camera may be from the model: measured on camera JPEGs of the test RAWs (data/films/lut-model-accuracy.json).
import data from '../../../../../../data/films/lut-model-accuracy.json'

interface Band {
  mean: number
  p95: number
}

export const accuracy = data as {
  heldout: Band
  groups: Record<string, Band | undefined>
  byLightness: Record<string, Band & { dL: number }>
  curveSpreadMeasured: number
}

/** A shift of the deepest grays, in L*, from which a look counts as lifting or crushing shadows. */
export const SHADOW_SHIFT = 3

/** A miss of the LUT's near-white grays, in L*, from which the page tells the reader that highlights differ. */
export const HIGHLIGHT_MISS = 2

/**
 * Whether the camera may be further from a fitted look than measured: its tone curves are further apart than any
 * measured look (`spread`, the largest gap in 8-bit codes), or it moves Natural's darkest grays (below L* 15, where the
 * model is least exact) by SHADOW_SHIFT or more (`shadowShift`, in L*).
 */
export function lessMeasured(spread: number, shadowShift: number): boolean {
  return spread > accuracy.curveSpreadMeasured || Math.abs(shadowShift) >= SHADOW_SHIFT
}
