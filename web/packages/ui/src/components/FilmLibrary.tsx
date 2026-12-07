import { PlusIcon } from '@heroicons/react/20/solid'
import type { Film } from '../lib/films'
import { CustomMark } from './CustomMark'
import { FilmLicense } from './FilmCredit'
import { LikedMark } from './LikedMark'

interface Props {
  films: readonly Film[]
  /** The row that Add fills, as the menu names it: "ART 3". */
  target: string
  onAdd: (film: Film) => void
  /** The ids of the films to mark with a heart. */
  liked?: readonly string[]
}

/** The films that are not in the menu, each with an Add button. */
export function FilmLibrary({ films, target, onAdd, liked = [] }: Props) {
  if (films.length === 0) return <p className="text-muted text-sm">Every film simulation is in the menu.</p>
  return (
    <ul className="divide-rule border-rule divide-y border-y">
      {films.map((film) => (
        <li key={film.id} className="flex items-center gap-x-3 py-3 pr-2 pl-2">
          <span className="min-w-0 flex-auto">
            <span className="block truncate">
              {film.film}
              {liked.includes(film.id) && <LikedMark />}
              {film.custom && <CustomMark />}
            </span>
            <span className="text-muted block truncate text-xs">{film.kind}</span>
            <FilmLicense film={film} />
          </span>
          <button
            type="button"
            onClick={() => {
              onAdd(film)
            }}
            aria-label={`Add ${film.film} to ${target}`}
            className="btn py-1.5"
          >
            <PlusIcon aria-hidden="true" className="-ml-1 size-4" />
            Add to {target}
          </button>
        </li>
      ))}
    </ul>
  )
}
