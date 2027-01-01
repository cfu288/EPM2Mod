import { useEffect, useMemo, useState } from 'react'
import { TrashIcon } from '@heroicons/react/20/solid'
import {
  lookIdOf,
  LutCreator,
  openCustomLooks,
  storedTables,
  storeTables,
  tablesOfFirmware,
  useCustomLooks,
  type FirmwareTables,
} from '@epm2mod/ui'
import photos from './filmPhotos.json'
import { asset, href } from './router'

type Firmware = FirmwareTables | 'missing' | null

/**
 * The camera's stock tone tables, which the fit needs. They are never published: the reader gives a firmware file
 * once (`give`) and the browser keeps the tables. A developer's site can have them as a local file instead
 * (web/scripts/export_lut_model.py).
 */
function useFirmware(): [Firmware, (file: File) => Promise<'kept' | 'read' | null>] {
  const [tables, setTables] = useState<Firmware>(null)
  useEffect(() => {
    const local = () =>
      fetch(asset('lut/firmware-tables.json'))
        .then(async (response): Promise<Firmware> =>
          response.ok ? ((await response.json()) as FirmwareTables) : 'missing',
        )
        .catch((): Firmware => 'missing')
    void storedTables()
      .then((stored) => stored ?? local())
      .then(setTables)
  }, [])
  const give = async (file: File) => {
    const read = await tablesOfFirmware(file).catch(() => null)
    if (!read) return null
    setTables(read)
    return (await storeTables(read)) ? 'kept' : 'read'
  }
  return [tables, give]
}

const naturalPhotos = (photos as { looks: Record<string, string> }[]).flatMap((scene) =>
  scene.looks.natural ? [asset(scene.looks.natural)] : [],
)

/**
 * Film simulations from the reader's LUTs: make one and save it in the browser's storage, see the saved ones, delete
 * one. It shares nothing with the look pack builder but that storage, which tells the builder when it changes.
 * `onUse`: the reader wants the saved film simulation with this id in the look pack. `level`: what the camera's firmware reads.
 */
export function LutSection({ onUse, level }: { onUse: (filmId: string) => void; level: number }) {
  const repo = useMemo(() => openCustomLooks(), [])
  const saved = useCustomLooks(repo)
  const [firmware, giveFirmware] = useFirmware()
  return (
    <div className="mt-6 space-y-10">
      <LutCreator
        firmware={firmware}
        onFirmwareFile={giveFirmware}
        installHref={href('install')}
        photos={naturalPhotos}
        onSave={repo.save}
        level={level}
      />
      {saved.length > 0 && (
        <section aria-labelledby="saved-heading" className="max-w-2xl">
          <h3 id="saved-heading" className="font-display text-xl font-extrabold tracking-tight">
            Saved film simulations
          </h3>
          <p className="text-ink-soft mt-2">Add one to your look pack to put it on your camera.</p>
          <ul className="divide-rule border-rule mt-3 divide-y border-y">
            {saved.map((film) => (
              <li key={film.id} className="flex items-center gap-x-3 py-3 pr-2 pl-2">
                <span className="min-w-0 flex-auto">
                  <span className="block truncate">{film.film}</span>
                  <span className="text-muted block truncate text-xs">{film.kind}</span>
                </span>
                <button
                  type="button"
                  onClick={() => {
                    onUse(film.id)
                  }}
                  aria-label={`Add ${film.film} to look pack`}
                  className="btn py-1.5"
                >
                  Add to look pack
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (window.confirm(`Delete ${film.film}?`)) void repo.remove(lookIdOf(film))
                  }}
                  aria-label={`Delete ${film.film}`}
                  title="Delete"
                  className="text-muted hover:text-ink focus-visible:outline-ink p-1 focus-visible:outline-2"
                >
                  <TrashIcon aria-hidden="true" className="size-5" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
