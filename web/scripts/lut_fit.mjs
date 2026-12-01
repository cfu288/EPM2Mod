// The TypeScript LUT fitter (packages/ui/src/lib/lut) from the command line, for web/scripts/compare_lut_fit.py.
// Node cannot load the package's TypeScript directly, so bundle this file first:
//
//   cd web && npx rolldown scripts/lut_fit.mjs --format esm --platform node -o OUT.mjs
//   node OUT.mjs fit FILE.cube [--fast] > fit.json         fit a LUT; prints the fit, its record and score as JSON
//   node OUT.mjs score PATCHES.json > score.json           score per-patch ΔE ({"lab": [...], "kind": [...], "de": [...]})
//
// Run from the repository root (or set EPM2_ROOT). Both need data/films/lut-model.json and web/apps/site/public/lut/firmware-tables.json (export_lut_model.py).
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { applyCube, parseCube } from '../packages/ui/src/lib/lut/cube'
import { fitLut } from '../packages/ui/src/lib/lut/fit'
import { score } from '../packages/ui/src/lib/lut/groups'
import { makeModel } from '../packages/ui/src/lib/lut/model'
import { encodeColourLook } from '../packages/ui/src/lib/lut/record'

const ROOT = process.env.EPM2_ROOT ?? process.cwd() // the repository root
const [command, file, ...flags] = process.argv.slice(2)

if (command === 'score') {
  const p = JSON.parse(readFileSync(file, 'utf8'))
  process.stdout.write(JSON.stringify(score(p.lab, p.kind, p.de)) + '\n')
} else if (command === 'fit') {
  const data = JSON.parse(readFileSync(join(ROOT, 'data/films/lut-model.json'), 'utf8'))
  const fw = JSON.parse(readFileSync(join(ROOT, 'web/apps/site/public/lut/firmware-tables.json'), 'utf8'))
  const cube = parseCube(readFileSync(file, 'utf8'))
  const t0 = performance.now()
  const fit = fitLut(makeModel(data, fw), data, (r, g, b) => applyCube(cube, r, g, b), {
    fast: flags.includes('--fast'),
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
      mono: fit.mono,
      costs: fit.costs,
      score: fit.score,
      record: Buffer.from(record).toString('base64'),
    }) + '\n',
  )
} else {
  process.stderr.write('usage: fit FILE.cube [--fast] | score PATCHES.json\n')
  process.exit(2)
}
