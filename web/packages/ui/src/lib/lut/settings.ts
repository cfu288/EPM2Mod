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
}

export const SETTINGS: FitSettings = data
