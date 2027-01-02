import { execFileSync } from 'node:child_process'
import type { Plugin } from 'vite'

const ID = 'virtual:first-release'
const git = (...args: string[]) => execFileSync('git', args, { encoding: 'utf8', maxBuffer: 1 << 24 })

/** A menu item that came after its feature, and the guide that names it. */
const LATER = { 'Myset Cycle': 'guide/mysets' }

/** The final release that first had each feature, by its guide: the README of each release lists the guides of its features. */
function firstRelease() {
  const first: Record<string, string> = {}
  const finals = git('tag', '--list', 'v*', '--sort=v:refname')
    .split('\n')
    .filter((tag) => /^v\d{4}\.\d{2}\.\d{2}$/.test(tag))
  for (const tag of finals) {
    for (const [, guide = ''] of git('show', `${tag}:README.md`).matchAll(
      /^\| \[[^\]]+\]\(docs\/(guide\/[\w-]+)\.md/gm,
    ))
      first[guide] ??= tag.slice(1)
    for (const [item, guide] of Object.entries(LATER))
      if (first[guide] && git('show', `${tag}:docs/${guide}.md`).includes(item)) first[item] ??= tag.slice(1)
  }
  return first
}

/** A page reads the list while it is built, so a new release needs no edit here. */
export const firstReleasePlugin = (): Plugin => ({
  name: 'first-release',
  resolveId: (id) => (id === ID ? `\0${ID}` : undefined),
  load: (id) => (id === `\0${ID}` ? `export default ${JSON.stringify(firstRelease())}` : undefined),
})
