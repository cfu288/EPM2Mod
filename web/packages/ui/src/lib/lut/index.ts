// Fit a .cube LUT as a film simulation in a Web Worker (worker.ts).
import type { FirmwareTables } from './model'
import type { Score } from './groups'

export type { FirmwareTables } from './model'
export { storedTables, storeTables, tablesOfFirmware } from './firmwareFile'

export interface FitRequest {
  cube: string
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
      /** Example colours of each row group (ROW_GROUPS): 8-bit RGB from the LUT and from the model of the camera. */
      swatches: Record<string, { lut: number[]; camera: number[] } | undefined>
    }
  | { type: 'error'; message: string }

export type FitDone = Extract<FitReply, { type: 'done' }>

/** The steps of a fit: two starts, then the polish with the rounded values. */
export const FIT_STEPS = 3

/** Fit a .cube text; `onProgress` gets the step it is on, 1 to FIT_STEPS. Rejects with the reason the LUT cannot be fitted. */
export function fitInWorker(
  cube: string,
  firmware: FirmwareTables,
  onProgress: (step: number) => void,
): Promise<FitDone> {
  const worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' })
  const steps: Record<string, number> = { 'start neutral': 1, 'start Portra': 2, polish: 3 }
  return new Promise<FitDone>((resolve, reject) => {
    worker.onmessage = (event: MessageEvent<FitReply>) => {
      const reply = event.data
      if (reply.type === 'progress') {
        onProgress(steps[reply.stage] ?? 1)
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
