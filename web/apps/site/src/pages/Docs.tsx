import { useEffect, useRef, useState } from 'react'
import docs from 'virtual:docs'
import { Link } from '../Link'
import { href, navigate, usePath } from '../router'
import '../docs.css'

const SECTIONS = [
  { id: 'user', name: 'User guides' },
  { id: 'developer', name: 'Developer' },
] as const

/** The Docs section: the list of the repository's guides and references, or one of them at docs/<folder>/<name>. */
export function Docs() {
  const path = usePath().replace(/^docs\/?/, '')
  return path ? <DocPage path={path} /> : <DocList />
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
  const [html, setHtml] = useState<{ path: string; html: string }>()
  const article = useRef<HTMLElement>(null)

  useEffect(() => {
    if (!doc) return
    let current = true
    void doc.load().then((module) => {
      if (current) setHtml({ path: doc.path, html: module.default })
    })
    return () => {
      current = false
    }
  }, [doc])

  // once the page is shown: its title, and the top of the page or its #anchor
  useEffect(() => {
    if (!doc || html?.path !== doc.path) return
    document.title = `${doc.title} · EPM2Mod`
    let anchor = window.location.hash.slice(1)
    try {
      anchor = decodeURIComponent(anchor)
    } catch {
      // A malformed escape has no matching anchor. Show the top of the guide.
      anchor = ''
    }
    const target = anchor && document.getElementById(anchor)
    if (target) target.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [doc, html])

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
    element.addEventListener('click', onClick)
    return () => {
      element.removeEventListener('click', onClick)
    }
  }, [doc])

  return (
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
      <Link href={href('docs')} className="text-sm hover:underline">
        ← All docs
      </Link>
      {doc ? (
        <article
          ref={article}
          className="doc mt-6"
          dangerouslySetInnerHTML={{ __html: html?.path === doc.path ? html.html : '' }}
        />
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
