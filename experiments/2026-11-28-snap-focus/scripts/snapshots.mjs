// snapshots.mjs BIN STATE CARD OUTDIR STEP...: the boot lab with the Snap Focus build (design.md section 5).
// Research code, after fnprobe.mjs.
//   OM_EMU_DIR=... OM_EMU_MODEL=E101 node snapshots.mjs build/snap-focus.BIN state.json card/ out/ key:MENU shot:a ...
// Env: FAKELENS=1: lens_info_get(0) in DRIVE returns the lens state 0x604F657C, the lens reports focal length 17 mm,
// and after the request's callback obj_dst becomes the target (a lens that does what it is asked). FAKELENS=refuse:
// the same, but obj_dst stays where it was (a lens that lands elsewhere). Without FAKELENS the lab has no lens.
// FOCAL=MM: the focal length the fake lens reports (default 17).
// Steps: w:MS, key:NAME, hold:NAME:MS, shot:NAME, tag:HEX[:I] (print a u8 prm value), set:HEX:V (write a u8 prm value), w32:ADDR:VAL (write a word, hex).
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { KEYS, press, release } = await imp('src/boot/e101keys.mjs');
const { buildFat16 } = await imp('src/boot/e101card.mjs');
const { R, D0, D1, A0, A1 } = await imp('src/boot/bootlab.mjs');

const [bin, stateFile, cardDir, out, ...steps] = process.argv.slice(2);
const sym = JSON.parse(fs.readFileSync(process.env.SPEC ?? 'data/specs/snap-focus.json', 'utf8'))._symbols;
const at = (k) => parseInt(sym[k], 16);
const fw = host.readBin(bin, 'E101');
const e = createE101({
  rom: fw.rom, blocks: fw.blocks, flashState: host.readState(stateFile), card: buildFat16(host.folderTree(cardDir)).img,
  rtc: host.rtcSeconds('2026-11-29T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
});
const probes = [];
const h = (v) => '0x' + (v >>> 0).toString(16);
const tagPtr = (hex, i = 0) => (e.r32(0x603A0E38 + 8 * (parseInt(hex, 16) >> 4) + 4) + Number(i)) >>> 0;
const EV = { 2316: 'snap_drive', 2317: 'snap_reply', 2318: 'snap_check' };
const SB = 0xBE4FD0A8;
const FAKE = process.env.FAKELENS;
e.hook(0x7ECD7A76, 'fn-code', () => probes.push(`Fn code ${R[3] >>> 0}`));
e.hook(at('T_SNAP'), 'T_SNAP', () => probes.push('T_SNAP'));
e.hook(at('LG'), 'lens', () => {
  if (FAKE) { R[A0] = 0x604F657C; e.w16(0x604F67DC, Number(process.env.FOCAL ?? 17)); }
  probes.push(`lens_info_get(0) = ${h(R[A0])}`);
});
e.hook(0x7E531C9F, 'lens-focus', () => {
  const q = R[A0] >>> 0;
  probes.push(`request: cmd ${e.r16(q + 8)} value ${e.r32(q + 12)}`);
});
e.hook(at('CB'), 'CB', () => {
  probes.push(`CB status ${h(R[D0])}`);
  if (FAKE === '1') e.w32(0x604F6588, e.r32(SB + 8));
});
for (const [name, addr] of [['log_put', 0x7E4C9531]]) {
  e.hook(addr, name, () => { const id = R[D0] & 0xffff; if (EV[id]) probes.push(`${EV[id]} ${R[D1] | 0} ${h(R[A0])}`); });
}
e.hook(0x7ED2D510, 'setText', () => {
  const t = R[A1] >>> 0;
  let s = ''; for (let i = 0; i < 40; i++) { const c = e.r16(t + 2 * i); if (!c) break; s += String.fromCharCode(c); }
  if (s.startsWith('SNAP')) probes.push(`label "${s}"`);
});
const run = (ms) => { const r = e.run({ maxLabMs: ms, maxMs: Number(process.env.MAXMS ?? 600000) }); if (r.why !== 'labtime') { console.log('STOP', JSON.stringify(r)); process.exit(2); } };
fs.mkdirSync(out, { recursive: true });
run(1500);
if (FAKE) e.w16(0x604F67DC, Number(process.env.FOCAL ?? 17));
for (const step of steps) {
  const f = step.split(':');
  if (f[0] === 'w') run(Number(f[1]));
  else if (f[0] === 'key' || f[0] === 'hold') {
    if (!KEYS[f[1]]) { console.log('unknown key', f[1]); process.exit(2); }
    press(e, f[1]); run(f[0] === 'hold' ? Number(f[2]) : 120); release(e, f[1]); run(400);
  } else if (f[0] === 'shot') host.writePng(path.join(out, f[1] + '.png'), compose(e));
  else if (f[0] === 'tag') { const p = tagPtr(f[1], f[2]); console.log(`tag 0x${f[1]}[${f[2] ?? 0}] = ${(e.r32(p & ~3) >>> (8 * (p & 3))) & 0xff}`); }
  else if (f[0] === 'w32') e.w32(parseInt(f[1], 16), parseInt(f[2], 16));
  else if (f[0] === 'set') { const p = tagPtr(f[1]); const w = e.r32(p & ~3), s = 8 * (p & 3); e.w32(p & ~3, (w & ~(0xff << s)) | (Number(f[2]) << s)); }
  else { console.log('unknown step', step); process.exit(2); }
  const lbl = probes.filter((p) => p.startsWith('label')), rest = probes.filter((p) => !p.startsWith('label'));
  const lines = rest.concat(lbl.length ? [`${lbl[lbl.length - 1]} (x${lbl.length})`] : []);
  if (lines.length || process.env.STEPS) console.log(`[${step}] lab ${e.labMs().toFixed(0)} ` + lines.join(' | '));
  probes.length = 0;
}
console.log('state', [0, 1, 2].map((i) => e.r8 ? e.r8(SB + i) : (e.r32(SB) >>> (8 * i)) & 0xff).join(' '), 'target', e.r32(SB + 8));
console.log('done at lab ms', e.labMs().toFixed(0), '| errors', e.errLog.length, e.errLog.slice(-2).join(' ; '));
