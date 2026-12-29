import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs'
import { dirname, join, posix, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { Marked } from 'marked'
import type { Plugin } from 'vite'
import { MOVED } from './src/moved'

/** The repository root: the Markdown docs are its files, read at build time. */
export const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../../..')
export const GITHUB = 'https://github.com/cfu288/EPM2Mod'

/** Files in a submodule are in another repository: where each one's files are shown (`.gitmodules`). */
const SUBMODULES = [...readFileSync(join(ROOT, '.gitmodules'), 'utf8').matchAll(/\[submodule[^\]]*\]([^[]*)/g)].flatMap(
  ([, body = '']) => {
    const key = (name: string) => new RegExp(`^\\s*${name}\\s*=\\s*(\\S+)`, 'm').exec(body)?.[1]
    const [path, url] = [key('path'), key('url')]
    if (!path || !url?.startsWith('https://github.com/')) return []
    return [{ path: `${path}/`, url: `${url.replace(/\.git$/, '')}/blob/${key('branch') ?? 'HEAD'}/` }]
  },
)

/** The repository folders the Docs section shows, and the list each one is in. */
export const FOLDERS = { guide: 'user', reference: 'developer', dev: 'developer' } as const

export interface Doc {
  /** The page path under docs/, for example `guide/webcam` (also the repository file docs/guide/webcam.md). */
  path: string
  section: (typeof FOLDERS)[keyof typeof FOLDERS]
  title: string
  /** The page HTML; image sources are `__DOCIMG_<n>__`, the index into `images`. */
  html: string
  /** Absolute paths of the pictures the page shows. */
  images: string[]
  /** The element ids of the page: the anchors a link can point to. */
  ids: Set<string>
}

/** The id GitHub gives a heading, so `file.md#section` links keep working on the site. */
export function slug(text: string) {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}\p{Pc} -]/gu, '')
    .replace(/ /g, '-')
}

const plain = (html: string) =>
  html
    .replace(/<[^>]*>/g, '')
    .replace(
      /&(amp|lt|gt|quot|#39);/g,
      (_, e: string) => ({ amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" })[e] ?? '',
    )

/** Every Markdown file of the Docs folders, rendered to HTML with its links pointed at the site or at GitHub. */
export function renderDocs(base: string): Doc[] {
  const files = Object.keys(FOLDERS).flatMap((folder) =>
    readdirSync(join(ROOT, 'docs', folder))
      .filter((name) => name.endsWith('.md'))
      .sort()
      .map((name) => `${folder}/${name.slice(0, -3)}`)
      .filter((path) => (MOVED[path]?.to ?? path) === path),
  )
  const known = new Set(files)
  return files.map((path) => renderDoc(path, readFileSync(join(ROOT, 'docs', `${path}.md`), 'utf8'), known, base))
}

/** Render one Markdown page at docs/<path>.md to HTML; pass in `known` the pages the site has. */
export function renderDoc(path: string, markdown: string, known: Set<string>, base: string): Doc {
  const fromDir = posix.dirname(`docs/${path}`)
  const ids = new Set<string>()
  const images: string[] = []
  let title = path

  const marked = new Marked({
    gfm: true,
    renderer: {
      heading({ tokens, depth }) {
        const inner = this.parser.parseInline(tokens)
        const text = plain(inner)
        let id = slug(text)
        for (let n = 1; ids.has(id); n++) id = `${slug(text)}-${String(n)}`
        ids.add(id)
        if (depth === 1 && title === path) title = text
        return `<h${String(depth)} id="${id}">${inner}</h${String(depth)}>\n`
      },
    },
  })
  const raw = marked.parse(markdown, { async: false })

  const html = raw.replace(
    /(<(a|img)\b[^>]*?\s(href|src)=")([^"]*)"/g,
    (_, head: string, tag: string, _a, url: string) => {
      if (/^([a-z][a-z0-9+.-]*:|\/\/|#)/i.test(url) || url === '') return `${head}${url}"`
      const [file = '', hash = ''] = url.split(/(?=#)/)
      const repoPath = posix.normalize(file.startsWith('/') ? file.slice(1) : posix.join(fromDir, file))
      if (tag === 'img') {
        images.push(join(ROOT, repoPath))
        return `${head}__DOCIMG_${String(images.length - 1)}__"`
      }
      const sub = SUBMODULES.find((m) => repoPath.startsWith(m.path))
      if (sub) return `${head}${sub.url}${repoPath.slice(sub.path.length)}${hash}"`
      const page = repoPath.replace(/^docs\//, '').replace(/\.md$/, '')
      if (repoPath.endsWith('.md') && known.has(page)) return `${head}${base}docs/${page}${hash}"`
      const isDir = existsSync(join(ROOT, repoPath)) && statSync(join(ROOT, repoPath)).isDirectory()
      return `${head}${GITHUB}/${isDir ? 'tree' : 'blob'}/main/${repoPath.replace(/\/$/, '')}${hash}"`
    },
  )
  // a wide table scrolls inside its own box; the box can take keyboard focus to scroll it
  const wrapped = html
    .replaceAll('<table>', '<div class="doc-table" tabindex="0" role="region" aria-label="Table"><table>')
    .replaceAll('</table>', '</table></div>')
  for (const [, id] of wrapped.matchAll(/\sid="([^"]+)"/g)) if (id) ids.add(id)

  const section = FOLDERS[path.split('/')[0] as keyof typeof FOLDERS]
  return { path, section, title, html: wrapped, images, ids }
}

const INDEX = 'virtual:docs'
const PAGE = 'virtual:doc/'

/**
 * The Docs section's data as modules: `virtual:docs` lists the pages, and each page's HTML is its own module
 * (loaded when it is opened). The pictures are imported, so Vite copies them with the page.
 */
export function docsPlugin(): Plugin {
  let base = '/'
  // shortcut: the pages are rendered once, so `npm run dev` shows a changed doc after a restart
  let docs: Doc[] | undefined
  const all = () => (docs ??= renderDocs(base))
  return {
    name: 'epm2mod-docs',
    configResolved(config) {
      base = config.base
    },
    resolveId(id) {
      return id === INDEX || id.startsWith(PAGE) ? `\0${id}` : undefined
    },
    // GitHub Pages serves docs/dev/x.html for docs/dev/x. It is 404.html, which opens the site, and a link for a reader
    // without JavaScript. The link goes to GitHub, because the site itself needs JavaScript.
    generateBundle() {
      const page = readFileSync(join(ROOT, 'web/apps/site/public/404.html'), 'utf8')
      for (const [old, moved] of Object.entries(MOVED))
        if (moved && moved.to !== old)
          this.emitFile({
            type: 'asset',
            fileName: `docs/${old}.html`,
            source: page.replace(
              '<body></body>',
              `<body><noscript>This page moved to <a href="${GITHUB}/blob/main/docs/${moved.to}.md">${moved.to}</a>.</noscript></body>`,
            ),
          })
    },
    load(id) {
      if (id === `\0${INDEX}`) {
        const list = [...all()]
          .sort((a, b) => a.title.localeCompare(b.title))
          .map(
            (doc) =>
              `{path:${JSON.stringify(doc.path)},section:${JSON.stringify(doc.section)},title:${JSON.stringify(doc.title)},load:()=>import(${JSON.stringify(PAGE + doc.path)})}`,
          )
        return `export default [${list.join(',')}]`
      }
      if (!id.startsWith(`\0${PAGE}`)) return undefined
      const doc = all().find((d) => `\0${PAGE}${d.path}` === id)
      if (!doc) return undefined
      const imports = doc.images.map((file, n) => `import i${String(n)} from ${JSON.stringify(file)}`)
      return `${imports.join('\n')}
const images = [${doc.images.map((_, n) => `i${String(n)}`).join(',')}]
export default ${JSON.stringify(doc.html)}.replace(/__DOCIMG_(\\d+)__/g, (_, n) => images[n])`
    },
  }
}
