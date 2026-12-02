import { useEffect, useState } from 'react'
import { filmOfLook, type CustomLook, type CustomLookRepository } from './customLooks'
import { registerFilm, type Film } from './films'

/** Custom looks as films, registered so that the ART-menu editor and the look pack can hold them. */
function filmsOf(looks: readonly CustomLook[]): Film[] {
  const list = looks.map(filmOfLook)
  list.forEach(registerFilm)
  return list
}

/** The custom looks of the repository as films; read again whenever the repository says it changed. */
export function useCustomLooks(repo: CustomLookRepository): Film[] {
  const [films, setFilms] = useState<Film[]>([])
  useEffect(() => {
    let live = true
    const read = () => {
      void repo.list().then((looks) => {
        if (live) setFilms(filmsOf(looks))
      })
    }
    read()
    const stop = repo.subscribe(read)
    return () => {
      live = false
      stop()
    }
  }, [repo])
  return films
}

/** The id in the repository of a custom look's film. */
export const lookIdOf = (film: Film) => film.id.replace(/^custom-/, '')
