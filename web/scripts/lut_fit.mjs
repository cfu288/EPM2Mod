// The TypeScript LUT fitter (packages/ui/src/lib/lut) from the command line, for experiments/2026-12-01-lut-camera-test/scripts/compare_lut_fit.py.
// Node cannot load the package's TypeScript directly, so bundle this file first:
//
//   cd web && npx rolldown scripts/lut_fit.mjs --format esm --platform node -o OUT.mjs
//   node OUT.mjs fit FILE.cube [--settings JSON] > fit.json         fit a LUT (readLut: an F-Log2C LUT is converted); prints the fit, its record and score as JSON
//   node OUT.mjs convert FILE.cube > sRGB.cube             the LUT as the fit reads it (readLut)
//   node OUT.mjs score PATCHES.json > score.json           score per-patch ΔE ({"lab": [...], "kind": [...], "de": [...]})
//   node OUT.mjs render STAGES.json > rgb.json             the model's JPEG colour of raw values
//                                                         ({"u": [...], "G": [3 curves], "gain", "S", "H", "P": 9, "cb"/"cr": {x, y, s}, "naturalRegions"})
//   node OUT.mjs target FILE.cube > lab.json               the LUT's target (Lab) of each patch of lut-model.json
//
// Run from the repository root (or set EPM2_ROOT). Both need data/films/lut-model.json and web/apps/site/public/lut/firmware-tables.json (export_lut_model.py);
// EPM2_LUT_MODEL and EPM2_LUT_TABLES name other files for them.
import { readFileSync } from 'node:fs'
import { basename, join } from 'node:path'
import { applyCube, parseCube, readLut } from '../packages/ui/src/lib/lut/cube'
import { fitLut } from '../packages/ui/src/lib/lut/fit'
import { score } from '../packages/ui/src/lib/lut/groups'
import { chromaStored, makeModel, renderPre } from '../packages/ui/src/lib/lut/model'
import { srgbToLab } from '../packages/ui/src/lib/lut/color'
import { encodeColourLook } from '../packages/ui/src/lib/lut/record'

const ROOT = process.env.EPM2_ROOT ?? process.cwd() // the repository root
const [command, file, ...flags] = process.argv.slice(2)
const data = () =>
  JSON.parse(readFileSync(process.env.EPM2_LUT_MODEL ?? join(ROOT, 'data/films/lut-model.json'), 'utf8'))
const firmware = () =>
  JSON.parse(
    readFileSync(process.env.EPM2_LUT_TABLES ?? join(ROOT, 'web/apps/site/public/lut/firmware-tables.json'), 'utf8'),
  )

if (command === 'score') {
  const p = JSON.parse(readFileSync(file, 'utf8'))
  process.stdout.write(JSON.stringify(score(p.lab, p.kind, p.de)) + '\n')
} else if (command === 'render') {
  const st = JSON.parse(readFileSync(file, 'utf8'))
  const m = makeModel(data(), firmware())
  const out = new Float64Array(st.u.length)
  const stages = {
    G: st.G.map((c) => Float64Array.from(c)),
    sat: st.gain * m.satPerGain,
    S: st.S,
    H: st.H,
    P: st.P,
    naturalRegions: st.naturalRegions,
  }
  for (let i = 0; i < st.u.length; i += 3) {
    renderPre(m, stages, st.u[i], st.u[i + 1], st.u[i + 2], out, i)
    chromaStored(out, i, st.cb, st.cr)
    for (let c = 0; c < 3; c++) out[i + c] = Math.min(Math.max(out[i + c], 0), 255)
  }
  process.stdout.write(JSON.stringify(Array.from(out)) + '\n')
} else if (command === 'target') {
  const cube = parseCube(readFileSync(file, 'utf8'))
  const jpg = data().patches.jpg
  const lab = new Float64Array(jpg.length)
  for (let i = 0; i < jpg.length; i += 3) {
    const rgb = applyCube(cube, jpg[i] / 255, jpg[i + 1] / 255, jpg[i + 2] / 255).map(
      (v) => Math.min(Math.max(v, 0), 1) * 255,
    )
    srgbToLab(rgb[0], rgb[1], rgb[2], lab, i)
  }
  process.stdout.write(JSON.stringify(Array.from(lab)) + '\n')
} else if (command === 'convert') {
  process.stdout.write(readLut(basename(file), readFileSync(file, 'utf8')).text)
} else if (command === 'fit') {
  const { cube } = readLut(basename(file), readFileSync(file, 'utf8'))
  const t0 = performance.now()
  const fit = fitLut(makeModel(data(), firmware()), data(), (r, g, b) => applyCube(cube, r, g, b), {
    settings: flags.includes('--settings') ? JSON.parse(flags[flags.indexOf('--settings') + 1]) : undefined,
    onProgress: (stage, nfev, cost) =>
      process.stderr.write(`  ${stage}: ${nfev} evaluations, cost ${cost.toFixed(1)}\n`),
  })
  const seconds = (performance.now() - t0) / 1000
  const record = encodeColourLook({ name: 'LUT', ...fit })
  process.stdout.write(
    JSON.stringify({
      seconds,
      gain: fit.gain,
      S: fit.S,
      H: fit.H,
      A: fit.A,
      cb: fit.cb,
      cr: fit.cr,
      G: fit.G.map((c) => Array.from(c)),
      naturalRegions: fit.naturalRegions,
      gray: fit.gray,
      mono: fit.mono,
      costs: fit.costs,
      score: fit.score,
      highlightShift: fit.highlightShift,
      atLimit: fit.atLimit,
      record: Buffer.from(record).toString('base64'),
    }) + '\n',
  )
} else {
  process.stderr.write('usage: fit FILE.cube [--settings JSON] | convert FILE.cube | score PATCHES.json\n')
  process.exit(2)
}
