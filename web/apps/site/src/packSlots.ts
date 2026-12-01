// Only the look pack builder uses this: kept out of likes.ts so that the Films page does not load the look pack code.
import { films, PRESET, SLOT_COUNT, type SlotItem } from '@epm2mod/ui'

/**
 * The 12 ART entries of a look pack: the liked film simulations first, in the order the site lists them, then the
 * defaults that are not liked. A like pushes the last default out; with 12 or more likes, the first 12 liked fill it.
 */
export function packSlots(liked: readonly string[]): SlotItem[] {
  const first = films.map((film) => film.id).filter((id) => liked.includes(id))
  return [...first, ...PRESET.filter((id) => !liked.includes(id))]
    .slice(0, SLOT_COUNT)
    .map((filmId) => ({ key: filmId, filmId }))
}
