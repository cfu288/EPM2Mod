import json from '../../../../../../data/films/lut-model.json'
import { films } from '../films'
import { lessMeasured } from './accuracy'
import { decodeBase64, NAME_BYTES, nameProblem } from '../lookfile'
import {
  applyCube,
  cubeAdvice,
  cubeProblem,
  defaultName,
  forFinishedPictures,
  HALD_SIZES,
  haldProblem,
  logCurveOf,
  madeForLinear,
  parseCube,
  parseHald,
  readLut,
  sceneLight,
} from './cube'
import * as d from './dmath'
import { bandOf, gradeOf, hueDistance, membersOf, score } from './groups'
import { swatchPatches } from './preview'
import { M5300, renormalise } from './model'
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
    naturalRegions: record[161] === 1,
    G: [0, 1, 2].map((c) => curve(164 + 514 * c)),
  }
}

describe('encodeColourLook', () => {
  it.each(films.slice(0, 6).map((film) => [film.id, film] as const))(
    'gives the bytes of the Python encoder for %s',
    (_id, film) => {
      const record = decodeBase64(film.records[0] ?? '')
      record[162] = 0 // the revision: a LUT has none
      expect(encodeColourLook({ name: film.name, ...decode(record) })).toEqual(record)
    },
  )

  it('keeps in byte 161 whether the 12-region table of Natural stays on, and changes nothing else', () => {
    const film = { name: 'X', ...decode(decodeBase64(films[0]?.records[0] ?? '')) }
    const [off, on] = [false, true].map((naturalRegions) => encodeColourLook({ ...film, naturalRegions }))
    expect([...(on ?? [])].flatMap((v, i) => (v === off?.[i] ? [] : [i, off?.[i], v]))).toEqual([161, 0, 1])
  })

  it('refuses values the look file cannot hold', () => {
    const look = { name: 'X', ...decode(decodeBase64(films[0]?.records[0] ?? '')) }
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

  it('puts the target colours lighter than L* 85 into the highlights', () => {
    // a near-white gray ramp patch and a mid gray one
    const s = score([90, 0, 0, 60, 0, 0], [2, 2], [2, 1])
    const by = Object.fromEntries(s.groups.map((g) => [g.id, g.mean]))
    expect(by).toEqual({ all: 1.5, neutrals: 1.5, highlights: 2 })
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
  // the file names of github.com/abpy/FujifilmCameraProfiles, and others
  const NAMES: [string, string][] = [
    ['Provia to Nostalgic Neg sRGB.cube', 'Nostalgic Neg'],
    ['Provia to Nostalgic Neg DisplayP3.cube', 'Nostalgic Neg'],
    ['Provia to Classic Neg sRGB.cube', 'Classic Neg'],
    ['Provia to Bleach Bypass sRGB.cube', 'Bleach Bypass'],
    ['astia_sRGB.cube', 'Astia'],
    ['bleach bypass_sRGB.cube', 'Bleach Bypass'],
    ['classic chrome_sRGB.cube', 'Classic Chrome'],
    ['classic neg_DisplayP3.cube', 'Classic Neg'],
    ['eterna_sRGB.cube', 'Eterna'],
    ['nostalgic neg_sRGB.cube', 'Nostalgic Neg'],
    ['pro neg hi_sRGB.cube', 'Pro Neg Hi'],
    ['pro neg std_sRGB.cube', 'Pro Neg Std'],
    ['provia_sRGB.cube', 'Provia'],
    ['reala ace_sRGB.cube', 'Reala Ace'],
    ['velvia_sRGB.cube', 'Velvia'],
    ['provia-to-nostalgic-neg_sRGB.cube', 'Nostalgic Neg'],
    ['XT6_FLog2_FGamut_to_ETERNA_BT.709_33grid_V.1.00.cube', 'XT6 FLog2 FGamut'],
    ['Demo-Warm.cube', 'Demo Warm'],
    ['teal-orange.cube', 'Teal Orange'],
    ['Kodak 2383 Rec709 33x33x33.cube', 'Kodak 2383'],
    ['to.cube', 'To'],
    ['Sixteen chars ok.cube', 'Sixteen chars ok'],
    ['Exactly sixteen! more.cube', 'Exactly sixteen!'],
    ['Supercalifragilisticexpialidocious.cube', 'Supercalifragili'],
    ['Plain.CUBE', 'Plain'],
    ['Fuji Velvia 50.png', 'Fuji Velvia 50'],
  ]
  it.each(NAMES)('%s gets the first name %j', (file, name) => {
    expect(defaultName(file)).toBe(name)
    expect(nameProblem(defaultName(file))).toBeNull()
    expect(defaultName(file).length).toBeLessThanOrEqual(NAME_BYTES)
  })

  it('gives the eleven Fujifilm film simulations eleven names', () => {
    const fuji = NAMES.filter(([file]) => /^[a-z ]+_(sRGB|DisplayP3)\.cube$/.test(file)).map(([, name]) => name)
    expect(fuji).toHaveLength(11)
    expect(new Set(fuji).size).toBe(11)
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

/** A 1-D LUT that maps every gray through `curve`: made-up tables with the gray curves of the kinds of LUT. */
const grayLut = (curve: (v: number) => number) =>
  parseCube(
    `LUT_1D_SIZE 65\n${Array.from({ length: 65 }, (_, i) =>
      Array(3)
        .fill(curve(i / 64).toFixed(5))
        .join(' '),
    ).join('\n')}\n`,
  )

describe('a LUT that is not made for finished pictures', () => {
  it.each([
    ['no change', (v: number) => v, true],
    ['more contrast', (v: number) => 0.5 + 0.5 * Math.sign(v - 0.5) * Math.abs(2 * v - 1) ** 0.7, true],
    ['a faded look', (v: number) => 0.07 + 0.86 * v, true],
    ['a film look on a finished picture (mid gray to 0.53)', (v: number) => v ** 0.92, true],
    // Kodak Portra 400 2 of the RawTherapee Film Simulation Collection lifts middle gray to 0.62
    ['a bright film look on a finished picture (mid gray to 0.62)', (v: number) => v ** 0.69, true],
    // the grays cannot tell these from a look: madeForLinear knows the files by name
    ['a tone curve for a linear tone curve (mid gray to 0.68)', (v: number) => v ** 0.55, true],
    // the RawTherapee collection's BleachBypass1 and CrispWarm
    ['a look that makes middle gray white', (v: number) => Math.min(v / 0.49, 1), true],
    ['a look that makes the darkest tenth black (mid gray to 0.43)', (v: number) => Math.max(v - 0.12, 0) / 0.88, true],
    [
      'a log to display curve (the darkest tenth to black, mid gray to 0.73)',
      (v: number) => Math.min(Math.max((v - 0.1) / 0.55, 0), 1),
      false,
    ],
  ])('%s: for finished pictures %j', (_, curve, finished) => {
    expect(forFinishedPictures(grayLut(curve))).toBe(finished)
  })

  it('knows the LUTs of FujifilmCameraProfiles for a linear tone curve by name or header, not their conversions', () => {
    const header = '# sRGB\n# github.com/abpy/FujifilmCameraProfiles\n'
    expect(
      [
        ['nostalgic neg_sRGB.cube', ''],
        ['velvia_DisplayP3.cube', ''],
        ['provia_sRGB.png', ''],
        ['Mine.cube', header],
        ['Provia to Classic Neg sRGB.cube', header],
        ['Mine.cube', ''],
      ].map(([name, text]) => madeForLinear(name ?? '', text ?? '')),
    ).toEqual([true, true, true, true, false, false])
  })

  it('is refused, with the right file of FujifilmCameraProfiles when that has one', () => {
    expect(cubeAdvice('nostalgic neg_sRGB.cube', true, null, true)).toEqual({
      stop: true,
      text: 'nostalgic neg_sRGB.cube is made for pictures with a linear tone curve (FujifilmCameraProfiles), not for finished pictures, so the result would be wrong. Choose Provia to Nostalgic Neg sRGB.cube from the folder "provia conversion luts" instead.',
    })
    expect(cubeAdvice('classic neg_DisplayP3.cube', true, null, true)?.text).toContain(
      'Choose Provia to Classic Neg sRGB.cube',
    )
    expect(cubeAdvice('Look.cube', false)).toEqual({
      stop: false,
      text: 'Look.cube may be made for log footage. If it is, the result will be wrong. Choose the sRGB file if there is one.',
    })
  })

  it('never stops a high-contrast look, whose grays can match those of a log LUT', () => {
    const sigmoid = (v: number) => 1 / (1 + Math.exp(-12 * (v - 0.4)))
    const curves = [
      (v: number) => (sigmoid(v) - sigmoid(0)) / (sigmoid(1) - sigmoid(0)),
      (v: number) => Math.min(Math.max((v - 0.15) / 0.5, 0), 1),
      (v: number) => Math.min(Math.max((v - 0.25) / 0.35, 0), 1),
    ]
    for (const curve of curves) {
      const finished = forFinishedPictures(grayLut(curve))
      expect(finished).toBe(false)
      expect(cubeAdvice('HiBW.cube', finished)?.stop).toBe(false)
    }
  })

  it('is fitted with a note when it is a Display P3 file, and with nothing to say otherwise', () => {
    expect(cubeAdvice('Provia to Nostalgic Neg DisplayP3.cube', true)).toEqual({
      stop: false,
      text: 'Provia to Nostalgic Neg DisplayP3.cube is made for Display P3 screens. Its colors come out slightly different here. Choose the sRGB file if there is one.',
    })
    expect(cubeAdvice('Provia to Nostalgic Neg sRGB.cube', true)).toBeNull()
    expect(cubeAdvice('nostalgic neg_sRGB.cube', true)).toBeNull()
  })
})

describe('readLut', () => {
  const LUTS = import.meta.glob<string>('../../test/luts/*.cube', { query: '?raw', import: 'default', eager: true })
  const logLut = LUTS['../../test/luts/dimmed-white_F-Log2C.cube'] ?? ''
  const reference = parseCube(LUTS['../../test/luts/dimmed-white.cube'] ?? '')
  /** A Natural value as the sRGB value of the scene's light, which is what the log LUT was made for. */
  const scene = (v: number) => {
    const y = Math.min(sceneLight(v), 1)
    return y <= 0.0031308 ? 12.92 * y : 1.055 * y ** (1 / 2.4) - 0.055
  }
  /** The largest channel difference from the dimmed white of the scene: on 33 grays, and its mean on 512 colours of a fixed grid. */
  const errors = (cube: ReturnType<typeof parseCube>) => {
    const diff = (r: number, g: number, b: number) => {
      const a = applyCube(cube, r, g, b)
      const e = applyCube(reference, scene(r), scene(g), scene(b))
      return Math.max(...a.map((v, c) => Math.abs(v - (e[c] ?? 0))))
    }
    const grays = Math.max(...Array.from({ length: 33 }, (_, i) => diff(i / 32, i / 32, i / 32)))
    const v = Array.from({ length: 8 }, (_, i) => (i + 0.5) / 8)
    const all = v.flatMap((r) => v.flatMap((g) => v.map((b) => diff(r, g, b))))
    return { grays, mean: all.reduce((s, x) => s + x, 0) / all.length }
  }

  it('names the log curve of a file', () => {
    expect(
      ['XH2S_F-Log2C_to_ETERNA.cube', 'flog2_provia.cube', 'FLog2 C.cube', 'Provia sRGB.cube'].map(logCurveOf),
    ).toEqual(['F-Log2C', 'F-Log2', 'F-Log2C', null])
  })

  it('takes the contrast of Natural off, so that a log LUT does not darken shadows twice', () => {
    const { u, jpg, kind } = json.patches
    const grays = kind.flatMap((k, i) => (k === 6 ? [i] : [])).filter((i) => (jpg[3 * i + 1] ?? 0) < 220)
    expect(grays.length).toBeGreaterThan(80)
    for (const i of grays) {
      // the test RAW gives middle gray, 0.18, the value 264 after the color matrix (docs/dev/lut-fitter.md, step 1)
      const light = ([3, 4, 5].reduce((s, m, c) => s + (M5300[m] ?? 0) * (u[3 * i + c] ?? 0), 0) / 264) * 0.18
      expect(Math.abs(sceneLight((jpg[3 * i + 1] ?? 0) / 255) - light)).toBeLessThan(0.002 + 0.04 * light)
    }
  })

  it('converts a LUT for F-Log2C footage to sRGB input, which the fit takes', () => {
    // the test LUT is the dimmed white made for F-Log2C (web/scripts/make_lut_fixtures.py)
    expect(forFinishedPictures(parseCube(logLut))).toBe(false)
    const read = readLut('dimmed-white_F-Log2C.cube', logLut)
    expect(read.converted).toBe('F-Log2C')
    expect(forFinishedPictures(read.cube)).toBe(true)
    const e = errors(read.cube)
    expect(e.grays).toBeLessThan(0.05)
    expect(e.mean).toBeLessThan(0.04)
    expect(cubeAdvice('dimmed-white_F-Log2C.cube', true, 'F-Log2C')?.stop).toBe(false)
  })

  it('takes the primaries from the name: the same file read as F-Log2 misses its colours', () => {
    const e = errors(readLut('dimmed-white_F-Log2.cube', logLut).cube)
    expect(e.grays).toBeLessThan(0.05)
    expect(e.mean).toBeGreaterThan(0.1)
  })

  it('leaves a log LUT of an unknown curve as it is, with a note', () => {
    const read = readLut('dimmed-white.cube', logLut)
    expect(read.converted).toBeNull()
    expect(cubeAdvice('dimmed-white.cube', forFinishedPictures(read.cube))?.text).toContain(
      'may be made for log footage',
    )
  })
})

describe('parseHald', () => {
  /** The pixels of an identity HaldCLUT of level 2 (8 × 8 pixels, 4 points a side), RGBA as a canvas gives them. */
  const identity = () => {
    const pixels = new Uint8ClampedArray(4 * 64)
    for (let i = 0; i < 64; i++)
      pixels.set([85 * (i % 4), 85 * (Math.floor(i / 4) % 4), 85 * Math.floor(i / 16), 255], 4 * i)
    return pixels
  }

  it('reads the table of the picture, red fastest, with the level from its size', () => {
    const cube = parseHald(8, 8, identity(), 4)
    expect(cube.table3d?.size).toBe(4)
    for (const [r, g, b] of [
      [0, 0, 0],
      [1, 0, 0],
      [0.2, 0.5, 0.9],
      [1, 1, 1],
    ] as const)
      expect(applyCube(cube, r, g, b).map((v) => v.toFixed(6))).toEqual([r, g, b].map((v) => v.toFixed(6)))
  })

  it('refuses a picture that is not square with a side of a level cubed', () => {
    for (const [w, h] of [
      [8, 9],
      [10, 10],
      [1, 1],
    ] as const)
      expect(() => parseHald(w, h, new Uint8ClampedArray(4 * w * h), 4)).toThrow(HALD_SIZES)
  })

  it('tells the reader what to choose instead', () => {
    expect(haldProblem('photo.png')).toBe(
      'photo.png is not a HaldCLUT. Choose a HaldCLUT .png file (a square picture, such as 512 or 1728 pixels wide) or a .cube file.',
    )
  })
})
