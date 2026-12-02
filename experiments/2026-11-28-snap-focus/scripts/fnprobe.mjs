// fnprobe.mjs BIN STATE CARD OUTDIR STEP...: the boot lab's play with probes on the Fn press path of snap-probe
// (design.md section 4). Research code, after experiments/2026-11-19-light-box/scripts/lbprobe.mjs.
//   OM_EMU_DIR=... OM_EMU_MODEL=E101 node fnprobe.mjs build/snap-probe.BIN state.json card/ out/ w:500 key:CUSTOM1 shot:a ...
// Env: TRACE, FAKELENS (below), SPEC (the spec whose _symbols to use; default data/specs/snap-probe.json). Steps: w:MS, key:NAME, hold:NAME:MS, shot:NAME, tag:HEX[:I] (print a u8 prm value), tag16:HEX (a u16 prm value).
// Printed per step: the Fn dispatcher's code, T_SNAP, the lens state pointer, the request posted to the lens task,
// the callback and every log_put / log_chg of the probe's events, and the label's text.
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { KEYS, press, release } = await imp('src/boot/e101keys.mjs');
const { buildFat16 } = await imp('src/boot/e101card.mjs');
const { R, D0, D1, D3, A0, A1, A2 } = await imp('src/boot/bootlab.mjs');

const [bin, stateFile, cardDir, out, ...steps] = process.argv.slice(2);
const sym = JSON.parse(fs.readFileSync(process.env.SPEC ?? 'data/specs/snap-probe.json', 'utf8'))._symbols;
const at = (k) => parseInt(sym[k], 16);
const fw = host.readBin(bin, 'E101');
const e = createE101({
  rom: fw.rom, blocks: fw.blocks, flashState: host.readState(stateFile), card: buildFat16(host.folderTree(cardDir)).img,
  rtc: host.rtcSeconds('2026-11-28T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
});
const probes = [];
const h = (v) => '0x' + (v >>> 0).toString(16);
const tagPtr = (hex, i = 0) => (e.r32(0x603A0E38 + 8 * (parseInt(hex, 16) >> 4) + 4) + Number(i)) >>> 0;
const EV = { 2310: 'snap_fn', 2311: 'snap_done', 2312: 'snap_obj', 2313: 'snap_lens', 2314: 'snap_av', 2315: 'snap_id' };
// TRACE=addr,addr,...: print each address when it runs (d0, a0)
for (const a of (process.env.TRACE ?? '').split(',').filter(Boolean)) {
  e.hook(parseInt(a, 16), 'trace', () => probes.push(`at ${a} d0 ${h(R[D0])} a0 ${h(R[A0])}`));
}
e.hook(0x7ECD7A76, 'fn-code', () => probes.push(`Fn dispatcher code ${R[D3] >>> 0}`));
e.hook(at('T_SNAP'), 'T_SNAP', () => probes.push('T_SNAP'));
// FAKELENS=1: the emulator has no lens, so lens_info_get(0) returns 0; this makes it return the lens state 0x604F657C
// so that the request is built and posted (the lens task's answer is not modelled)
e.hook(at('SNAP') + 8, 'lens', () => {
  if (process.env.FAKELENS) R[A0] = 0x604F657C;
  probes.push(`lens_info_get(0) = ${h(R[A0])}`);
});
e.hook(0x7E531C9F, 'lens-focus', () => {
  const q = R[A0] >>> 0;
  probes.push(`0x7E531C9F req ${h(q)}: cb ${h(e.r32(q))} cmd ${e.r16(q + 8)} value ${e.r32(q + 12)}`);
});
e.hook(0x7E51F98E, 'lens-post', () => {
  const m = R[A0] >>> 0;
  probes.push(`post msg ${h(m)}: type ${e.r16(m + 8)} +12 ${h(e.r16(m + 12))} +14 ${h(e.r16(m + 14))}`);
});
e.hook(at('CB'), 'CB', () => probes.push(`CB status ${h(R[D0])} reached ${e.r32((R[A0] >>> 0) + 52) | 0}`));
for (const [name, addr] of [['log_put', 0x7E4C9531], ['log_chg', 0x7E4C9514]]) {
  e.hook(addr, name, () => { const id = R[D0] & 0xffff; if (EV[id]) probes.push(`${name} ${EV[id]} ${R[D1] | 0} ${h(R[A0])}`); });
}
e.hook(0x7ED2D510, 'setText', () => {
  const lbl = R[A0] >>> 0, t = R[A1] >>> 0;
  let s = ''; for (let i = 0; i < 40; i++) { const c = e.r16(t + 2 * i); if (!c) break; s += String.fromCharCode(c); }
  if (/^D-?\d+ [FL]/.test(s)) probes.push(`label "${s}"`);
});
const run = (ms) => { const r = e.run({ maxLabMs: ms, maxMs: 600000 }); if (r.why !== 'labtime') { console.log('STOP', JSON.stringify(r)); process.exit(2); } };
fs.mkdirSync(out, { recursive: true });
run(1500);
for (const step of steps) {
  const f = step.split(':');
  if (f[0] === 'w') run(Number(f[1]));
  else if (f[0] === 'key' || f[0] === 'hold') {
    if (!KEYS[f[1]]) { console.log('unknown key', f[1]); process.exit(2); }
    press(e, f[1]); run(f[0] === 'hold' ? Number(f[2]) : 120); release(e, f[1]); run(400);
  } else if (f[0] === 'shot') host.writePng(path.join(out, f[1] + '.png'), compose(e));
  else if (f[0] === 'tag') { const p = tagPtr(f[1], f[2]); console.log(`tag 0x${f[1]}[${f[2] ?? 0}] = ${(e.r32(p & ~3) >>> (8 * (p & 3))) & 0xff}`); }
  else if (f[0] === 'tag16') { const p = tagPtr(f[1]); console.log(`tag 0x${f[1]} (u16 at ${h(p)}) = ${e.r16(p)}`); }
  else { console.log('unknown step', step); process.exit(2); }
  // keep the label lines short: only the last one of a step
  const lbl = probes.filter((p) => p.startsWith('label')), rest = probes.filter((p) => !p.startsWith('label'));
  const lines = rest.concat(lbl.length ? [`${lbl[lbl.length - 1]} (x${lbl.length})`] : []);
  if (lines.length) console.log(`[${step}] ` + lines.join(' | '));
  probes.length = 0;
}
console.log('done at lab ms', e.labMs().toFixed(0), '| errors', e.errLog.length, e.errLog.slice(-2).join(' ; '));
