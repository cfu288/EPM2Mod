import json from '../../../../../../data/films/lut-model.json'
import { SYNTHETIC_TABLES } from '../../test/lutTables'
import { HIGHLIGHT_MISS } from './accuracy'
import { applyCube, parseCube } from './cube'
import { fitLut } from './fit'
import { KIND } from './groups'
import { CURVE_POINTS, makeModel, renderPre, renormalise, type ModelData } from './model'
import { encodeColourLook } from './record'

const real: ModelData = json
/** The fit tests take minutes: they run where SLOW_TESTS=1 (tools/ci.sh, so every pull request), not in a local `npm test`. */
const SLOW = import.meta.env.SLOW_TESTS === '1'
// A made-up camera: the synthetic tone tables, and every 16th patch of the test RAW with the JPEG colour that this
// camera gives it with neutral stages. A LUT that only bends the tone curve then has a known, exact fit.
const model = makeModel(real, SYNTHETIC_TABLES)
/** The model data on the made-up camera, with the patches that `keep` takes (by index and kind). */
function madeUp(keep: (i: number, kind: number) => boolean): ModelData {
  const { u, kind, weight } = real.patches
  const kept = Array.from(kind.keys()).filter((i) => keep(i, kind[i] ?? 0))
  const three = (v: number[]) => kept.flatMap((i) => v.slice(3 * i, 3 * i + 3))
  const neutral = {
    G: [0, 1, 2].map(() => Float64Array.from({ length: CURVE_POINTS }, (_, i) => i)),
    sat: 1,
    S: Array<number>(6).fill(0),
    H: Array<number>(6).fill(0),
    P: renormalise([256, 0, 0, 0, 256, 0, 0, 0, 256]).map((v) => v / 128),
    naturalRegions: false,
  }
  const us = three(u)
  const jpg = new Float64Array(us.length)
  for (let i = 0; i < us.length; i += 3) renderPre(model, neutral, us[i] ?? 0, us[i + 1] ?? 0, us[i + 2] ?? 0, jpg, i)
  return {
    ...real,
    patches: {
      u: us,
      jpg: Array.from(jpg, (v) => Math.min(Math.max(v, 0), 255)),
      kind: kept.map((i) => kind[i] ?? 0),
      weight: kept.map((i) => weight[i] ?? 0),
    },
  }
}
const data = madeUp((i) => i % 16 === 0)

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
    onProgress: (_stage, _nfev, cost) => costs.push(cost),
  })
  return { ...result, steps: costs }
}
/** The largest distance of the fitted tone curves from `curve`, in the curves' 10-bit codes. */
const curveError = (G: Float64Array[], curve: (v: number) => number) =>
  Math.max(...G.flatMap((g) => Array.from({ length: 1021 }, (_, x) => Math.abs((g[x] ?? 0) - 1020 * curve(x / 1020)))))

// a few seconds each
describe.runIf(SLOW)('fitLut on a made-up camera', { timeout: 120_000 }, () => {
  it('keeps the colours and the tone curves for a LUT that changes nothing', () => {
    const plain = fit((v) => v)
    expect(plain.score.natural.mean).toBeLessThan(0.2)
    expect(curveError(plain.G, (v) => v)).toBeLessThan(2)
    expect(plain.mono).toBe(false)
  })

  it('converges on the tone curve of a LUT that only darkens the middle grays', () => {
    const darker = (v: number) => v ** 1.15
    const dark = fit(darker)
    // the cost falls from what the first step left (the start has the LUT's grays already), and the colors end within ΔE 0.5 of the LUT's
    expect(dark.steps.at(-1)).toBeLessThan((dark.steps[0] ?? 0) / 4)
    expect(dark.score.natural.mean).toBeLessThan(0.5)
    expect(dark.score.natural.p95).toBeLessThan(1.5)
    // the curves are the LUT's to within 1% of their range
    expect(curveError(dark.G, darker)).toBeLessThan(10)
    // and the look file can hold the result
    expect(encodeColourLook({ name: 'LUT', ...dark })).toHaveLength(1708)
  })
})

/** A test LUT of src/test/luts (web/scripts/make_lut_fixtures.py). */
const LUTS = import.meta.glob<string>('../../test/luts/*.cube', { query: '?raw', import: 'default', eager: true })
const testLut = (name: string) => parseCube(LUTS[`../../test/luts/${name}.cube`] ?? '')
// Every patch of the dense gray ramp, whose brightest ones Natural clips to white, and every 64th other patch
const grayRich = madeUp((i, kind) => kind === KIND.grayRamp || i % 64 === 0)
const fitOn = (patches: ModelData, cube: ReturnType<typeof parseCube>) =>
  fitLut(model, patches, (r, g, b) => applyCube(cube, r, g, b))
const group = (fit: ReturnType<typeof fitOn>, id: string) => fit.score.groups.find((g) => g.id === id)

// The kinds of LUT that photographers reported as hard to fit. About 30 seconds each on a fast computer.
describe.runIf(SLOW)('fitLut on reported LUTs', { timeout: 300_000 }, () => {
  it('keeps a dimmed white, so highlights roll off as in the LUT', () => {
    // the LUT takes white to 229 of 255; a fit from neutral curves alone kept the camera's white (1.1 L* too light)
    const fit = fitOn(grayRich, testLut('dimmed-white'))
    expect(Math.abs(fit.highlightShift)).toBeLessThan(0.5)
    expect(group(fit, 'highlights')?.mean).toBeLessThan(0.5)
  })

  it('fits a strongly saturated, contrasty LUT (Velvia-like)', () => {
    // a fit from neutral curves alone ended at natural colours 1.4 and skin 1.4
    const fit = fitOn(grayRich, testLut('velvia-like'))
    expect(fit.score.natural.mean).toBeLessThan(0.8)
    expect(group(fit, 'skin')?.mean).toBeLessThan(0.8)
  })

  it('keeps the pink tint of highlights that the LUT has, and adds none', () => {
    const fit = fitOn(grayRich, testLut('pink-highlights'))
    expect(group(fit, 'highlights')?.mean).toBeLessThan(0.5)
    expect(fit.score.natural.mean).toBeLessThan(0.2)
  })

  it('fits a LUT that takes saturation out of bright colours as well as the camera allows', () => {
    // the camera's saturation is the same at every lightness: the fit settles between bright and dark colours
    const fit = fitOn(grayRich, testLut('bright-desaturating'))
    expect(fit.score.natural.mean).toBeLessThan(0.6)
    expect(group(fit, 'highlights')?.mean).toBeLessThan(0.5)
  })

  it.each(['bright-desaturating', 'colour-pop-red'])(
    'keeps the light grays of %s, which no fit for colors alone does',
    (name) => {
      const fit = fitOn(grayRich, testLut(name))
      expect(Math.abs(fit.highlightShift)).toBeLessThan(HIGHLIGHT_MISS)
      expect(fit.gray).toBeLessThan(1)
    },
  )

  it('reports a LUT that asks for more saturation than the camera gives', () => {
    // three times the saturation of the input: the gain ends at the top of its range
    const v = Array.from({ length: 9 }, (_, i) => i / 8)
    const rows = v.flatMap((b) =>
      v.flatMap((g) =>
        v.map((r) => {
          const y = 0.2126 * r + 0.7152 * g + 0.0722 * b
          return [r, g, b].map((c) => Math.min(Math.max(y + 3 * (c - y), 0), 1).toFixed(5)).join(' ')
        }),
      ),
    )
    expect(fitOn(data, parseCube(`LUT_3D_SIZE 9\n${rows.join('\n')}\n`)).atLimit).toBe(true)
    expect(fitOn(data, testLut('identity')).atLimit).toBe(false)
  })
})
