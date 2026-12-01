// Fit a .cube LUT as a film simulation in a Web Worker (worker.ts).
import type { FirmwareTables } from './model'
import type { Score } from './groups'

export { applyCube, parseCube, type Cube } from './cube'
export { misses, type Grade, type Score } from './groups'
export { applyGrid } from './preview'
export type { FirmwareTables } from './model'

export interface FitRequest {
  cube: string
  firmware: FirmwareTables
}

export type FitReply =
  | { type: 'progress'; stage: string; nfev: number }
  | { type: 'done'; seconds: number; record: Uint8Array; score: Score; mono: boolean; grid: Float32Array }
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
