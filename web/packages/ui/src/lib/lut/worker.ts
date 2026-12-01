// The fit runs here, off the page's thread: it takes tens of seconds.
import data from '../../../../../../data/films/lut-model.json'
import { srgbToLab } from './color'
import { applyCube, parseCube } from './cube'
import { fitLut } from './fit'
import { makeModel, type ModelData } from './model'
import { changeGrid } from './preview'
import { encodeColourLook } from './record'
import type { FitReply, FitRequest } from './index'

const model = data as ModelData

function spreadOf(G: Float64Array[]): number {
  let worst = 0
  for (let i = 0; i < 1024; i++) {
    const v = G.map((curve) => curve[i] ?? 0)
    worst = Math.max(worst, Math.max(...v) - Math.min(...v))
  }
  return worst / 4
}

/** The mean change of L* that the look makes to the gray-ramp patches darker than L* 15 in Natural. */
function shadowShift(predicted: Float64Array): number {
  const { jpg, kind } = model.patches
  const a = new Float64Array(3)
  const b = new Float64Array(3)
  let sum = 0
  let n = 0
  for (let i = 0; i < kind.length; i++) {
    if (kind[i] !== 2) continue
    srgbToLab(jpg[3 * i] ?? 0, jpg[3 * i + 1] ?? 0, jpg[3 * i + 2] ?? 0, a, 0)
    if ((a[0] ?? 0) >= 15) continue
    srgbToLab(predicted[3 * i] ?? 0, predicted[3 * i + 1] ?? 0, predicted[3 * i + 2] ?? 0, b, 0)
    sum += (b[0] ?? 0) - (a[0] ?? 0)
    n++
  }
  return n ? sum / n : 0
}

self.onmessage = (event: MessageEvent<FitRequest>) => {
  const { cube: text, firmware } = event.data
  const post = (reply: FitReply) => {
    self.postMessage(reply)
  }
  try {
    const cube = parseCube(text)
    const t0 = performance.now()
    const fit = fitLut(makeModel(model, firmware), model, (r, g, b) => applyCube(cube, r, g, b), {
      onProgress: (stage, nfev) => {
        post({ type: 'progress', stage, nfev })
      },
    })
    post({
      type: 'done',
      seconds: (performance.now() - t0) / 1000,
      record: encodeColourLook({ name: 'LUT', ...fit }),
      score: fit.score,
      mono: fit.mono,
      grid: changeGrid(model.patches.jpg, fit.predicted),
      spread: spreadOf(fit.G),
      shadowShift: shadowShift(fit.predicted),
    })
  } catch (error) {
    post({ type: 'error', message: error instanceof Error ? error.message : String(error) })
  }
}
