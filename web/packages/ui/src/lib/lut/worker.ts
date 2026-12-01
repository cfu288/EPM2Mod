// The fit runs here, off the page's thread: it takes tens of seconds.
import data from '../../../../../../data/films/lut-model.json'
import { applyCube, parseCube } from './cube'
import { fitLut } from './fit'
import { makeModel, type ModelData } from './model'
import { changeGrid } from './preview'
import { encodeColourLook } from './record'
import type { FitReply, FitRequest } from './index'

const model = data as ModelData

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
    })
  } catch (error) {
    post({ type: 'error', message: error instanceof Error ? error.message : String(error) })
  }
}
