import type { SlotItem } from './selection'

/** The default film simulations, ART 1 to 12: the installer page sends them as 12 choices, and the site fills a look pack with them. */
export const PRESET: readonly string[] = [
  'portra-400',
  'gold-200',
  'superia-400',
  'superia-reala',
  'natura-1600',
  'kodachrome',
  'ektachrome',
  'velvia-50',
  'vision3-500t',
  'fp-100c',
  'tri-x',
  'double-x',
]

/** The rows of the ART-menu editor with the default film simulations. */
export function presetSlots(): SlotItem[] {
  return PRESET.map((filmId) => ({ key: filmId, filmId }))
}
