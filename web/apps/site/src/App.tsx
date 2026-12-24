import docs from 'virtual:docs'
import { lazy, Suspense, useDeferredValue, useEffect, useState } from 'react'
import { Layout } from './Layout'
import { LoadFailed, Loading } from './Loading'
import { Docs } from './pages/Docs'
import { Features } from './pages/Features'
import { Films } from './pages/Films'
import { Home } from './pages/Home'
import { loadInstall } from './preload'
import { pageOf, usePath, type Page } from './router'

// The camera drawings make Install the heaviest page, so it is a file of its own.
const Install = lazy(() =>
  loadInstall().then(
    (module) => ({ default: module.Install }),
    () => ({ default: LoadFailed }),
  ),
)

const PAGES: Record<Page, { title: string; view: React.ComponentType<{ path: string }> }> = {
  home: { title: 'EPM2Mod: firmware for the Olympus PEN E-PM2', view: Home },
  features: { title: 'Features · EPM2Mod', view: Features },
  films: { title: 'Film Simulations · EPM2Mod', view: Films },
  install: { title: 'Install · EPM2Mod', view: Install },
  docs: { title: 'Docs · EPM2Mod', view: Docs },
}

const LATE = 400 // ms: how long the old page stays while the next one loads, before the loading animation
const IDLE = 1000 // ms after the first page, when the Install page downloads

/** True once `pending` has lasted `LATE` ms. */
function useLate(pending: boolean): boolean {
  const [late, setLate] = useState(false)
  useEffect(() => {
    if (!pending) return
    const timer = window.setTimeout(() => {
      setLate(true)
    }, LATE)
    return () => {
      window.clearTimeout(timer)
      setLate(false)
    }
  }, [pending])
  return late
}

/** Beside a page, so it runs when that page is shown: sets the title, then goes to the top or to the #anchor. */
function Arrive({ path, title }: { path: string; title: string }) {
  useEffect(() => {
    document.title = title
    let anchor = window.location.hash.slice(1)
    try {
      anchor = decodeURIComponent(anchor)
    } catch {
      // A malformed escape has no matching anchor. Show the top of the page.
      anchor = ''
    }
    const target = anchor && document.getElementById(anchor)
    if (target) target.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [path, title])
  return null
}

export default function App() {
  const current = usePath()
  const path = useDeferredValue(current) // the page shown: the old one until the next is ready
  const late = useLate(path !== current)
  const { title, view: View } = PAGES[pageOf(path)]
  const doc = docs.find((d) => path === `docs/${d.path}`)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      loadInstall().catch(() => undefined)
    }, IDLE)
    return () => {
      window.clearTimeout(timer)
    }
  }, [])

  return (
    <Layout page={pageOf(current)}>
      {late && <Loading />}
      <div hidden={late}>
        <Suspense fallback={<Loading />}>
          <View path={path} />
          <Arrive path={path} title={doc ? `${doc.title} · EPM2Mod` : title} />
        </Suspense>
      </div>
    </Layout>
  )
}
