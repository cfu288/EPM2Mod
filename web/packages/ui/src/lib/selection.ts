import { filmById, recordFor } from './films'
import { packLooks } from './lookfile'

/** One of the twelve ART slots in order: a film, or none (the slot keeps its Olympus art filter). */
export interface SlotItem {
  /** Stable key for drag and drop: the film's id, or a key of its own for a slot without a film. */
  key: string
  filmId: string | null
}

export const SLOT_COUNT = 12

let emptyCount = 0
function emptySlot(): SlotItem {
  emptyCount += 1
  return { key: `empty-${String(emptyCount)}`, filmId: null }
}

/** The twelve slots of a list of film ids, with `olympus` for a slot without a film. */
export const slotsOf = (choices: readonly string[]): SlotItem[] =>
  choices.map((id, i) => (id === 'olympus' ? emptySlot() : { key: `${id}-${String(i)}`, filmId: id }))

/** Move the slot at `from` to `to`; the slots between shift by one. */
export function moveSlot(items: readonly SlotItem[], from: number, to: number): SlotItem[] {
  const next = [...items]
  const [moved] = next.splice(from, 1)
  if (!moved) return next
  next.splice(to, 0, moved)
  return next
}

/** Take the film out of the slot at `index`. */
export function removeFilm(items: readonly SlotItem[], index: number): SlotItem[] {
  return items.map((item, i) => (i === index ? emptySlot() : item))
}

/** The twelve slots with no film: each keeps its Olympus art filter. */
export function olympusSlots(): SlotItem[] {
  return Array.from({ length: SLOT_COUNT }, emptySlot)
}

/** The films of `all` that are in no slot, in the order of `all`. */
export function unusedFilms<F extends { id: string }>(items: readonly SlotItem[], all: readonly F[]): F[] {
  return all.filter((film) => !items.some((item) => item.filmId === film.id))
}

/** The first empty slot, or -1. */
export function firstEmpty(items: readonly SlotItem[]): number {
  return items.findIndex((item) => item.filmId === null)
}

/** Put a film into the slot at `index` (a film is in at most one slot). */
export function addFilm(items: readonly SlotItem[], index: number, filmId: string): SlotItem[] {
  if (items.some((item) => item.filmId === filmId)) return [...items]
  return items.map((item, i) => (i === index ? { key: filmId, filmId } : item))
}

/** The look file of the filled slots for a firmware of `level`: slot i holds ART i + 1. */
export function lookFile(items: readonly SlotItem[], level: number): Uint8Array {
  return packLooks(
    items.flatMap((item, index) => {
      if (!item.filmId) return []
      const film = filmById(item.filmId)
      const record = recordFor(film, level)
      if (!record) throw new Error(`${film.name} does not work with this firmware`)
      return [{ record, art: index + 1, name: film.name }]
    }),
  )
}

/**
 * The choice of each slot, for example `ART2=velvia`, or `ART6=olympus` for a slot without a film (`epm2mod install
 * --film`, `epm2mod films set --film`, `epm2mod serve`). Every slot is named, so twelve slots without a film still
 * make a look pack: the one that puts the Olympus art filters back.
 */
export function choicesOf(items: readonly SlotItem[]): string[] {
  return items.map((item, index) => `ART${String(index + 1)}=${item.filmId ?? 'olympus'}`)
}
