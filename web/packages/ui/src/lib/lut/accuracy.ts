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

/** A shift of the deepest grays, in L*, from which the page says the look lifts or crushes shadows. */
export const SHADOW_SHIFT = 3

/**
 * Plain warnings for a fitted look the camera was measured less on. `spread`: the largest gap between its three tone
 * curves (8-bit codes); `shadowShift`: how much it moves the darkest grays of Natural (below L* 15), in L*.
 */
export function cautions(spread: number, shadowShift: number): string[] {
  const out: string[] = []
  if (spread > accuracy.curveSpreadMeasured)
    out.push(
      `This look pulls the red, green and blue tones far apart (${String(Math.round(spread))} levels; the camera was checked up to ${String(accuracy.curveSpreadMeasured)}). The camera may differ more than shown.`,
    )
  const dark = accuracy.byLightness['<15']
  if (dark && Math.abs(shadowShift) >= SHADOW_SHIFT)
    out.push(
      `This look ${shadowShift > 0 ? 'lifts' : 'crushes'} the deepest shadows. The camera is least exact there: dark colors may differ by about ${dark.p95.toFixed(1)} and come out slightly darker.`,
    )
  return out
}
