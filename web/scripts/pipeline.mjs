// Make the pictures of docs/dev/colour-pipeline.md in docs/images: pipeline-order.png (the stages in order) and
// pipeline-wheel.png (the six axes of stage 3 and the regions of stage 7).
//
//     node web/scripts/pipeline.mjs
//
// The regions come from the page's table "Example: Natural's table". The pictures are drawn by Chromium (Playwright)
// with the site's fonts. They are 640 wide with large text, so a phone can show them whole.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const WEB = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const ROOT = path.resolve(WEB, '..')
const SOURCE = path.join(ROOT, 'docs/dev/colour-pipeline.md')
// the order of the stages: section 1 of the page
const FILM = 'film'
const OFF = 'off'
const box = (n, does, name, kind = '') =>
  `<div class="box ${kind}"><b class="n">${n}</b><div><b>${does}</b><br>${name}</div></div>`
const arrow = '<div class="arrow">↓</div>'
const order = `<h1>From sensor to JPEG</h1>
<div class="keys"><div><i class="box film"></i>Film simulation supplies the values</div>
<div><i class="box off"></i>Film simulation switches it off</div>
<div><i class="box"></i>Camera settings apply</div></div>
<div class="end">Raw sensor data</div>${arrow}
${box(1, 'Correct for the light', 'White balance')}${arrow}
${box(2, 'Mix red, green, and blue', 'Color matrix × art matrix', FILM)}${arrow}
${box(3, 'Adjust six color directions', 'Six-axis', FILM)}${arrow}
${box(4, 'Set brightness and contrast', 'Tone curves', FILM)}${arrow}
${box(7, 'Change selected colors only', '12-region', OFF)}
<div class="pair"><div class="arrow">↓</div><div class="arrow">↓ <span>7 before 6: assumed</span></div></div>
<div class="side"><div class="lane">Side by side: brightness and color</div>
<div class="pair">${box(5, 'Adjust brightness', 'Look curve', FILM)}${box(6, 'Set color strength', 'Saturation', FILM)}</div></div>${arrow}
${box(8, 'Sharpen, reduce noise, save', 'JPEG')}`

const rgb = (c) => `rgb(${c.join(',')})`

// the color wheel: hue = atan2(Cr, Cb), as in section 3 of the page
const rows = fs
  .readFileSync(SOURCE, 'utf8')
  .split('\n')
  .flatMap((line) => {
    const m = /^\| (\d+) \| (\d+)–(\d+)° \|/.exec(line)
    return m ? [m.slice(1).map(Number)] : []
  })
if (rows.length !== 7) throw new Error(`${SOURCE}: ${rows.length} regions in Natural's table, not 7`)
const SIZE = 288
const at = (deg, r) => {
  const a = (deg * Math.PI) / 180
  return [SIZE / 2 + r * Math.cos(a), SIZE / 2 - r * Math.sin(a)]
}
const xy = (deg, r) =>
  at(deg, r)
    .map((v) => v.toFixed(1))
    .join(' ')
const arc = (from, to, r) => `M ${xy(from, r)} A ${r} ${r} 0 ${to - from > 180 ? 1 : 0} 0 ${xy(to, r)}`
const hueColor = (deg) => {
  const [cb, cr] = [70 * Math.cos((deg * Math.PI) / 180), 70 * Math.sin((deg * Math.PI) / 180)]
  return rgb(
    [150 + 1.402 * cr, 150 - 0.344 * cb - 0.714 * cr, 150 + 1.772 * cb].map((v) =>
      Math.round(Math.max(0, Math.min(255, v))),
    ),
  )
}
const ring = (r) =>
  Array.from(
    { length: 180 },
    (_, i) => `<path d="${arc(2 * i, 2 * i + 2.4, r)}" stroke="${hueColor(2 * i + 1)}" stroke-width="16" fill="none"/>`,
  ).join('')
const AXES = {
  Red: [1, 0, 0],
  Yellow: [1, 1, 0],
  Green: [0, 1, 0],
  Cyan: [0, 1, 1],
  Blue: [0, 0, 1],
  Magenta: [1, 0, 1],
}
const axes = Object.entries(AXES).map(([name, [r, g, b]]) => {
  const y = 0.299 * r + 0.587 * g + 0.114 * b
  const deg = (Math.atan2(0.713 * (r - y), 0.564 * (b - y)) * 180) / Math.PI
  const [x, yy] = at(deg, 84)
  const [dotX, dotY] = at(deg, 132)
  return `<path d="M ${SIZE / 2} ${SIZE / 2} L ${xy(deg, 46)}" stroke="#000" stroke-width="3"/>
<circle cx="${dotX}" cy="${dotY}" r="7" fill="#000" stroke="#fff" stroke-width="3"/>
<text x="${x}" y="${yy + 8}" class="axis">${name}</text>`
})
// a region takes the innermost track where it overlaps no other
const tracks = []
const regions = rows.map(([, from, end]) => {
  const to = end < from ? end + 360 : end
  const hits = ([a, b]) => [-360, 0, 360].some((t) => from + t < b + 6 && a < to + t + 6)
  let t = tracks.findIndex((track) => !track.some(hits))
  if (t < 0) t = tracks.push([]) - 1
  tracks[t].push([from, to])
  return `<path d="${arc(from, to, 104 + 16 * t)}" stroke="#000" stroke-width="8" fill="none"/>`
})
const svg = (body) => `<svg width="${SIZE}" height="${SIZE}" viewBox="0 0 ${SIZE} ${SIZE}">${body}</svg>`
const wheel = `<div class="pair"><div><h2>Stage 3: six fixed directions</h2>${svg(ring(132) + axes.join(''))}</div>
<div><h2>Stage 7: up to 12 ranges, placed anywhere</h2>${svg(ring(84) + regions.join(''))}
<p>Each arc is one range. Olympus's Natural picture mode uses these seven.</p></div></div>`

const font = (file) => `file://${path.join(WEB, 'node_modules/@fontsource', file)}`
const page = (body) => `<!doctype html><html><head><meta charset="utf-8"><style>
@font-face { font-family: Sora; font-weight: 800; src: url(${font('sora/files/sora-latin-800-normal.woff2')}); }
@font-face { font-family: Arimo; font-weight: 400; src: url(${font('arimo/files/arimo-latin-400-normal.woff2')}); }
@font-face { font-family: Arimo; font-weight: 700; src: url(${font('arimo/files/arimo-latin-700-normal.woff2')}); }
* { box-sizing: border-box; }
body { margin: 0; width: 640px; padding: 24px; background: #fff; color: #000; font: 22px/1.3 Arimo, sans-serif; }
h1 { margin: 0 0 16px; font: 800 30px/1.2 Sora, sans-serif; letter-spacing: -0.02em; }
h2 { margin: 0 0 8px; font: 700 22px/1.2 Arimo, sans-serif; min-height: 58px; }
p { margin: 12px 0 0; }
svg { display: block; }
.n { font: 800 26px Sora, sans-serif; }
.end, .arrow, .lane { text-align: center; }
.arrow { font-size: 24px; line-height: 30px; }
.box { display: flex; align-items: center; gap: 18px; border: 3px solid #000; padding: 8px 16px; }
.film { background: #000; color: #fff; }
.off { border-style: dashed; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 16px; }
.lane { font-weight: 700; }
.arrow span { font-size: 22px; }
.side { border: 1px solid #000; padding: 8px; }
.side .lane { margin-bottom: 8px; }
.side .box { gap: 10px; padding: 8px 10px; }
.keys { margin-bottom: 24px; display: grid; gap: 8px; }
.keys div { display: flex; align-items: center; gap: 12px; }
.keys i { width: 48px; height: 28px; padding: 0; }
.axis { font: 700 22px Arimo; text-anchor: middle; paint-order: stroke; stroke: #fff; stroke-width: 8px; }
</style></head><body>${body}</body></html>`

fs.mkdirSync(path.join(ROOT, 'build'), { recursive: true })
const browser = await chromium.launch()
const tab = await browser.newPage({ viewport: { width: 640, height: 400 }, deviceScaleFactor: 2 })
for (const [name, body] of Object.entries({ order, wheel })) {
  const file = path.join(ROOT, `build/pipeline-${name}.html`)
  fs.writeFileSync(file, page(body))
  await tab.goto(`file://${file}`)
  await tab.evaluate(() => document.fonts.ready)
  await tab.screenshot({ path: path.join(ROOT, `docs/images/pipeline-${name}.png`), fullPage: true })
  console.log(`wrote docs/images/pipeline-${name}.png`)
}
await browser.close()
