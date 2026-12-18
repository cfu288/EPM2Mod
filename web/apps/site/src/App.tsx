import { lazy, Suspense, useEffect } from 'react'
import { Layout } from './Layout'
import { Features } from './pages/Features'
import { Films } from './pages/Films'
import { Home } from './pages/Home'
// loaded when opened: the camera drawings of Install and the Docs index are most of the page's weight
const Install = lazy(() => import('./pages/Install').then((module) => ({ default: module.Install })))
const Docs = lazy(() => import('./pages/Docs').then((module) => ({ default: module.Docs })))
import { usePage, type Page } from './router'

const PAGES: Record<Page, { title: string; view: React.ComponentType }> = {
  home: { title: 'EPM2Mod: firmware for the Olympus PEN E-PM2', view: Home },
  features: { title: 'Features · EPM2Mod', view: Features },
  films: { title: 'Film Simulations · EPM2Mod', view: Films },
  install: { title: 'Install · EPM2Mod', view: Install },
  docs: { title: 'Docs · EPM2Mod', view: Docs },
}

export default function App() {
  const page = usePage()
  const { title, view: View } = PAGES[page]

  // a new page starts at the top, or at its #anchor
  useEffect(() => {
    document.title = title
    const target = window.location.hash && document.getElementById(window.location.hash.slice(1))
    if (target) target.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [page, title])

  return (
    <Layout page={page}>
      <Suspense fallback={<p className="text-muted px-4 py-10">Loading…</p>}>
        <View />
      </Suspense>
    </Layout>
  )
}
