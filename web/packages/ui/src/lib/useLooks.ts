import { useState } from 'react'
import { films, type Film } from './films'
import { addFilm, firstEmpty, moveSlot, olympusSlots, removeFilm, unusedFilms, type SlotItem } from './selection'

/** The films chosen for ART 1 to 12 and the selected row: the state of the ART-menu editor. */
export interface Looks {
  items: SlotItem[]
  /** The selected row, 0 to 11: the one the preview shows. */
  selected: number
  select: (index: number) => void
  move: (from: number, to: number) => void
  remove: (index: number) => void
  /** Put a film into the row `index`, in place of what the row holds. */
  put: (index: number, film: Film) => void
  /** Put a film into the row `target`. */
  add: (film: Film) => void
  /** Go back to the rows the editor started with. */
  reset: () => void
  /** Take the film out of every row: all twelve keep their Olympus art filter. */
  clear: () => void
  /** The selected row if it is empty, else the first empty row, or -1 when every row has a film. */
  empty: number
  /** The row that Add fills: `empty`, or the selected row, whose film Add replaces, when no row is empty. */
  target: number
  /** The films that are in no row: the catalogue's, then the custom looks. */
  unused: readonly Film[]
}

/**
 * The state of the ART-menu editor; it starts with the rows that `initial` returns (the app's own choice). `custom`:
 * the reader's custom looks, offered after the catalogue.
 */
export function useLooks(initial: () => SlotItem[], custom: readonly Film[] = []): Looks {
  const [rows, setItems] = useState<SlotItem[]>(initial)
  // a row whose custom look was deleted (in this tab or another) is empty
  const known = new Set([...films, ...custom].map((film) => film.id))
  const items = rows.map((item) =>
    item.filmId === null || known.has(item.filmId) ? item : { key: item.key, filmId: null },
  )
  const [selected, setSelected] = useState(0)
  const empty = items[selected]?.filmId === null ? selected : firstEmpty(items)
  const target = empty < 0 ? selected : empty
  return {
    items,
    selected,
    select: setSelected,
    move: (from, to) => {
      setItems(() => moveSlot(items, from, to))
      setSelected(to)
    },
    remove: (index) => {
      setItems(() => removeFilm(items, index))
      setSelected(index)
    },
    put: (index, film) => {
      setItems(() => addFilm(items, index, film.id))
      setSelected(index)
    },
    add: (film) => {
      setItems(() => addFilm(items, target, film.id))
      setSelected(target)
    },
    reset: () => {
      setItems(initial())
      setSelected(0)
    },
    clear: () => {
      setItems(olympusSlots())
      setSelected(0)
    },
    empty,
    target,
    unused: unusedFilms(items, [...films, ...custom]),
  }
}
