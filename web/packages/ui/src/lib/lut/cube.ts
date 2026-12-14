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
    .replace(/\.cube$/i, '')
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
 * Whether the LUT is made for finished pictures, which is what the fit gives it. A LUT for linear pictures lifts
 * middle gray strongly (0.67 to 0.77 in 22 such files; 0.47 to 0.53 in 14 LUTs for finished pictures). A LUT for log
 * footage makes the darkest tenth black (at most 0.014 in 27 such files; at least 0.028 in the 14).
 * shortcut: a LUT for finished pictures that crushes the darkest tenth or brightens by a stop is refused too; offer a
 * way past the refusal when a reader meets one.
 */
export function forFinishedPictures(cube: Cube): boolean {
  return grayOut(cube, 0.5) < 0.6 && grayOut(cube, 0.1) > 0.02
}

/** The film simulations of github.com/abpy/FujifilmCameraProfiles that also have a file for finished pictures. */
const FUJI_CONVERSIONS: Record<string, string> = {
  'bleach bypass': 'Provia to Bleach Bypass sRGB.cube',
  'classic neg': 'Provia to Classic Neg sRGB.cube',
  'nostalgic neg': 'Provia to Nostalgic Neg sRGB.cube',
}

/**
 * What to tell the reader about a LUT before it is fitted, or null. `stop`: the fit would be wrong, so there is none
 * (`finished` is forFinishedPictures). The fit reads every LUT as sRGB. A Display P3 file, known by its name only,
 * then differs by a ΔE of 0.3 to 0.7 on average (measured on six such files), so it is fitted with a note.
 */
export function cubeAdvice(name: string, finished: boolean): { text: string; stop: boolean } | null {
  const fuji = /^(.+)_(sRGB|DisplayP3)\.cube$/i.exec(name)
  const conversion = FUJI_CONVERSIONS[fuji?.[1]?.toLowerCase() ?? '']
  if (!finished)
    return {
      stop: true,
      text:
        `${name} is not made for finished pictures. It expects linear or log input, so the result would be wrong.` +
        (conversion ? ` Choose ${conversion} from the folder "provia conversion luts" instead.` : ''),
    }
  if (/display\s?p3|\bp3\b/i.test(name.replace(/[_-]/g, ' ')))
    return {
      stop: false,
      text: `${name} is made for Display P3 screens. Its colors come out slightly different here. Choose the sRGB file if there is one.`,
    }
  return null
}

/** What to tell the reader about a file that parseCube refused with `reason`. */
export function cubeProblem(name: string, text: string, reason: string): string {
  if (/^\s*</.test(text)) return `${name} is a web page. Download the .cube file itself.`
  // a picture or another file can fail at an earlier line, so the text is checked, not the reason
  if (!/^\s*LUT_[13]D_SIZE\s/m.test(text)) return `${name} is not a .cube LUT. Choose a file that ends in .cube.`
  if (reason.includes('_SIZE must be')) return `${name} has a table size that this tool cannot read.`
  return `${name} is damaged. Download it again.`
}
