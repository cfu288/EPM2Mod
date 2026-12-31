import { lazy, Suspense, useState } from 'react'
import { FIRMWARE_PATH, FirmwareSelect } from '@epm2mod/ui'
import { FilmCarousel } from '../FilmCarousel'
import { useLikes } from '../likes'
import { useVersion } from '../version'
import { Loading } from '../Loading'

// each tool loads on its first click: the editor with its drag and drop, the LUT fit with its model and worker
const LookPack = lazy(() => import('../LookPack').then((module) => ({ default: module.LookPack })))
const LutSection = lazy(() => import('../LutSection').then((module) => ({ default: module.LutSection })))

export function Films() {
  const [liked, like] = useLikes()
  const [firmware, chooseFirmware] = useVersion()
  const [packOpen, setPackOpen] = useState(false)
  const [lutOpen, setLutOpen] = useState(false)
  // When the reader wants a saved film simulation in the look pack, open the builder, which asks for the ART entry.
  const [wanted, setWanted] = useState<string | null>(null)
  const usePack = (filmId: string) => {
    setPackOpen(true)
    setWanted(filmId)
    document.getElementById('look-pack')?.scrollIntoView()
  }
  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8 lg:py-16">
      <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">Film Simulations</h1>

      <div className="mt-8">
        <FirmwareSelect label={firmware.label} onChoose={chooseFirmware}>
          This page shows the film simulations that work with this version. To find your version, go to {FIRMWARE_PATH}{' '}
          on the camera. If the list does not have it, select the closest older one.
        </FirmwareSelect>
      </div>

      <div className="mt-10">
        <FilmCarousel liked={liked} onLike={like} level={firmware.level} />
      </div>

      <section aria-labelledby="look-pack" className="mt-20">
        <h2 id="look-pack" className="section-title">
          Create a look pack
        </h2>
        {packOpen ? (
          <Suspense fallback={<Loading />}>
            {/* a like or unlike rebuilds the pack */}
            <LookPack
              key={liked.join()}
              liked={liked}
              firmware={firmware}
              place={wanted}
              onPlaced={() => {
                setWanted(null)
              }}
            />
          </Suspense>
        ) : (
          <div className="mt-6 space-y-5">
            <p className="text-ink-soft max-w-2xl">
              Choose the film simulations for your camera&apos;s ART menu and download them as a look pack. A look pack
              can also put the Olympus art filters back.
            </p>
            <button
              type="button"
              onClick={() => {
                setPackOpen(true)
              }}
              className="btn bg-ink hover:text-ink justify-center px-6 py-3 text-base text-white hover:bg-white"
            >
              Choose film simulations
            </button>
          </div>
        )}
      </section>

      <section aria-labelledby="lut" className="mt-20">
        <h2 id="lut" className="section-title">
          Create a film simulation from a LUT
        </h2>
        {lutOpen ? (
          <Suspense fallback={<Loading />}>
            <LutSection onUse={usePack} level={firmware.level} />
          </Suspense>
        ) : (
          <div className="mt-6 space-y-5">
            <p className="text-ink-soft max-w-2xl">
              Turn a .cube LUT or a HaldCLUT .png into a film simulation. It then appears under More film simulations
              when you create a look pack.
            </p>
            <button
              type="button"
              onClick={() => {
                setLutOpen(true)
              }}
              className="btn bg-ink hover:text-ink justify-center px-6 py-3 text-base text-white hover:bg-white"
            >
              Create from a LUT
            </button>
          </div>
        )}
      </section>
    </div>
  )
}
