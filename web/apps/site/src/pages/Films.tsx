import { lazy, Suspense, useEffect, useState } from 'react'
import { FilmCarousel } from '../FilmCarousel'
import { useLikes } from '../likes'

// each tool loads on its first click: the editor with its drag and drop, the LUT fit with its model and worker
const LookPack = lazy(() => import('../LookPack').then((module) => ({ default: module.LookPack })))
const LutSection = lazy(() => import('../LutSection').then((module) => ({ default: module.LutSection })))

export function Films() {
  const [liked, like] = useLikes()
  const [packOpen, setPackOpen] = useState(false)
  const [lutOpen, setLutOpen] = useState(false)
  // When the reader wants a saved film simulation in the look pack, open the builder and go to that film's Add
  // button. The builder loads late, so look for the button for two seconds; a film already in the menu has none.
  const [wanted, setWanted] = useState<string | null>(null)
  const usePack = (filmId: string) => {
    setPackOpen(true)
    setWanted(filmId)
  }
  useEffect(() => {
    if (wanted === null) return
    let tries = 0
    const timer = setInterval(() => {
      const add = document.getElementById(`add-${wanted}`)
      if (!add && ++tries < 20) return
      clearInterval(timer)
      ;(add ?? document.getElementById('look-pack'))?.scrollIntoView({ block: 'center' })
      add?.focus()
      setWanted(null)
    }, 100)
    return () => {
      clearInterval(timer)
    }
  }, [wanted])
  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8 lg:py-16">
      <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">Film Simulations</h1>

      <div className="mt-10">
        <FilmCarousel liked={liked} onLike={like} />
      </div>

      <section aria-labelledby="look-pack" className="mt-20">
        <h2 id="look-pack" className="section-title">
          Create a Look Pack
        </h2>
        {packOpen ? (
          <Suspense fallback={<p className="text-muted mt-6">Loading…</p>}>
            {/* a like or unlike rebuilds the pack */}
            <LookPack key={liked.join()} liked={liked} />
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
          <Suspense fallback={<p className="text-muted mt-6">Loading…</p>}>
            <LutSection onUse={usePack} />
          </Suspense>
        ) : (
          <div className="mt-6 space-y-5">
            <p className="text-ink-soft max-w-2xl">
              Turn a .cube LUT into a film simulation. It then appears at the end of the film list of your look pack.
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
