import { useState } from 'react'
import { films, recordFor, type Film } from './films'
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
  /** Put other rows in; `reset` still gives the first ones. */
  start: (rows: SlotItem[]) => void
  /** Take the film out of every row: all twelve keep their Olympus art filter. */
  clear: () => void
  /** The selected row if it is empty, else the first empty row, or -1 when every row has a film. */
  empty: number
  /** The row that Add fills: `empty`, or the selected row, whose film Add replaces, when no row is empty. */
  target: number
  /** The films that are in no row: the catalogue's, then the custom looks. */
  unused: readonly Film[]
  /** The rows whose film does not work with the firmware: they keep it, and show their Olympus art filter. */
  hidden: { art: number; film: Film }[]
}

/**
 * The state of the ART-menu editor; it starts with the rows that `initial` returns (the app's own choice). `custom`:
 * the reader's custom looks, offered after the catalogue. `level`: what the camera's firmware reads (lib/firmware.ts).
 */
export function useLooks(initial: () => SlotItem[], custom: readonly Film[], level: number): Looks {
  const [rows, setItems] = useState<SlotItem[]>(initial)
  const all = [...films, ...custom]
  const works = all.filter((film) => recordFor(film, level))
  const usable = new Set(works.map((film) => film.id))
  // a row is empty when its custom look was deleted (in this tab or another) or its film does not work with the firmware;
  // the row still knows the film, so another firmware brings it back
  const items = rows.map((item) =>
    item.filmId === null || usable.has(item.filmId) ? item : { key: item.key, filmId: null },
  )
  const [selected, setSelected] = useState(0)
  const empty = items[selected]?.filmId === null ? selected : firstEmpty(items)
  const target = empty < 0 ? selected : empty
  return {
    items,
    selected,
    select: setSelected,
    move: (from, to) => {
      setItems(() => moveSlot(rows, from, to))
      setSelected(to)
    },
    remove: (index) => {
      setItems(() => removeFilm(rows, index))
      setSelected(index)
    },
    put: (index, film) => {
      setItems(() => addFilm(rows, index, film.id))
      setSelected(index)
    },
    add: (film) => {
      setItems(() => addFilm(rows, target, film.id))
      setSelected(target)
    },
    reset: () => {
      setItems(initial())
      setSelected(0)
    },
    start: (next) => {
      setItems(next)
      setSelected(0)
    },
    clear: () => {
      setItems(olympusSlots())
      setSelected(0)
    },
    empty,
    target,
    unused: unusedFilms(items, works),
    hidden: rows.flatMap((item, index) => {
      const film = usable.has(item.filmId ?? '') ? undefined : all.find((f) => f.id === item.filmId)
      return film ? [{ art: index + 1, film }] : []
    }),
  }
}
