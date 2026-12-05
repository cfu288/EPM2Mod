import type { Looks } from '../lib/useLooks'
import { slots } from '../lib/films'
import { SLOT_COUNT } from '../lib/selection'
import { FilmLibrary } from './FilmLibrary'
import { SlotList } from './SlotList'

interface Props {
  looks: Looks
  liked?: readonly string[]
}

const count = (n: number, noun: string) => `${String(n)} ${noun}${n === 1 ? '' : 's'}`

/**
 * The two sections that choose the films of the ART menu: the twelve rows in order, and the films to add. The two buttons
 * above the rows set all twelve at once: the rows the editor started with, or no film (the Olympus art filters).
 */
export function MenuEditor({ looks, liked }: Props) {
  const filled = looks.items.filter((item) => item.filmId !== null).length
  return (
    <div className="space-y-14">
      <section aria-labelledby="menu-heading">
        <div className="section-title flex flex-wrap items-baseline justify-between gap-x-4">
          <h2 id="menu-heading">Your camera&apos;s ART menu</h2>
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
        {looks.empty < 0 ? (
          <p className="mt-2 text-sm font-bold">The menu is full. Remove a film simulation (×) to add one.</p>
        ) : (
          <p className="text-ink-soft mt-2 text-sm">
            Add puts a film simulation into ART {looks.empty + 1}, in place of {slots[looks.empty]?.entry}.
          </p>
        )}
        <div className="mt-4">
          <FilmLibrary films={looks.unused} canAdd={looks.empty >= 0} onAdd={looks.add} liked={liked} />
        </div>
      </section>
    </div>
  )
}
