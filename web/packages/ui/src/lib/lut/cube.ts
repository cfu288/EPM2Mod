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

/** The file name as a first name on the camera: cut at the end of a word when it is too long. */
export function defaultName(fileName: string): string {
  const base = fileName.replace(/\.cube$/i, '').replace(/[^\x20-\x7e]/g, '')
  if (base.length <= NAME_BYTES) return base
  const cut = base.slice(0, NAME_BYTES + 1).replace(/[\s_-]+[^\s_-]*$/, '')
  return cut.length <= NAME_BYTES ? cut : base.slice(0, NAME_BYTES) // one long word is cut
}

/** What to tell the reader about a file that parseCube refused with `reason`. */
export function cubeProblem(name: string, text: string, reason: string): string {
  if (/^\s*</.test(text)) return `${name} is a web page. Download the .cube file itself.`
  // a picture or another file can fail at an earlier line, so the text is checked, not the reason
  if (!/^\s*LUT_[13]D_SIZE\s/m.test(text)) return `${name} is not a .cube LUT. Choose a file that ends in .cube.`
  if (reason.includes('_SIZE must be')) return `${name} has a table size that this tool cannot read.`
  return `${name} is damaged. Download it again.`
}
