import json from '../../../../../../data/films/lut-model.json'
import { SYNTHETIC_TABLES } from '../../test/lutTables'
import { applyCube, parseCube } from './cube'
import { fitLut } from './fit'
import { CURVE_POINTS, makeModel, renderPre, renormalise, type ModelData } from './model'
import { encodeColourLook } from './record'

const real: ModelData = json
// A made-up camera: the synthetic tone tables, and every 16th patch of the test RAW with the JPEG colour that this
// camera gives it with neutral stages. A LUT that only bends the tone curve then has a known, exact fit.
const model = makeModel(real, SYNTHETIC_TABLES)
const data = ((): ModelData => {
  const { u, kind, weight } = real.patches
  const keep = Array.from(kind.keys()).filter((i) => i % 16 === 0)
  const three = (v: number[]) => keep.flatMap((i) => v.slice(3 * i, 3 * i + 3))
  const neutral = {
    G: [0, 1, 2].map(() => Float64Array.from({ length: CURVE_POINTS }, (_, i) => i)),
    sat: 1,
    S: Array<number>(6).fill(0),
    H: Array<number>(6).fill(0),
    P: renormalise([256, 0, 0, 0, 256, 0, 0, 0, 256]).map((v) => v / 128),
  }
  const us = three(u)
  const jpg = new Float64Array(us.length)
  for (let i = 0; i < us.length; i += 3) renderPre(model, neutral, us[i] ?? 0, us[i + 1] ?? 0, us[i + 2] ?? 0, jpg, i)
  return {
    ...real,
    patches: {
      u: us,
      jpg: Array.from(jpg, (v) => Math.min(Math.max(v, 0), 255)),
      kind: keep.map((i) => kind[i] ?? 0),
      weight: keep.map((i) => weight[i] ?? 0),
    },
  }
})()

/** A 1-D LUT that maps every channel through `curve`. */
const toneLut = (curve: (v: number) => number) =>
  parseCube(
    `LUT_1D_SIZE 65\n${Array.from({ length: 65 }, (_, i) =>
      Array(3)
        .fill(curve(i / 64).toFixed(6))
        .join(' '),
    ).join('\n')}\n`,
  )

function fit(curve: (v: number) => number) {
  const cube = toneLut(curve)
  const costs: number[] = []
  const result = fitLut(model, data, (r, g, b) => applyCube(cube, r, g, b), {
    fast: true,
    onProgress: (_stage, _nfev, cost) => costs.push(cost),
  })
  return { ...result, steps: costs }
}
/** The largest distance of the fitted tone curves from `curve`, in the curves' 10-bit codes. */
const curveError = (G: Float64Array[], curve: (v: number) => number) =>
  Math.max(...G.flatMap((g) => Array.from({ length: 1021 }, (_, x) => Math.abs((g[x] ?? 0) - 1020 * curve(x / 1020)))))

// a few seconds each
describe('fitLut on a made-up camera', { timeout: 120_000 }, () => {
  it('keeps the colours and the tone curves for a LUT that changes nothing', () => {
    const plain = fit((v) => v)
    expect(plain.score.natural.mean).toBeLessThan(0.2)
    expect(curveError(plain.G, (v) => v)).toBeLessThan(2)
    expect(plain.mono).toBe(false)
  })

  it('converges on the tone curve of a LUT that only darkens the middle grays', () => {
    const darker = (v: number) => v ** 1.15
    const dark = fit(darker)
    // the cost falls to a small part of what the first step left, and the colours end within ΔE 0.5 of the LUT's
    expect(dark.steps.at(-1)).toBeLessThan((dark.steps[0] ?? 0) / 20)
    expect(dark.score.natural.mean).toBeLessThan(0.5)
    expect(dark.score.natural.p95).toBeLessThan(1.5)
    // the curves are the LUT's to within 1% of their range
    expect(curveError(dark.G, darker)).toBeLessThan(10)
    // and the look file can hold the result
    expect(encodeColourLook({ name: 'LUT', ...dark })).toHaveLength(1708)
  })
})
