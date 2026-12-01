// The fit's score: the grade (from natural colours) and ΔE2000 per colour group. One module for the page and for
// web/scripts/compare_lut_fit.py (through web/scripts/lut_fit.mjs), so both implementations are scored the same way.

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
  /** Kind, target chroma and target hue (degrees, 0 to 360) of a patch. */
  has: (kind: number, chroma: number, hue: number) => boolean
}

const hueIn = (h: number, from: number, to: number) => (from < to ? h >= from && h < to : h >= from || h < to)
const coloured = (c: number) => c >= 10

/** The colour groups, by the target's chroma and hue (CIELAB). A patch can be in several. */
export const GROUPS: readonly Group[] = [
  { id: 'all', label: 'All test colors', has: () => true },
  { id: 'skin', label: 'Skin tones', has: (k) => k === KIND.skin },
  { id: 'neutrals', label: 'Neutrals and grays', has: (_k, c) => c < 5 },
  { id: 'reds', label: 'Reds', has: (_k, c, h) => coloured(c) && hueIn(h, 345, 40) },
  { id: 'oranges', label: 'Oranges and yellows', has: (_k, c, h) => coloured(c) && hueIn(h, 40, 105) },
  { id: 'greens', label: 'Greens', has: (_k, c, h) => coloured(c) && hueIn(h, 105, 175) },
  { id: 'blues', label: 'Cyans and blues', has: (_k, c, h) => coloured(c) && hueIn(h, 175, 290) },
  { id: 'magentas', label: 'Magentas and purples', has: (_k, c, h) => coloured(c) && hueIn(h, 290, 345) },
  { id: 'muted', label: 'Muted colors', has: (_k, c) => c >= 5 && c < 30 },
  { id: 'saturated', label: 'Saturated colors', has: (_k, c) => c >= 30 },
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
      if (g.has(k, c, h)) buckets[j]?.push(d)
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

/** One plain line per group that misses (mean ΔE 3 or more): "Reds are off by about 6." */
export function misses(s: Score): string[] {
  return s.groups
    .filter((g) => g.id !== 'all' && g.mean >= 3)
    .sort((a, b) => b.mean - a.mean)
    .map((g) => `${g.label} are off by about ${String(Math.round(g.mean))}.`)
}
