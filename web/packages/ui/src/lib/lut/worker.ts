// The fit runs here, off the page's thread: it takes tens of seconds.
import data from '../../../../../../data/films/lut-model.json'
import { srgbToLab } from './color'
import { applyCube, type Cube } from './cube'
import { fitLut, type Fit } from './fit'
import { makeModel, type ModelData } from './model'
import { membersOf, ROW_GROUPS } from './groups'
import { changeGrid, swatchPatches } from './preview'
import { encodeColourLook } from './record'
import type { FitReply, FitRequest, FitResult } from './index'

const model = data as ModelData

/** The example colours of each row group: in the LUT's colour and in the model's colour of the camera, 8-bit RGB. */
function swatchesOf(cube: Cube, predicted: Float64Array) {
  const { jpg, kind } = model.patches
  const rgb = new Float64Array(jpg.length)
  const lab = new Float64Array(jpg.length)
  for (let i = 0; i < kind.length; i++) {
    const out = applyCube(cube, (jpg[3 * i] ?? 0) / 255, (jpg[3 * i + 1] ?? 0) / 255, (jpg[3 * i + 2] ?? 0) / 255)
    for (let c = 0; c < 3; c++) rgb[3 * i + c] = Math.min(Math.max(out[c] ?? 0, 0), 1) * 255
    srgbToLab(rgb[3 * i] ?? 0, rgb[3 * i + 1] ?? 0, rgb[3 * i + 2] ?? 0, lab, 3 * i)
  }
  const pick = (v: ArrayLike<number>, list: number[]) =>
    list.flatMap((i) => [v[3 * i] ?? 0, v[3 * i + 1] ?? 0, v[3 * i + 2] ?? 0])
  return Object.fromEntries(
    ROW_GROUPS.map((id) => {
      const list = swatchPatches(id, membersOf(id, kind, lab), lab)
      return [id, { lut: pick(rgb, list), camera: pick(predicted, list) }]
    }),
  )
}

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
  const { cube, firmware } = event.data
  const post = (reply: FitReply) => {
    self.postMessage(reply)
  }
  try {
    const t0 = performance.now()
    const fit = fitLut(makeModel(model, firmware), model, (r, g, b) => applyCube(cube, r, g, b), {
      onProgress: (stage, nfev) => {
        post({ type: 'progress', stage, nfev })
      },
    })
    const result = (of: Fit): FitResult => ({
      record: encodeColourLook({ name: 'LUT', ...of }),
      score: of.score,
      mono: of.mono,
      grid: changeGrid(model.patches.jpg, of.predicted),
      spread: spreadOf(of.G),
      shadowShift: shadowShift(of.predicted),
      highlightShift: of.highlightShift,
      atLimit: of.atLimit,
      swatches: swatchesOf(cube, of.predicted),
      ...(of.base && { base: result(of.base) }),
    })
    post({ type: 'done', seconds: (performance.now() - t0) / 1000, ...result(fit) })
  } catch (error) {
    post({ type: 'error', message: error instanceof Error ? error.message : String(error) })
  }
}
