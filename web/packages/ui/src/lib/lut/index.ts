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

/** The most residual evaluations of a fit (two starts of 300, a polish of 100): the progress bar's end. */
export const FIT_EVALUATIONS = 700

/** Fit a .cube text; `onProgress` gets the evaluations done so far. Rejects with the reason the LUT cannot be fitted. */
export function fitInWorker(
  cube: string,
  firmware: FirmwareTables,
  onProgress: (done: number) => void,
): Promise<FitDone> {
  const worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' })
  const offsets: Record<string, number> = { 'start neutral': 0, 'start Portra': 300, polish: 600 }
  return new Promise<FitDone>((resolve, reject) => {
    worker.onmessage = (event: MessageEvent<FitReply>) => {
      const reply = event.data
      if (reply.type === 'progress') {
        onProgress((offsets[reply.stage] ?? 0) + reply.nfev)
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
