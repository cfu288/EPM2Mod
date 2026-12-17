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
  | {
      type: 'done'
      seconds: number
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
    }
  | { type: 'error'; message: string }

export type FitDone = Extract<FitReply, { type: 'done' }>

/** The most evaluations each stage of a fit makes (settings.ts): the starts, the best one on, the polish. */
const START_NAMES = ['neutral', 'LUT', ...(SETTINGS.saturationStart ? ['LUT saturation'] : []), 'Portra']
const STAGES: Record<string, [before: number, most: number]> = {
  ...Object.fromEntries(START_NAMES.map((name, i) => [`start ${name}`, [i * SETTINGS.probe, SETTINGS.probe]])),
  best: [START_NAMES.length * SETTINGS.probe, SETTINGS.fitNfev - SETTINGS.probe],
  polish: [(START_NAMES.length - 1) * SETTINGS.probe + SETTINGS.fitNfev, 100],
}
/** The most evaluations a fit makes. A stage that ends early moves the count on to the next stage's start. */
export const FIT_STEPS = (START_NAMES.length - 1) * SETTINGS.probe + SETTINGS.fitNfev + 100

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
        const [before, most] = STAGES[reply.stage] ?? [0, 0]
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
