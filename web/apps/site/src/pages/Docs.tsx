import { use, useEffect, useRef } from 'react'
import docs from 'virtual:docs'
import { Link } from '../Link'
import { LoadFailed } from '../Loading'
import { loadGuide, preload } from '../preload'
import { href, navigate } from '../router'
import '../docs.css'

const SECTIONS = [
  { id: 'user', name: 'User guides' },
  { id: 'developer', name: 'Developer' },
] as const

/** The Docs section: the list of the repository's guides and references, or one of them at docs/<folder>/<name>. */
export function Docs({ path }: { path: string }) {
  const guide = path.replace(/^docs\/?/, '')
  return guide ? <DocPage path={guide} /> : <DocList />
}

function DocList() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8 lg:py-16">
      <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">Docs</h1>
      {SECTIONS.map((section) => (
        <section key={section.id} aria-labelledby={`${section.id}-heading`} className="mt-16">
          <h2 id={`${section.id}-heading`} className="section-title">
            {section.name}
          </h2>
          <ul className="mt-6 gap-x-8 sm:columns-2 lg:columns-3">
            {docs
              .filter((doc) => doc.section === section.id)
              .map((doc) => (
                <li key={doc.path} className="border-rule break-inside-avoid border-t pt-3 pb-3">
                  <Link href={href('docs', `/${doc.path}`)} className="font-bold hover:underline">
                    {doc.title}
                  </Link>
                </li>
              ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

function DocPage({ path }: { path: string }) {
  const doc = docs.find((d) => d.path === path)
  const html = doc ? use(loadGuide(path)) : null
  const article = useRef<HTMLElement>(null)

  // a link to another page of the site opens it without a reload, like the menu
  useEffect(() => {
    const element = article.current
    if (!element) return
    const onClick = (event: MouseEvent) => {
      const link = (event.target as Element).closest('a')
      if (link?.origin !== window.location.origin || !link.pathname.startsWith(import.meta.env.BASE_URL)) return
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return
      if (link.pathname === window.location.pathname) return // an anchor on this page: the browser scrolls to it
      event.preventDefault()
      navigate(link.pathname + link.hash)
    }
    // a guide's links are plain HTML, so they get the download that Link does here
    const onPoint = (event: Event) => {
      const link = (event.target as Element).closest('a')
      if (link?.origin === window.location.origin) preload(link.href)
    }
    element.addEventListener('click', onClick)
    element.addEventListener('pointerover', onPoint)
    return () => {
      element.removeEventListener('click', onClick)
      element.removeEventListener('pointerover', onPoint)
    }
  }, [html])

  if (doc && html === null) return <LoadFailed />

  return (
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
      <Link href={href('docs')} className="text-sm hover:underline">
        ← All docs
      </Link>
      {doc ? (
        <article ref={article} className="doc mt-6" dangerouslySetInnerHTML={{ __html: html ?? '' }} />
      ) : (
        <>
          <h1 className="font-display mt-6 text-4xl font-extrabold tracking-tight">Page not found</h1>
          <p className="mt-4">
            There is no doc at this address.{' '}
            <Link href={href('docs')} className="underline">
              See all docs
            </Link>
            .
          </p>
        </>
      )}
    </div>
  )
}
