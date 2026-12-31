import { useEffect, useRef, useState } from 'react'
import type { Looks } from '../lib/useLooks'
import { filmById, slots } from '../lib/films'
import { SLOT_COUNT } from '../lib/selection'
import { FilmLibrary } from './FilmLibrary'
import { SlotList } from './SlotList'

interface Props {
  looks: Looks
  liked?: readonly string[]
  /** The id of a film simulation that the reader wants in the menu: the editor asks for its ART entry. */
  place?: string | null
  /** The reader chose the entry of `place`, or gave up. */
  onPlaced?: () => void
}

const count = (n: number, noun: string) => `${String(n)} ${noun}${n === 1 ? '' : 's'}`

/**
 * The two sections that choose the films of the ART menu: the twelve rows in order, and the films to add. The two buttons
 * above the rows set all twelve at once: the rows the editor started with, or no film (the Olympus art filters).
 */
export function MenuEditor({ looks, liked, place = null, onPlaced }: Props) {
  // a film simulation that is already in the menu, or not loaded yet, is not asked about
  const placing = looks.unused.find((film) => film.id === place)
  const [entry, setEntry] = useState('')
  const [placed, setPlaced] = useState<string | null>(null)
  const chooser = useRef<HTMLSelectElement>(null)
  const placingId = placing?.id
  useEffect(() => {
    if (!placingId) return
    chooser.current?.scrollIntoView({ block: 'center' })
    chooser.current?.focus()
  }, [placingId])
  const filled = looks.items.filter((item) => item.filmId !== null).length
  // what Add takes out of its row: the row's film simulation, or the Olympus art filter of an empty row
  const there = looks.items[looks.target]?.filmId
  const replaced = there ? filmById(there).film : slots[looks.target]?.entry
  return (
    <div className="space-y-14">
      <section aria-labelledby="menu-heading">
        <div className="section-title flex flex-wrap items-baseline justify-between gap-x-4">
          <h2 id="menu-heading">The new ART menu</h2>
          <span className="text-muted font-sans text-sm font-normal tracking-normal">
            {count(filled, 'film simulation')} · {count(SLOT_COUNT - filled, 'Olympus art filter')}
          </span>
        </div>
        <p className="text-ink-soft mt-2 text-sm">
          Drag ☰ to reorder. Remove a film simulation (×) to get the Olympus art filter of its row back. Select a row
          to see its name on the camera.
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span id="set-all" className="w-full text-sm sm:w-auto">
            Set all {SLOT_COUNT} to
          </span>
          <button
            aria-describedby="set-all"
            type="button"
            onClick={() => {
              if (window.confirm('Discard your changes and use the default film simulations?')) looks.reset()
            }}
            className="btn px-3"
          >
            Default film simulations
          </button>
          <button
            aria-describedby="set-all"
            type="button"
            disabled={filled === 0}
            onClick={() => {
              if (window.confirm('Remove all film simulations from the menu?')) looks.clear()
            }}
            className="btn px-3"
          >
            Olympus art filters
          </button>
        </div>
        {placing && (
          <div className="border-ink mt-4 space-y-3 border-l-4 pl-4">
            <label htmlFor="place-entry" className="block font-bold">
              Choose the ART entry for {placing.film}. It replaces what the entry holds.
            </label>
            <div className="flex flex-wrap gap-2">
              <select
                id="place-entry"
                ref={chooser}
                value={entry}
                onChange={(event) => {
                  setEntry(event.target.value)
                }}
                className="border-ink max-w-full border bg-white px-3 py-2"
              >
                <option value="">Choose an entry</option>
                {looks.items.map((item, i) => (
                  <option key={item.key} value={i}>
                    ART {i + 1}: {item.filmId ? filmById(item.filmId).film : slots[i]?.entry}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={entry === ''}
                onClick={() => {
                  looks.put(Number(entry), placing)
                  setPlaced(`${placing.film} is in ART ${String(Number(entry) + 1)}. Now download the look pack.`)
                  setEntry('')
                  onPlaced?.()
                }}
                className="btn bg-ink hover:text-ink px-4 text-white hover:bg-white disabled:bg-white disabled:opacity-100"
              >
                Add to entry
              </button>
              <button type="button" onClick={onPlaced} className="btn px-4">
                Cancel
              </button>
            </div>
          </div>
        )}
        {placed && !placing && (
          <p role="status" className="border-ink mt-4 border-l-4 pl-4">
            {placed}
          </p>
        )}
        <div className="mt-4">
          <SlotList
            items={looks.items}
            selected={looks.selected}
            onMove={looks.move}
            onRemove={looks.remove}
            onSelect={looks.select}
            liked={liked}
          />
        </div>
      </section>

      <section aria-labelledby="more-heading">
        <h2 id="more-heading" className="section-title">
          More film simulations
        </h2>
        <p className="text-ink-soft mt-2 text-sm">
          Add puts a film simulation into ART {looks.target + 1}, in place of {replaced}.
          {looks.empty < 0 && ' Select another row of the menu to change the entry.'}
        </p>
        <div className="mt-4">
          <FilmLibrary
            films={looks.unused}
            target={`ART ${String(looks.target + 1)}`}
            onAdd={looks.add}
            liked={liked}
          />
        </div>
      </section>
    </div>
  )
}

/** The rows whose film simulation the selected firmware version cannot use. */
export function HiddenFilms({ looks }: { looks: Looks }) {
  if (looks.hidden.length === 0) return null
  return (
    <p role="status" className="border-ink mt-4 border-l-4 pl-4">
      {looks.hidden.map(({ film }) => film.film).join(', ')} {looks.hidden.length === 1 ? 'does' : 'do'} not work with
      this firmware version. {looks.hidden.map(({ art }) => `ART ${String(art)}`).join(', ')}{' '}
      {looks.hidden.length === 1 ? 'gets its Olympus art filter instead.' : 'get their Olympus art filters instead.'}
    </p>
  )
}
