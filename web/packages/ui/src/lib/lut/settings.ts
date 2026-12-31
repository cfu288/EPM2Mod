// The LUT fitter's settings: data/films/lut-fit-settings.json, which the Python fitter reads too.
import data from '../../../../../../data/films/lut-fit-settings.json'

export interface FitSettings {
  /** The most evaluations of each fit. */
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
