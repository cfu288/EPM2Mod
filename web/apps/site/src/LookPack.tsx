import { useMemo } from 'react'
import { ArrowDownTrayIcon } from '@heroicons/react/20/solid'
import {
  CARD_NAME,
  HiddenFilms,
  LOAD_LOOKS_PATH,
  lookFile,
  MenuEditor,
  openCustomLooks,
  released,
  save,
  StripPreview,
  useCustomLooks,
  useLooks,
  type Firmware,
} from '@epm2mod/ui'
import { Link } from './Link'
import { packSlots } from './packSlots'
import { href } from './router'

/** The ART-menu editor of the installer, started from the liked film simulations, with a download of the look pack. */
export function LookPack({
  liked,
  firmware,
  place,
  onPlaced,
}: {
  liked: readonly string[]
  /** The camera's firmware that the pack is for. */
  firmware: Firmware
  /** A saved film simulation that the reader wants in the pack, and what to call when its entry is chosen. */
  place: string | null
  onPlaced: () => void
}) {
  // the custom looks come from the browser's storage only (the LUT section writes them), and follow its changes
  const repo = useMemo(() => openCustomLooks(), [])
  const looks = useLooks(() => packSlots(liked), useCustomLooks(repo), firmware.level)

  return (
    <div className="mt-6 grid gap-x-12 gap-y-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:items-start">
      <div className="space-y-5 lg:sticky lg:top-20">
        <div className="max-w-md">
          <StripPreview art={looks.selected + 1} filmId={looks.items[looks.selected]?.filmId ?? null} />
        </div>
        <HiddenFilms looks={looks} />
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              save(new Blob([lookFile(looks.items, firmware.level) as Uint8Array<ArrayBuffer>]), CARD_NAME) // packLooks makes a new ArrayBuffer
            }}
            className="btn bg-ink hover:text-ink justify-center px-4 py-3 text-base text-white hover:bg-white sm:px-6"
          >
            <ArrowDownTrayIcon aria-hidden="true" className="-ml-1 size-5" />
            Download {CARD_NAME}
          </button>
        </div>
        {looks.items.every((item) => item.filmId === null) && (
          <p className="text-sm font-bold">This look pack puts the 12 Olympus art filters back.</p>
        )}
        <ol className="text-ink-soft list-decimal space-y-1 pl-5 text-sm">
          <li>Copy {CARD_NAME} to the top folder of your SD card.</li>
          <li>On the camera: {LOAD_LOOKS_PATH}. This replaces all 12 entries of the ART menu.</li>
        </ol>
        <p className="text-muted text-sm">
          This look pack is for EPM2Mod {firmware.label}. Load Looks needs EPM2Mod {released[0]?.label} or newer on the
          camera.{' '}
          <Link href={href('install')} className="hover:text-ink underline">
            Install it
          </Link>
          .
        </p>
      </div>
      <div className="min-w-0">
        <MenuEditor looks={looks} liked={liked} place={place} onPlaced={onPlaced} />
      </div>
    </div>
  )
}
