// .cube LUT files (Adobe/Resolve): a 1-D table, a 3-D table, or a 1-D shaper followed by a 3-D table (Resolve).
import { NAME_BYTES } from '../lookfile'

/** One table of a .cube file: `size` points per side, RGB triples with red changing fastest (3-D). */
interface Table {
  size: number
  data: Float32Array
  min: [number, number, number]
  max: [number, number, number]
}

export interface Cube {
  title: string
  /** The 1-D table (a shaper when `table3d` is also set). */
  table1d: Table | null
  table3d: Table | null
}

const MAX_3D = 129
const MAX_1D = 65536

function numbers(words: string[], count: number, line: number): number[] {
  const values = words.map(Number)
  if (values.length !== count || values.some((v) => !Number.isFinite(v)))
    throw new Error(`line ${String(line)}: expected ${String(count)} numbers`)
  return values
}

/** Parse a .cube file. Throws an Error that says what is wrong, with the line number. */
export function parseCube(text: string): Cube {
  let title = ''
  let size1 = 0
  let size3 = 0
  let dmin: [number, number, number] = [0, 0, 0]
  let dmax: [number, number, number] = [1, 1, 1]
  let range1: [number, number] | null = null
  let range3: [number, number] | null = null
  const rows: number[] = []
  text.split(/\r?\n/).forEach((raw, i) => {
    const line = i + 1
    const text = raw.replace(/#.*/, '').trim()
    if (!text) return
    const [key = '', ...rest] = text.split(/\s+/)
    if (/^[-+.\d]/.test(key)) {
      rows.push(...numbers([key, ...rest], 3, line))
      return
    }
    if (rows.length) throw new Error(`line ${String(line)}: '${key}' after the table data`)
    if (key === 'TITLE') title = text.slice(5).trim().replace(/^"|"$/g, '')
    else if (key === 'LUT_1D_SIZE') size1 = numbers(rest, 1, line)[0] ?? 0
    else if (key === 'LUT_3D_SIZE') size3 = numbers(rest, 1, line)[0] ?? 0
    else if (key === 'DOMAIN_MIN') dmin = numbers(rest, 3, line) as [number, number, number]
    else if (key === 'DOMAIN_MAX') dmax = numbers(rest, 3, line) as [number, number, number]
    else if (key === 'LUT_1D_INPUT_RANGE') range1 = numbers(rest, 2, line) as [number, number]
    else if (key === 'LUT_3D_INPUT_RANGE') range3 = numbers(rest, 2, line) as [number, number]
    // other keywords (LUT_IN_VIDEO_RANGE and the like) do not change the table
  })
  if (!size1 && !size3) throw new Error('no LUT_1D_SIZE or LUT_3D_SIZE: not a .cube LUT')
  if (size1 && (!Number.isInteger(size1) || size1 < 2 || size1 > MAX_1D))
    throw new Error(`LUT_1D_SIZE must be 2 to ${String(MAX_1D)}`)
  if (size3 && (!Number.isInteger(size3) || size3 < 2 || size3 > MAX_3D))
    throw new Error(`LUT_3D_SIZE must be 2 to ${String(MAX_3D)}`)
  const want = 3 * (size1 + size3 ** 3)
  if (rows.length !== want)
    throw new Error(`the table has ${String(rows.length / 3)} rows, the sizes ask for ${String(want / 3)}`)
  for (let c = 0; c < 3; c++)
    if (!((dmax[c] ?? 1) > (dmin[c] ?? 0))) throw new Error('DOMAIN_MAX must be above DOMAIN_MIN')
  const domain = (range: [number, number] | null): Pick<Table, 'min' | 'max'> =>
    range ? { min: [range[0], range[0], range[0]], max: [range[1], range[1], range[1]] } : { min: dmin, max: dmax }
  const data = Float32Array.from(rows)
  return {
    title,
    table1d: size1 ? { size: size1, data: data.subarray(0, 3 * size1), ...domain(range1) } : null,
    table3d: size3 ? { size: size3, data: data.subarray(3 * size1), ...domain(range3) } : null,
  }
}

/** What a HaldCLUT picture's size is. */
export const HALD_SIZES = 'a HaldCLUT is square and 512, 1728 or another level cubed pixels wide'

/**
 * The 3-D table of a HaldCLUT picture. A HaldCLUT of level L is a square picture L³ pixels wide that lists the
 * L² × L² × L² table, red fastest, row by row. `pixels` holds 8-bit values, `channels` per pixel; the first three are
 * RGB. Throws an Error that says what is wrong when the picture is not square with a side of a level cubed, level 2
 * to 16.
 */
export function parseHald(width: number, height: number, pixels: ArrayLike<number>, channels: number): Cube {
  const level = Math.round(Math.cbrt(width))
  if (width !== height || level ** 3 !== width || level < 2 || level > 16)
    throw new Error(`${String(width)} × ${String(height)} pixels; ${HALD_SIZES}`)
  const count = width * height
  const data = new Float32Array(3 * count)
  for (let i = 0; i < count; i++) for (let c = 0; c < 3; c++) data[3 * i + c] = (pixels[channels * i + c] ?? 0) / 255
  return { title: '', table1d: null, table3d: { size: level * level, data, min: [0, 0, 0], max: [1, 1, 1] } }
}

function at(t: Table, x: number, c: number): number {
  const lo = t.min[c] ?? 0
  const hi = t.max[c] ?? 1
  return Math.min(Math.max((x - lo) / (hi - lo), 0), 1) * (t.size - 1)
}

function apply1d(t: Table, rgb: number[]): void {
  for (let c = 0; c < 3; c++) {
    const p = at(t, rgb[c] ?? 0, c)
    const i = Math.min(Math.floor(p), t.size - 2)
    const f = p - i
    rgb[c] = (t.data[3 * i + c] ?? 0) * (1 - f) + (t.data[3 * (i + 1) + c] ?? 0) * f
  }
}

function apply3d(t: Table, rgb: number[]): void {
  const n = t.size
  const pr = at(t, rgb[0] ?? 0, 0)
  const pg = at(t, rgb[1] ?? 0, 1)
  const pb = at(t, rgb[2] ?? 0, 2)
  const r0 = Math.min(Math.floor(pr), n - 2)
  const g0 = Math.min(Math.floor(pg), n - 2)
  const b0 = Math.min(Math.floor(pb), n - 2)
  const fr = pr - r0
  const fg = pg - g0
  const fb = pb - b0
  const d = t.data
  for (let c = 0; c < 3; c++) {
    let v = 0
    for (let k = 0; k < 8; k++) {
      const dr = k & 1
      const dg = (k >> 1) & 1
      const db = (k >> 2) & 1
      const w = (dr ? fr : 1 - fr) * (dg ? fg : 1 - fg) * (db ? fb : 1 - fb)
      if (w) v += w * (d[3 * (r0 + dr + n * (g0 + dg + n * (b0 + db))) + c] ?? 0)
    }
    rgb[c] = v
  }
}

/** The LUT applied to one colour, RGB 0 to 1 (clipped to 0 to 1 first, as the Python fitter does); not clipped after. */
export function applyCube(cube: Cube, r: number, g: number, b: number): [number, number, number] {
  const rgb = [r, g, b].map((v) => Math.min(Math.max(v, 0), 1))
  if (cube.table1d) apply1d(cube.table1d, rgb)
  if (cube.table3d) apply3d(cube.table3d, rgb)
  return [rgb[0] ?? 0, rgb[1] ?? 0, rgb[2] ?? 0]
}

/** Words of a file name that say how the LUT is stored, not what it looks like. */
const TAGS = /\b(sRGB|Display\s?P3|P3|Rec\.?\s?709|BT\.?\s?709|\d+\s?(grid|pt|points?)|\d+x\d+x\d+)\b/gi

/**
 * The file name as a first name on the camera. "Provia to Nostalgic Neg sRGB.cube" gives "Nostalgic Neg": the words
 * up to a "to", the color space and the table size are left out. A name in small letters gets capitals, and a long
 * name is cut at the end of a word.
 */
export function defaultName(fileName: string): string {
  const words = fileName
    .replace(/\.(cube|png)$/i, '')
    .replace(/[^\x20-\x7e]/g, '')
    .replace(/[_-]+/g, ' ')
    .replace(TAGS, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  const look = words.replace(/^\S+ to (?=\S)/i, '')
  const base = look === look.toLowerCase() ? look.replace(/\b[a-z]/g, (c) => c.toUpperCase()) : look
  if (base.length <= NAME_BYTES) return base
  const cut = base.slice(0, NAME_BYTES + 1).replace(/\s+\S*$/, '')
  return cut.length <= NAME_BYTES ? cut : base.slice(0, NAME_BYTES) // one long word is cut
}

/** How bright the LUT makes a gray of the given level, 0 to 1 (Rec. 709 luma). */
function grayOut(cube: Cube, level: number): number {
  const [r, g, b] = applyCube(cube, level, level, level)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/**
 * Whether the LUT's grays are not those of a LUT for log footage, which makes the darkest tenth black (at most 0.014
 * in 27 such files) and middle gray bright (0.79 in the test LUT). This is a hint, not proof: a high-contrast look can
 * have the same grays, and many log LUTs lift their blacks or keep middle gray under 0.65. So the reader gets a note
 * (cubeAdvice) and the LUT is still fitted. The grays cannot tell a LUT for a linear tone curve from a look: see
 * madeForLinear.
 */
export function forFinishedPictures(cube: Cube): boolean {
  return !(grayOut(cube, 0.1) <= 0.02 && grayOut(cube, 0.5) >= 0.65)
}

/** The film simulations of github.com/abpy/FujifilmCameraProfiles. */
const FUJI_FILMS =
  'astia|bleach bypass|classic chrome|classic neg|eterna|nostalgic neg|pro neg hi|pro neg std|provia|reala ace|velvia'

/**
 * Whether a LUT is one of FujifilmCameraProfiles' LUTs for pictures with a linear tone curve, by its file name or its
 * header comments. Its "Provia to" files are for finished pictures. The table itself cannot tell: those LUTs lift
 * middle gray to 0.666 to 0.774, and looks for finished pictures reach 1.0. A renamed file without its header is
 * not recognised.
 */
export function madeForLinear(name: string, header: string): boolean {
  if (new RegExp(`^(${FUJI_FILMS})_(srgb|displayp3)\\.(cube|png)$`, 'i').test(name)) return true
  return header.includes('github.com/abpy/FujifilmCameraProfiles') && !/^provia to /i.test(name)
}

/** A log curve that a LUT can be made for, and that the fit can convert to sRGB input. */
export type LogCurve = 'F-Log2C' | 'F-Log2'

/**
 * Fujifilm's F-Log2 curve, scene reflection to code value. F-Log2C has the same curve with the F-Gamut C primaries
 * (F-Log2 C Data Sheet Ver.1.0, 2024-11-21, sections 2-3 and 3:
 * https://dl.fujifilm-x.com/technical-data/F-Log2C_DataSheet_E_Ver.1.0.pdf; F-Log2: F-Log2 Data Sheet Ver.1.1,
 * https://dl.fujifilm-x.com/technical-data/F-Log2_DataSheet_E_Ver.1.1.pdf).
 */
const FLOG2 = { a: 5.555556, b: 0.064829, c: 0.245281, d: 0.384316, e: 8.799461, f: 0.092864, cut: 0.000889 }
/** Linear Rec. 709 (sRGB) to linear F-Gamut C and to linear F-Gamut (Rec. 2020), by rows, both with white D65: from the data sheets' primaries. */
const TO_GAMUT: Record<LogCurve, number[]> = {
  'F-Log2C': [
    0.5170690241, 0.4129346756, 0.0699963002, 0.0886171617, 0.8092631497, 0.1021196886, 0.0177500401, 0.1094476209,
    0.8728023391,
  ],
  'F-Log2': [
    0.6274038959, 0.3292830384, 0.0433130657, 0.0690972894, 0.9195403951, 0.0113623156, 0.0163914389, 0.0880133079,
    0.8955952532,
  ],
}
/** Points per side of the converted LUT. */
const CONVERTED_SIZE = 33

/** The log curve that the file name names, or null. */
export function logCurveOf(name: string): LogCurve | null {
  if (/f[\s_-]?log[\s_-]?2[\s_-]?c/i.test(name)) return 'F-Log2C'
  if (/f[\s_-]?log[\s_-]?2(?![\s_-]?c)/i.test(name)) return 'F-Log2'
  return null
}

function flog2(x: number): number {
  const { a, b, c, d, e, f, cut } = FLOG2
  return x >= cut ? c * Math.log10(a * x + b) + d : e * x + f
}

/**
 * The scene's light (0.18 is middle gray) at 33 even steps of Natural's gray, black to white: the gray patches of
 * data/films/lut-model.json. Natural darkens shadows more than the sRGB curve does.
 */
export const NATURAL_LIGHT = [
  0.0, 0.008, 0.0163, 0.0244, 0.0342, 0.0443, 0.0558, 0.0681, 0.0801, 0.0917, 0.1059, 0.1191, 0.1324, 0.1473, 0.1626,
  0.18, 0.199, 0.2218, 0.2434, 0.2721, 0.2999, 0.3304, 0.3635, 0.4028, 0.4444, 0.4914, 0.5642, 0.6629, 0.8258, 1.0314,
  1.3462, 1.8375, 2.2886,
]

/** The scene's light that Natural shows as the value v, 0 to 1. */
export function sceneLight(v: number): number {
  const p = v * (NATURAL_LIGHT.length - 1)
  const i = Math.min(Math.floor(p), NATURAL_LIGHT.length - 2)
  return (NATURAL_LIGHT[i] ?? 0) * (1 - (p - i)) + (NATURAL_LIGHT[i + 1] ?? 0) * (p - i)
}

/**
 * Whether a LUT made for log footage has the shape of an F-Log2 LUT: the curve's middle gray comes out as a middle
 * gray (0.3 to 0.65), and its black stays dark.
 */
export function fitsFlog2(cube: Cube): boolean {
  const gray = grayOut(cube, flog2(0.18))
  return gray > 0.3 && gray < 0.65 && grayOut(cube, flog2(0)) < 0.1
}

/**
 * The LUT for Natural's sRGB pictures that a LUT for `curve` footage gives: each colour is taken back to the scene's
 * light, to the curve's primaries and through the curve, then through the LUT. A log LUT brings its own contrast, so
 * Natural's contrast must come off first, or shadows get both. Returns the text of a .cube file.
 */
export function toSrgbInput(cube: Cube, curve: LogCurve): string {
  const m = TO_GAMUT[curve]
  const rows: string[] = [`TITLE "${cube.title || 'LUT'} for sRGB"`, `LUT_3D_SIZE ${String(CONVERTED_SIZE)}`]
  const n = CONVERTED_SIZE - 1
  for (let b = 0; b <= n; b++)
    for (let g = 0; g <= n; g++)
      for (let r = 0; r <= n; r++) {
        const lin = [sceneLight(r / n), sceneLight(g / n), sceneLight(b / n)]
        const enc = [0, 1, 2].map((i) =>
          flog2(
            Math.max(
              (m[3 * i] ?? 0) * (lin[0] ?? 0) +
                (m[3 * i + 1] ?? 0) * (lin[1] ?? 0) +
                (m[3 * i + 2] ?? 0) * (lin[2] ?? 0),
              0,
            ),
          ),
        )
        rows.push(
          applyCube(cube, enc[0] ?? 0, enc[1] ?? 0, enc[2] ?? 0)
            .map((v) => v.toFixed(6))
            .join(' '),
        )
      }
  return rows.join('\n') + '\n'
}

/**
 * Read a LUT for the fit. A LUT for F-Log2 or F-Log2C footage (by its name and shape) is converted to sRGB input;
 * `text` is the converted .cube text and `converted` names its curve, both null when it is not converted.
 */
export function readTable(name: string, cube: Cube): { cube: Cube; text: string | null; converted: LogCurve | null } {
  const curve = logCurveOf(name)
  if (!curve || forFinishedPictures(cube) || !fitsFlog2(cube)) return { cube, text: null, converted: null }
  const converted = toSrgbInput(cube, curve)
  return { cube: parseCube(converted), text: converted, converted: curve }
}

/** Read a .cube file for the fit (readTable); `text` is the converted text, if converted. Throws as parseCube does. */
export function readLut(name: string, text: string): { cube: Cube; text: string; converted: LogCurve | null } {
  const read = readTable(name, parseCube(text))
  return { ...read, text: read.text ?? text }
}

/** The film simulations of github.com/abpy/FujifilmCameraProfiles that also have a file for finished pictures. */
const FUJI_CONVERSIONS: Record<string, string> = {
  'bleach bypass': 'Provia to Bleach Bypass sRGB.cube',
  'classic neg': 'Provia to Classic Neg sRGB.cube',
  'nostalgic neg': 'Provia to Nostalgic Neg sRGB.cube',
}

/**
 * What to tell the reader about a LUT before it is fitted, or null. `stop`: the fit would be wrong, so there is none;
 * only a file known by its name or header stops, because the grays alone cannot prove a LUT for log footage
 * (`finished` is forFinishedPictures; `converted`, the curve of a log LUT that toSrgbInput converted; `linear`, madeForLinear). The fit reads every LUT as sRGB. A Display P3 file, known by its name only,
 * then differs by a ΔE of 0.3 to 0.7 on average (measured on six such files), so it is fitted with a note.
 */
export function cubeAdvice(
  name: string,
  finished: boolean,
  converted: LogCurve | null = null,
  linear = false,
): { text: string; stop: boolean } | null {
  const fuji = /^(.+)_(sRGB|DisplayP3)\.(cube|png)$/i.exec(name)
  const conversion = FUJI_CONVERSIONS[fuji?.[1]?.toLowerCase() ?? '']
  if (linear)
    return {
      stop: true,
      text:
        `${name} is made for pictures with a linear tone curve (FujifilmCameraProfiles), not for finished pictures, so the result would be wrong.` +
        (conversion ? ` Choose ${conversion} from the folder "provia conversion luts" instead.` : ''),
    }
  if (converted && finished)
    return { stop: false, text: `${name} is made for ${converted} footage, so it is converted for sRGB pictures.` }
  if (!finished)
    return {
      stop: false,
      text: `${name} may be made for log footage. If it is, the result will be wrong. Choose the sRGB file if there is one.`,
    }
  if (/display\s?p3|\bp3\b/i.test(name.replace(/[_-]/g, ' ')))
    return {
      stop: false,
      text: `${name} is made for Display P3 screens. Its colors come out slightly different here. Choose the sRGB file if there is one.`,
    }
  return null
}

/** What to tell the reader about a .png file that is not a HaldCLUT picture. */
export function haldProblem(name: string): string {
  return `${name} is not a HaldCLUT. Choose a HaldCLUT .png file (a square picture, such as 512 or 1728 pixels wide) or a .cube file.`
}

/** What to tell the reader about a file that parseCube refused with `reason`. */
export function cubeProblem(name: string, text: string, reason: string): string {
  if (/^\s*</.test(text)) return `${name} is a web page. Download the .cube file itself.`
  // a picture or another file can fail at an earlier line, so the text is checked, not the reason
  if (!/^\s*LUT_[13]D_SIZE\s/m.test(text)) return `${name} is not a .cube LUT. Choose a file that ends in .cube.`
  if (reason.includes('_SIZE must be')) return `${name} has a table size that this tool cannot read.`
  return `${name} is damaged. Download it again.`
}
