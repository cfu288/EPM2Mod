// Fit a LUT as a film simulation in a Web Worker (worker.ts).
import { SETTINGS } from './settings'
import type { FirmwareTables } from './model'
import type { Cube } from './cube'
import type { Score } from './groups'

export type { FirmwareTables } from './model'
export { storedTables, storeTables, tablesOfFirmware } from './firmwareFile'

export interface FitRequest {
  cube: Cube
  firmware: FirmwareTables
}

export type FitReply =
  | { type: 'progress'; stage: string; nfev: number }
  | ({ type: 'done'; seconds: number } & FitResult)
  | { type: 'error'; message: string }

export interface FitResult {
  record: Uint8Array
  score: Score
  mono: boolean
  grid: Float32Array
  /** The largest gap between the look's three tone curves, in 8-bit codes. */
  spread: number
  /** How much the look moves Natural's darkest grays (L* below 15), in L*. */
  shadowShift: number
  /** How much lighter the camera makes the LUT's near-white grays, in L* (fit.ts highlightShift). */
  highlightShift: number
  /** Whether the LUT asks for more saturation or hue change than the camera gives (fit.ts atLimit). */
  atLimit: boolean
  /** Example colours of each row group (ROW_GROUPS): 8-bit RGB from the LUT and from the model of the camera. */
  swatches: Record<string, { lut: number[]; camera: number[] } | undefined>
  /** The best fit without Natural's color table, for a firmware that cannot read the table; absent when this one has none. */
  base?: FitResult
}

export type FitDone = Extract<FitReply, { type: 'done' }>

/** The most evaluations each stage of a fit makes (fit.ts): each start without and with Natural's 12-region table, each fit with its polish. */
const POLISH = 100
const RUNS = ['LUT', 'LUT, table', 'LUT saturation', 'LUT saturation, table']
const STAGES = Object.fromEntries(
  RUNS.flatMap((name, i) => {
    const before = i * (SETTINGS.fitNfev + POLISH)
    return [
      [name, [before, SETTINGS.fitNfev]],
      [`polish ${name}`, [before + SETTINGS.fitNfev, POLISH]],
    ]
  }),
) as Record<string, [before: number, most: number]>
/** The most evaluations the four fits make. A stage that ends early moves the count on to the next stage's start. The two extra runs for the
 * grays, which only some LUTs need, report FIT_STEPS: the four fits are done, and the page shows that the work goes on. */
export const FIT_STEPS = RUNS.length * (SETTINGS.fitNfev + POLISH)

/**
 * Fit a LUT; `onProgress` gets the evaluations done, 0 to FIT_STEPS. Rejects with the reason the LUT cannot be
 * fitted. When `signal` aborts, the worker stops: no more progress comes and the promise never settles.
 */
export function fitInWorker(
  cube: Cube,
  firmware: FirmwareTables,
  onProgress: (step: number) => void,
  signal?: AbortSignal,
): Promise<FitDone> {
  const worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' })
  signal?.addEventListener('abort', () => {
    worker.onmessage = null
    worker.terminate()
  })
  return new Promise<FitDone>((resolve, reject) => {
    worker.onmessage = (event: MessageEvent<FitReply>) => {
      const reply = event.data
      if (reply.type === 'progress') {
        const [before, most] = STAGES[reply.stage] ?? [FIT_STEPS, 0]
        onProgress(before + Math.min(reply.nfev, most))
        return
      }
      worker.terminate()
      if (reply.type === 'done') resolve(reply)
      else reject(new Error(reply.message))
    }
    worker.onerror = (event) => {
      worker.terminate()
      reject(new Error(event.message || 'the fit stopped'))
    }
    worker.postMessage({ cube, firmware } satisfies FitRequest)
  })
}
