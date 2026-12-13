// The Markdown guide shows the same flash steps as the installer and the site: one SVG file per step in
// docs/images/flashing/ and a table of the steps in docs/user/flashing.md, both made from lib/flashSteps.ts.
// `npm run flash-docs -w @epm2mod/ui` writes them; this test fails when they differ from the source.
import { readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { renderToStaticMarkup } from 'react-dom/server'
import { FLASH_CREDIT, FLASH_STEPS, flashSvgName } from '../lib/flashSteps'
import { FlashDrawing } from './FlashDrawing'

const DOCS = resolve(import.meta.dirname, '../../../../../docs')
const GUIDE = resolve(DOCS, 'user/flashing.md')
const BEGIN = '<!-- BEGIN flash-steps: made from web/packages/ui/src/lib/flashSteps.ts by npm run flash-docs -->\n'
const END = '<!-- END flash-steps -->'
const WRITE = process.env.FLASH_DOCS === 'write'

const svgOf = (index: number) => {
  const step = FLASH_STEPS[index]
  if (!step) throw new Error(`no step ${String(index)}`)
  return `${renderToStaticMarkup(<FlashDrawing step={step} />)}\n`
}

// the guide is a table of steps, not slides
const table = () =>
  [
    '| Step | |',
    '|---|---|',
    ...FLASH_STEPS.map(
      (step, i) =>
        `| ${String(i + 1)}. ${step.text.replaceAll('slides', 'steps')} | <img src="../images/flashing/${flashSvgName(i)}" width="320" alt="${step.alt}"> |`,
    ),
  ].join('\n') + `\n\n${FLASH_CREDIT}\n`

describe('the flash steps in the Markdown guide', () => {
  it.each(FLASH_STEPS.map((_, i) => [flashSvgName(i), i] as const))('%s is the drawing of its step', (name, i) => {
    const path = resolve(DOCS, 'images/flashing', name)
    if (WRITE) writeFileSync(path, svgOf(i))
    expect(readFileSync(path, 'utf8')).toBe(svgOf(i))
  })

  it('docs/user/flashing.md has the table of the steps', () => {
    const text = readFileSync(GUIDE, 'utf8')
    const start = text.indexOf(BEGIN)
    const end = text.indexOf(END)
    expect(start).toBeGreaterThanOrEqual(0)
    expect(end).toBeGreaterThan(start)
    const fresh = text.slice(0, start + BEGIN.length) + table() + text.slice(end)
    if (WRITE) writeFileSync(GUIDE, fresh)
    expect(readFileSync(GUIDE, 'utf8')).toBe(fresh)
  })

  it('each drawing names its step for a screen reader and keeps its animation inside', () => {
    FLASH_STEPS.forEach((step, i) => {
      const svg = svgOf(i)
      expect(svg).toContain(`<title>${step.alt}</title>`)
      expect(svg).toContain('prefers-reduced-motion')
    })
  })
})
