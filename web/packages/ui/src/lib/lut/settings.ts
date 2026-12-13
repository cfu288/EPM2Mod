// The LUT fitter's settings: data/films/lut-fit-settings.json, which web/scripts/fit_lut_lm.py reads too.
import data from '../../../../../../data/films/lut-fit-settings.json'

export interface FitSettings {
  /** Gray-ramp patches lighter than this target L* are fitted by plain least squares (null: none). */
  plainHighlightL: number | null
  /** The least weight of the test RAW's hard patches (0: their usual weight). */
  hardWeight: number
  /** The weight of the a* and b* miss of the gray ramp (0: no such term). */
  neutralWeight: number
  /** Whether the fit also starts from the LUT's grays and its mean saturation. */
  saturationStart: boolean
  /** The evaluations each start gets before the start with the lowest cost goes on. */
  probe: number
  /** The most evaluations of that start, the first `probe` included. */
  fitNfev: number
  /** The slowest fit of these settings that `epm2mod lut tune` measured, in seconds (rounded). */
  seconds: number
}

export const SETTINGS: FitSettings = data

/** How long a fit takes, from the time that `epm2mod lut tune` measured (settings.ts), rounded up to 10 seconds. */
export function fitTime(seconds: number = SETTINGS.seconds): string {
  const tens = Math.max(1, Math.ceil(seconds / 10)) * 10
  return tens >= 60 && tens % 60 === 0
    ? `${String(tens / 60)} minute${tens === 60 ? '' : 's'}`
    : `${String(tens)} seconds`
}
