import docs from 'virtual:docs'
import { sitePath } from './router'

/** The Install page's file. The browser downloads it once, however often this is called. */
export const loadInstall = () => import('./pages/Install')

const guides = new Map<string, Promise<string | null>>()

/** The HTML of the guide at `path` under docs/, or null when its file did not load. One promise for each guide. */
export function loadGuide(path: string): Promise<string | null> {
  const known = guides.get(path)
  if (known) return known
  const doc = docs.find((d) => d.path === path)
  const html = doc
    ? doc.load().then(
        (module) => module.default,
        () => null,
      )
    : Promise.resolve(null)
  guides.set(path, html)
  return html
}

/** Download the page behind a link before its click. */
export function preload(url: string) {
  const path = sitePath(new URL(url, window.location.href).pathname)
  if (path === 'install') loadInstall().catch(() => undefined)
  else if (path.startsWith('docs/')) void loadGuide(path.slice('docs/'.length))
}
