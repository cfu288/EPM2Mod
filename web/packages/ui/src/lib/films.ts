import data from '../../../../../data/films/film-records.json'
import { decodeBase64 } from './lookfile'

/** A fitted film the look file can hold (data/films/film-records.json in the repository, made from data/films/catalogue.json). */
export interface Film {
  id: string
  /** The name the camera shows, at most 16 characters. */
  name: string
  film: string
  /** What kind of film it is, in a few words, for example "Slide". */
  kind: string
  /** How the film was simulated; for a film with its own license, its source (FilmLicense shows it). */
  medium: string
  note: string
  /** The license of a film whose source has its own terms, for example "CC BY-NC-SA 4.0"; empty when the general credit (FilmCredit) covers it. */
  license: string
  /** The 1,708-byte look record of each revision, oldest first, for slot 0 under `name`, base64. */
  records: readonly string[]
  /** Made from the reader's own LUT (lib/customLooks.ts), not from the catalogue. */
  custom?: boolean
}

/** An art-filter entry of the camera: ART 1 to 12. */
export interface Slot {
  art: number
  /** The entry's Olympus art filter: what the entry keeps when the look file names no film for it. */
  entry: string
}

export const films: readonly Film[] = data.films
export const slots: readonly Slot[] = data.slots

/** What a record needs from the firmware (lib/firmware.ts): level 2 when it uses Natural's color table. */
const levelOf = (record: Uint8Array) => (record[161] ? 2 : 1)

/** The newest record of a film that a firmware of `level` reads, or undefined when it reads none. */
export const recordFor = (film: Film, level: number): Uint8Array | undefined =>
  film.records
    .map(decodeBase64)
    .filter((record) => levelOf(record) <= level)
    .at(-1)

const byId = new Map(films.map((film) => [film.id, film]))

/** Add a film that is not in the catalogue (a custom look), so the ART-menu editor and the look pack can hold it. */
export function registerFilm(film: Film) {
  byId.set(film.id, film)
}

/** The film of an id; throws for an unknown id (the data is generated, so this is a programming error). */
export function filmById(id: string): Film {
  const film = byId.get(id)
  if (!film) throw new Error(`no film '${id}'`)
  return film
}
