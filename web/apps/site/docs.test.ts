import { expect, test } from 'vitest'
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { GITHUB, ROOT, renderDoc, renderDocs, slug } from './docs'
import { features } from './src/features'
import { MOVED, moved } from './src/moved'
import oldPages from './src/moved.old.json'

const BASE = '/EPM2Mod/'
const docs = renderDocs(BASE)
const byPath = new Map(docs.map((doc) => [doc.path, doc]))

test('every link and picture of the Docs pages leads somewhere', () => {
  const broken: string[] = []
  for (const doc of docs) {
    for (const file of doc.images) if (!existsSync(file)) broken.push(`${doc.path}: picture ${file} is missing`)
    for (const [, url = ''] of doc.html.matchAll(/<a\b[^>]*?\shref="([^"]*)"/g)) {
      const [file = '', hash = ''] = url.split('#')
      if (url.startsWith(`${BASE}docs/`)) {
        const target = byPath.get(file.slice(`${BASE}docs/`.length))
        if (!target) broken.push(`${doc.path}: ${url} is no Docs page`)
        else if (hash && !target.ids.has(decodeURIComponent(hash)))
          broken.push(`${doc.path}: ${url} has no such anchor`)
      } else if (url.startsWith('#')) {
        if (!doc.ids.has(decodeURIComponent(hash))) broken.push(`${doc.path}: ${url} has no such anchor`)
      } else if (url.startsWith(`${GITHUB}/blob/main/`) || url.startsWith(`${GITHUB}/tree/main/`)) {
        const path = file.slice(`${GITHUB}/blob/main/`.length)
        if (!existsSync(join(ROOT, path))) broken.push(`${doc.path}: ${url} names a file that is not in the repository`)
      } else if (!/^(https?|mailto):/.test(url)) broken.push(`${doc.path}: ${url} was not rewritten`)
    }
  }
  expect(broken).toEqual([])
})

// In docs/dev/design-system.md, a linked code name is in the linked file. A code name without a link is in theme.css.
test('the design system names the components, classes, fonts and colors that the code has', () => {
  const guide = readFileSync(join(ROOT, 'docs/dev/design-system.md'), 'utf8')
  const linked = /\[`(\w+)`\]\(\.\.\/\.\.\/([^)]+)\)/g
  const components = [...guide.matchAll(linked)].map(([, name = '', file = '']) => ({ name, file }))
  const gone = components.filter(
    ({ name, file }) => !new RegExp(`export (function|const) ${name}\\b`).test(readFileSync(join(ROOT, file), 'utf8')),
  )
  expect(components).not.toEqual([])
  expect(gone).toEqual([])

  const named = [...guide.replace(linked, '').matchAll(/`([^`]+)`/g)].map(([, name]) => name)
  const theme = readFileSync(join(ROOT, 'web/packages/ui/src/theme.css'), 'utf8')
  const defined = [...theme.matchAll(/^\s*(?:--(?:font|color)-|@utility )([\w-]+)/gm)].map(([, name]) => name)
  expect([...new Set(named)].sort()).toEqual(defined.sort())
})

test('the Docs section has the user guides and the developer documents', () => {
  expect(byPath.get('guide/webcam')?.section).toBe('user')
  expect(byPath.get('reference/cli')?.section).toBe('developer')
  expect(byPath.get('dev/feasibility')?.section).toBe('developer')
  expect(docs.every((doc) => doc.title !== doc.path)).toBe(true)
})

test('links between docs go to the site, other repository files to GitHub, pictures are imported', () => {
  // When a guide changes, keep this test passing: render a fixture page
  const page = renderDoc(
    'guide/fixture',
    '# Fixture\n\n[install steps](../../README.md#install) [CLI](../reference/cli.md#top) [tools](../../tools/)\n\n![A screen](../images/a.png)\n',
    new Set(['guide/fixture', 'reference/cli']),
    BASE,
  )
  expect(page.html).toContain(`href="${GITHUB}/blob/main/README.md#install"`)
  expect(page.html).toContain(`href="${BASE}docs/reference/cli#top"`)
  expect(page.html).toContain(`href="${GITHUB}/tree/main/tools"`)
  expect(page.html).toMatch(/<img src="__DOCIMG_0__"/)
  expect(page.images).toEqual([join(ROOT, 'docs/images/a.png')])
})

test('heading ids match the ones GitHub gives', () => {
  expect(slug('Using the command line')).toBe('using-the-command-line')
  expect(slug('Load order, space & costs (v1.6)')).toBe('load-order-space--costs-v16')
  expect(slug('ART BKT in RAW_Data Edit')).toBe('art-bkt-in-raw_data-edit')
})

test('each Features card links to a guide that is a Docs page', () => {
  expect(features.filter((feature) => byPath.get(feature.guide)?.section !== 'user').map((f) => f.id)).toEqual([])
})

test('an old address leads to a page and a heading that exist', () => {
  const broken: string[] = []
  for (const [old, { to, ids } = { to: '', ids: {} }] of Object.entries(MOVED))
    for (const target of [to, ...Object.values(ids)]) {
      const [page = '', id] = (target ?? '').split('#')
      const doc = byPath.get(page)
      if (!doc || (id && !doc.ids.has(id))) broken.push(`${old}: ${String(target)}`)
    }
  expect(broken).toEqual([])
  expect(moved('dev/camera-shell', '#camera-flash')).toBe('dev/commands-camera#camera-flash')
  expect(moved('dev/camera-shell', '#safety')).toBe('reference/camera-shell#safety')
  expect(moved('dev/camera-shell', '')).toBe('reference/camera-shell')
  expect(moved('guide/webcam', '#start')).toBeUndefined()
})

// moved.old.json: the pages and heading ids of the camera docs at commit a660c6f65, before they were split by task
test('every page and heading of the old camera docs still leads to a page and a heading', () => {
  const broken: string[] = []
  for (const [old, ids] of Object.entries(oldPages))
    for (const hash of ['', ...ids.map((id) => `#${id}`)]) {
      const target = moved(old, hash) ?? old + hash
      const [page = '', id] = target.split('#')
      const doc = byPath.get(page)
      if (!doc || (id && !doc.ids.has(id))) broken.push(`${old}${hash} leads to ${target}`)
    }
  expect(broken).toEqual([])
})

test('a removed page leaves a file on GitHub, and the Docs list does not show it', () => {
  const removed = Object.entries(MOVED).filter(([old, page]) => page?.to !== old)
  expect(removed.filter(([old]) => byPath.has(old) || !existsSync(join(ROOT, 'docs', `${old}.md`)))).toEqual([])
})

test('a table is wrapped in a box that scrolls sideways', () => {
  const html = docs.map((doc) => doc.html).join('')
  expect(html.split('<table>').length).toBe(html.split('<div class="doc-table"').length)
})
