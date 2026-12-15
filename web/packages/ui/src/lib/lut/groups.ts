// The fit's score: the grade (from natural colours) and ΔE2000 per colour group. One module for the page and for
// experiments/2026-12-01-lut-camera-test/scripts/compare_lut_fit.py (through web/scripts/lut_fit.mjs), so both implementations are scored the same way.

/** Patch kinds of the test RAW (read_mock.py): the ones a photographer's colours stand for. */
export const KIND = { grayRamp: 2, nearNeutral: 3, natural: 5, grays: 6, colorChecker: 7, skin: 8, holdOut: 9 }
const TEST_KINDS = new Set(Object.values(KIND))

export type Grade = 'close' | 'approximate' | 'poor'

export interface GroupScore {
  id: string
  label: string
  /** How many patches. */
  n: number
  mean: number
  p95: number
}

export interface Score {
  grade: Grade
  /** Natural colours: the grade's numbers. */
  natural: { mean: number; p95: number }
  /** All test colours, then each group. */
  groups: GroupScore[]
}

/** np.percentile with linear interpolation. */
export function percentile(values: number[], q: number): number {
  if (!values.length) return NaN
  const s = [...values].sort((a, b) => a - b)
  const p = (q / 100) * (s.length - 1)
  const i = Math.floor(p)
  return (s[i] ?? 0) + (p - i) * ((s[Math.min(i + 1, s.length - 1)] ?? 0) - (s[i] ?? 0))
}

/** The grade from natural colours (thresholds of the feasibility study): mean < 1.5 and p95 < 3 close, < 3 and < 6 approximate. */
export function gradeOf(mean: number, p95: number): Grade {
  if (mean < 1.5 && p95 < 3) return 'close'
  if (mean < 3 && p95 < 6) return 'approximate'
  return 'poor'
}

interface Group {
  id: string
  label: string
  /** Kind, target chroma, target hue (degrees, 0 to 360) and target lightness (L*) of a patch. */
  has: (kind: number, chroma: number, hue: number, lightness: number) => boolean
  /** A hue group's range of target hues (degrees, from, to; it may wrap past 360). */
  hues?: readonly [number, number]
}

/** The lightness (L*) above which a target colour counts as a highlight. */
export const HIGHLIGHT_L = 85

const hueIn = (h: number, from: number, to: number) => (from < to ? h >= from && h < to : h >= from || h < to)
const coloured = (c: number) => c >= 10
const hueGroup = (id: string, label: string, from: number, to: number): Group => ({
  id,
  label,
  hues: [from, to],
  has: (_k, c, h) => coloured(c) && hueIn(h, from, to),
})

/** How far a hue is from the middle of a hue group's range, in degrees (0 to 180). */
export function hueDistance(id: string, hue: number): number {
  const range = GROUPS.find((g) => g.id === id)?.hues
  if (!range) return 0
  const [from, to] = range
  const centre = (from + ((to - from + 360) % 360) / 2) % 360
  const d = Math.abs(hue - centre) % 360
  return d > 180 ? 360 - d : d
}

/** The colour groups, by the target's chroma and hue (CIELAB). A patch can be in several. */
export const GROUPS: readonly Group[] = [
  { id: 'all', label: 'All colors', has: () => true },
  { id: 'skin', label: 'Skin tones', has: (k) => k === KIND.skin },
  { id: 'neutrals', label: 'Neutrals and grays', has: (_k, c) => c < 5 },
  hueGroup('reds', 'Reds', 345, 40),
  hueGroup('oranges', 'Oranges and yellows', 40, 105),
  hueGroup('greens', 'Greens', 105, 175),
  hueGroup('blues', 'Cyans and blues', 175, 290),
  hueGroup('magentas', 'Magentas and purples', 290, 345),
  { id: 'muted', label: 'Muted colors', has: (_k, c) => c >= 5 && c < 30 },
  { id: 'saturated', label: 'Saturated colors', has: (_k, c) => c >= 30 },
  { id: 'highlights', label: 'Highlights', has: (_k, _c, _h, l) => l > HIGHLIGHT_L },
]

/**
 * Score per-patch ΔE2000 against the target. `targetLab`: L, a, b per patch; `kind`: the patch kinds; `de`: ΔE per
 * patch (NaN for a patch without a target). Groups use the test kinds (not the gamut-edge or coverage patches).
 */
export function score(targetLab: ArrayLike<number>, kind: ArrayLike<number>, de: ArrayLike<number>): Score {
  const natural: number[] = []
  const buckets = GROUPS.map(() => [] as number[])
  for (let i = 0; i < kind.length; i++) {
    const d = de[i] ?? NaN
    const k = kind[i] ?? -1
    if (!Number.isFinite(d) || !TEST_KINDS.has(k)) continue
    if (k === KIND.natural) natural.push(d)
    const a = targetLab[3 * i + 1] ?? 0
    const b = targetLab[3 * i + 2] ?? 0
    const c = Math.hypot(a, b)
    const h = ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360
    GROUPS.forEach((g, j) => {
      if (g.has(k, c, h, targetLab[3 * i] ?? 0)) buckets[j]?.push(d)
    })
  }
  const mean = (v: number[]) => (v.length ? v.reduce((s, x) => s + x, 0) / v.length : NaN)
  const nat = { mean: mean(natural), p95: percentile(natural, 95) }
  return {
    grade: gradeOf(nat.mean, nat.p95),
    natural: nat,
    groups: GROUPS.map((g, j) => {
      const v = buckets[j] ?? []
      return { id: g.id, label: g.label, n: v.length, mean: mean(v), p95: percentile(v, 95) }
    }).filter((g) => g.n > 0),
  }
}

/** What a colour difference looks like to the photographer, by ΔE2000: below 1, 1 to 3, 3 to 5, 5 and up. */
export type Band = 'same' | 'slight' | 'noticeable' | 'clear'

/** The ΔE2000 at which each band after the first starts. */
export const BAND_EDGES = [1, 3, 5] as const
export const BANDS: readonly Band[] = ['same', 'slight', 'noticeable', 'clear']

export function bandOf(de: number): Band {
  return BANDS[BAND_EDGES.filter((edge) => de >= edge).length] ?? 'clear'
}

/** The colour groups the result shows as rows, by hue or kind; the cross-cutting ones stay in the numbers table. */
export const ROW_GROUPS = ['skin', 'neutrals', 'reds', 'oranges', 'greens', 'blues', 'magentas'] as const

/** The test patches of a group: indices of `kind` whose target Lab (`lab`) the group holds. */
export function membersOf(id: string, kind: ArrayLike<number>, lab: ArrayLike<number>): number[] {
  const group = GROUPS.find((g) => g.id === id)
  if (!group) return []
  const out: number[] = []
  for (let i = 0; i < kind.length; i++) {
    const k = kind[i] ?? -1
    if (!TEST_KINDS.has(k)) continue
    const a = lab[3 * i + 1] ?? 0
    const b = lab[3 * i + 2] ?? 0
    if (group.has(k, Math.hypot(a, b), ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360, lab[3 * i] ?? 0)) out.push(i)
  }
  return out
}
