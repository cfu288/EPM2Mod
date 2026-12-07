import { films } from '../films'
import { lessMeasured } from './accuracy'
import { decodeBase64 } from '../lookfile'
import { applyCube, cubeProblem, defaultName, parseCube } from './cube'
import * as d from './dmath'
import { bandOf, gradeOf, hueDistance, membersOf, score } from './groups'
import { swatchPatches } from './preview'
import { renormalise } from './model'
import { encodeColourLook } from './record'

const cube2 = (rows: string) => `TITLE "t"\n# comment\nLUT_3D_SIZE 2\n${rows}`
const IDENTITY_ROWS = '0 0 0\n1 0 0\n0 1 0\n1 1 0\n0 0 1\n1 0 1\n0 1 1\n1 1 1\n'

describe('parseCube', () => {
  it('reads a 3-D table with red changing fastest and interpolates between its points', () => {
    const cube = parseCube(cube2(IDENTITY_ROWS))
    expect(cube.title).toBe('t')
    expect(applyCube(cube, 0.25, 0.5, 0.75)).toEqual([0.25, 0.5, 0.75])
    expect(applyCube(cube, -1, 2, 0)).toEqual([0, 1, 0])
  })

  it('reads a 1-D table and DOMAIN_MAX', () => {
    const cube = parseCube('LUT_1D_SIZE 2\nDOMAIN_MAX 2 2 2\n0 0 0\n1 1 1\n')
    expect(applyCube(cube, 1, 0.5, 0)).toEqual([0.5, 0.25, 0])
  })

  it('applies a Resolve shaper before the 3-D table', () => {
    const cube = parseCube(`LUT_1D_SIZE 2\nLUT_3D_SIZE 2\n0 0 0\n0.5 0.5 0.5\n${IDENTITY_ROWS}`)
    expect(applyCube(cube, 1, 1, 1)).toEqual([0.5, 0.5, 0.5])
  })

  it.each([
    ['', /not a .cube LUT/],
    ['LUT_3D_SIZE 2\n0 0 0\n', /has 1 rows, the sizes ask for 8/],
    ['LUT_3D_SIZE 2\n0 0\n', /line 2: expected 3 numbers/],
    ['LUT_3D_SIZE 1\n0 0 0\n', /LUT_3D_SIZE must be 2 to 129/],
    [cube2(IDENTITY_ROWS) + 'TITLE "late"\n', /after the table data/],
  ])('refuses %j', (text, message) => {
    expect(() => parseCube(text)).toThrow(message)
  })
})

/** The fields of a colour record (docs/reference/look-file-format.md), to encode them again. */
function decode(record: Uint8Array) {
  const view = new DataView(record.buffer, record.byteOffset)
  const s16 = (at: number, n: number) => Array.from({ length: n }, (_, i) => view.getInt16(at + 2 * i, true))
  const chroma = record.subarray(64, 161)
  const curve = (at: number) => {
    const out = [view.getUint16(at, true)]
    for (let i = 0; i < 1023; i++) {
      const byte = record[at + 2 + (i >> 1)] ?? 0
      out.push((out[i] ?? 0) + (i & 1 ? byte >> 4 : byte & 15))
    }
    return out
  }
  return {
    gain: view.getUint16(20, true),
    S: s16(22, 6),
    H: s16(34, 6),
    A: s16(46, 9),
    cb: { x: [...chroma.subarray(0, 16)], y: [...chroma.subarray(16, 32)], s: [...chroma.subarray(32, 49)] },
    cr: { x: [...chroma.subarray(49, 65)], y: [...chroma.subarray(65, 81)], s: [...chroma.subarray(81, 97), 0] },
    G: [0, 1, 2].map((c) => curve(164 + 514 * c)),
  }
}

describe('encodeColourLook', () => {
  it.each(films.slice(0, 6).map((film) => [film.id, film] as const))(
    'gives the bytes of the Python encoder for %s',
    (_id, film) => {
      const record = decodeBase64(film.record)
      expect(encodeColourLook({ name: film.name, ...decode(record) })).toEqual(record)
    },
  )

  it('refuses values the look file cannot hold', () => {
    const look = { name: 'X', ...decode(decodeBase64(films[0]?.record ?? '')) }
    expect(() => encodeColourLook({ ...look, A: [300, 0, 0, 0, 256, 0, 0, 0, 256] })).toThrow(/row 1 of the matrix/)
    expect(() => encodeColourLook({ ...look, gain: 70000 })).toThrow(/the gain/)
    expect(() => encodeColourLook({ ...look, name: 'a name too long here' })).toThrow(/at most 16 characters/)
    const steep = Array.from({ length: 1024 }, (_, i) => Math.min(i * 16, 1023))
    expect(() => encodeColourLook({ ...look, G: [steep, steep, steep] })).toThrow(/rise by 0 to 15/)
  })
})

describe('the model', () => {
  it('renormalises an art table as the camera does (fit_xp9.py)', () => {
    expect(renormalise([236, 20, 0, -5, 242, 19, -12, -25, 293]).map((v) => v * 2)).toEqual([
      386, -104, -26, -62, 336, -18, 0, -180, 436,
    ])
  })
})

describe('score', () => {
  it('grades natural colours with the thresholds of the feasibility study', () => {
    expect([gradeOf(1.4, 2.9), gradeOf(1.4, 3.1), gradeOf(2.9, 5.9), gradeOf(3.1, 4)]).toEqual([
      'close',
      'approximate',
      'approximate',
      'poor',
    ])
  })

  it('puts each patch into its groups by the target colour', () => {
    // a gray natural patch, a saturated red ColorChecker patch, a gamut-edge patch (not scored)
    const s = score([50, 0, 0, 50, 60, 10, 50, 0, 60], [5, 7, 10], [1, 6, 99])
    const by = Object.fromEntries(s.groups.map((g) => [g.id, g.mean]))
    expect(by).toEqual({ all: 3.5, neutrals: 1, reds: 6, saturated: 6 })
  })
})

describe('the result rows', () => {
  it('put each color difference into its band at 1, 3 and 5', () => {
    expect([0.5, 1, 2.9, 3, 4.9, 5, 9].map(bandOf)).toEqual([
      'same',
      'slight',
      'slight',
      'noticeable',
      'noticeable',
      'clear',
      'clear',
    ])
  })

  it('pick the test colors of a group and spread its examples from dark to light', () => {
    // Lab per patch: a gray, a red, a dark red, a gamut-edge red (not a test color)
    const lab = [50, 0, 0, 60, 50, 20, 30, 40, 10, 50, 60, 10]
    const kind = [5, 5, 7, 10]
    expect(membersOf('reds', kind, lab)).toEqual([1, 2])
    expect(membersOf('neutrals', kind, lab)).toEqual([0])
    expect(swatchPatches('reds', [1, 2], lab)).toEqual([2, 1])
    expect(hueDistance('reds', 12.5)).toBe(0)
    expect(hueDistance('reds', 345)).toBe(27.5)
  })
})

describe('lessMeasured', () => {
  it('flags tone curves further apart than any measured look, and moved deep shadows', () => {
    expect(lessMeasured(10, 0)).toBe(false)
    expect(lessMeasured(69, 0)).toBe(true)
    expect(lessMeasured(0, -4)).toBe(true)
    expect(lessMeasured(0, 3)).toBe(true)
  })
})

describe('dmath', () => {
  /** The largest relative difference between f and g on 10,001 points from `from` to `to`. */
  const worst = (f: (x: number) => number, g: (x: number) => number, from: number, to: number) => {
    let w = 0
    for (let i = 0; i <= 10000; i++) {
      const x = from + ((to - from) * i) / 10000
      w = Math.max(w, Math.abs(f(x) - g(x)) / Math.abs(g(x)))
    }
    return w
  }

  it('agrees with Math to a few units in the last place over the ranges the colour difference uses', () => {
    expect(worst(d.cbrt, Math.cbrt, 0.008, 1.2)).toBeLessThan(1e-15)
    expect(worst(d.pow24, (x) => x ** 2.4, 0.04, 1)).toBeLessThan(2e-15)
    expect(worst(d.exp, Math.exp, -130, 0)).toBeLessThan(1e-15)
    expect(
      worst(
        (x) => d.sin(x) + 2,
        (x) => Math.sin(x) + 2,
        -60,
        60,
      ),
    ).toBeLessThan(1e-15)
    expect(
      worst(
        (x) => d.cos(x) + 2,
        (x) => Math.cos(x) + 2,
        -60,
        60,
      ),
    ).toBeLessThan(1e-15)
    expect(
      worst(
        (x) => d.atan2(x, 0.7) + 4,
        (x) => Math.atan2(x, 0.7) + 4,
        -50,
        50,
      ),
    ).toBeLessThan(1e-15)
    expect(
      worst(
        (x) => d.atan2(0.7, x) + 4,
        (x) => Math.atan2(0.7, x) + 4,
        -50,
        50,
      ),
    ).toBeLessThan(1e-15)
  })
})

describe('a refused or long-named .cube file', () => {
  it.each([
    ['Provia to Nostalgic Neg sRGB.cube', 'Provia to'],
    ['provia-to-nostalgic-neg_sRGB.cube', 'provia-to'],
    ['Sixteen chars ok.cube', 'Sixteen chars ok'],
    ['Exactly sixteen! more.cube', 'Exactly sixteen!'],
    ['Supercalifragilisticexpialidocious.cube', 'Supercalifragili'],
    ['Plain.CUBE', 'Plain'],
  ])('%s gets the first name %j, never cut inside a word when it has several', (file, name) => {
    expect(defaultName(file)).toBe(name)
  })

  it.each([
    ['<!DOCTYPE html><html>', 'x.cube is a web page. Download the .cube file itself.'],
    ['\x89PNG\n1 2\n', 'x.cube is not a .cube LUT. Choose a file that ends in .cube.'],
    ['', 'x.cube is not a .cube LUT. Choose a file that ends in .cube.'],
    ['LUT_3D_SIZE 300\n', 'x.cube has a table size that this tool cannot read.'],
    ['LUT_3D_SIZE 2\n0 0 0\n', 'x.cube is damaged. Download it again.'],
  ])('%j is refused with what to do', (text, message) => {
    let reason = ''
    try {
      parseCube(text)
    } catch (error) {
      reason = (error as Error).message
    }
    expect(cubeProblem('x.cube', text, reason)).toBe(message)
  })
})
