// fnavail.mjs BIN STATE OUTDIR STEP...: the boot lab with pc observers (HOOKS=hex,...: d0-d3 a0 a1 mdr at each hit while "on"),
// prm tags (tag:HEX u8, tag16:HEX), prm writes (set:HEX:V, set16:HEX:V) and data-read watchpoints (watch:LO:HI). Research code.
// Used for design.md section 5.11: HOOKS=7ee01f51,7ee01f53 shows each Fn Function entry's code (d1) and whether the mode
// controller makes it selectable (d0 at 0x7ee01f53).
import fs from 'node:fs'; import path from 'node:path';
const OM = process.env.OM_EMU_DIR; const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs'); const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs'); const { KEYS, press, release } = await imp('src/boot/e101keys.mjs');
const { buildFat16 } = await imp('src/boot/e101card.mjs'); const { R, D0, D1, A0, A1, MDR, D2, D3 } = await imp('src/boot/bootlab.mjs');
const [bin, stateFile, out, ...steps] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true }); fs.mkdirSync(out + '/card', { recursive: true });
const fw = host.readBin(bin, 'E101');
const e = createE101({ rom: fw.rom, blocks: fw.blocks, flashState: host.readState(stateFile), card: buildFat16(host.folderTree(out + '/card')).img,
  rtc: host.rtcSeconds('2026-11-29T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null });
const pr = []; const mem = await imp('src/core/mem.mjs'); const h = (v) => (v >>> 0).toString(16);
let on = false;
for (const a of (process.env.HOOKS ?? '').split(',').filter(Boolean)) e.hook(parseInt(a, 16), 'p' + a, () => { if (on) pr.push(`${a} d0=${h(R[D0])} d1=${h(R[D1])} d2=${h(R[D2])} d3=${h(R[D3])} a0=${h(R[A0])} a1=${h(R[A1])} mdr=${h(R[MDR])}`); });
const tagPtr = (hex) => (e.r32(0x603A0E38 + 8 * (parseInt(hex, 16) >> 4) + 4)) >>> 0;
const run = (ms) => { const r = e.run({ maxLabMs: ms, maxMs: 4000000 }); if (r.why !== 'labtime') { console.log('STOP', JSON.stringify(r)); process.exit(2); } };
run(1500);
for (const step of steps) {
  const f = step.split(':');
  if (f[0] === 'w') run(Number(f[1]));
  else if (f[0] === 'watch') { const lo = parseInt(f[1], 16), hi = parseInt(f[2], 16); mem.setWatchpoints([{ id: 1, lo, hi, kind: 1, stop: false }], { stop() {}, log(r) { pr.push(`rd ${h(r.addr)} pc ${h(r.pc)} v ${h(r.value)}`); } }); }
  else if (f[0] === 'unwatch') mem.setWatchpoints([]);
  else if (f[0] === 'on') on = true; else if (f[0] === 'off') on = false;
  else if (f[0] === 'key') { press(e, f[1]); run(120); release(e, f[1]); run(400); }
  else if (f[0] === 'shot') host.writePng(path.join(out, f[1] + '.png'), compose(e));
  else if (f[0] === 'tag16') { const p = tagPtr(f[1]); console.log(`tag ${f[1]} = ${p & 2 ? e.r32(p & ~3) >>> 16 : e.r32(p) & 0xffff}`); }
  else if (f[0] === 'tag') { const p = tagPtr(f[1]); console.log(`tag ${f[1]} = ${(e.r32(p & ~3) >>> (8 * (p & 3))) & 0xff}`); }
  else if (f[0] === 'r32') console.log(f[1], h(e.r32(parseInt(f[1], 16))));
  else if (f[0] === 'w32') e.w32(parseInt(f[1], 16), parseInt(f[2], 16));
  else if (f[0] === 'set16') { const p = tagPtr(f[1]); const w = e.r32(p & ~3), s = 8 * (p & 2); e.w32(p & ~3, (w & ~(0xffff << s)) | (Number(f[2]) << s)); }
  else if (f[0] === 'set') { const p = tagPtr(f[1]); const w = e.r32(p & ~3), s = 8 * (p & 3); e.w32(p & ~3, (w & ~(0xff << s)) | (Number(f[2]) << s)); }
  if (pr.length) { const c = {}; for (const p of pr) c[p] = (c[p] ?? 0) + 1; console.log(`[${step}]`); for (const [k, v] of Object.entries(c)) console.log('  ', v, k); }
  pr.length = 0;
}
