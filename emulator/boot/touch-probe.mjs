// touch-probe.mjs BIN STATE_IN STEP...: the boot lab with a touch on the mode screen
// (experiments/2026-12-10-myset-touch/NOTES.md section 3).
// STATE_IN '-' is an empty settings store; STATE_OUT=file saves the settings at the end.
// Steps: w:MS, key:NAME (press, 120 ms, release, 400 ms), shot:FILE.png, tag:HEX (u8 prm value), mem:HEXADDR:LEN,
//   touch:CODE:X:Y  the press of a touch on the mode screen: the press point (X, Y) goes where the touch listener
//                   stores it (the touch panel object *(0x602B5EB4) +26, +28, as 0x7ECED894 does), then the next
//                   UP key's call of its state slot 0x7EDB2AC0 enters the touch slot 0x7EDB3239 instead, with a1 =
//                   CODE: the call that event 0x9A45 makes (the press handler 0x7EDDEB3C posts it with the place's
//                   code). The tap that ends a touch posts OK: the step after it is key:OK.
//   logon           TOUCH's test of the Debug Log's switch (`movbu (PST+2),dN` at each address of LOGAT, default
//                   myset-panel-13's TOUCH 0x7E799643 and SHOWL 0x7E7996B3) reads On, so its record reaches log_put (the lab has no card for the row)
//   dump:FILE       the user plane, the working set (2 planes) and the 9 Myset banks as JSON
//   slots           print which of the state's slot functions run (a check that UP reaches 0x7EDB2AC0)
// Prints: each touch's redirect, `tag` values, and `log myset_touch` / `log myset_label` / `log myset_list` /
//   `log myset_mode` lines (log_put with 2831 / 2832 / 2833 / 2817).
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { KEYS, press, release } = await imp('src/boot/e101keys.mjs');
const { R, PC, D0, D1, A0, A1 } = await imp('src/boot/bootlab.mjs');

const [bin, stateFile, ...steps] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const e = createE101({
  rom: fw.rom, blocks: fw.blocks, flashState: stateFile === '-' ? null : host.readState(stateFile), card: null,
  rtc: host.rtcSeconds('2026-12-03T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
});
const h = (v) => '0x' + (v >>> 0).toString(16);
const tagPtr = (hex) => e.r32(0x603A0E38 + 8 * (parseInt(hex, 16) >> 4) + 4) >>> 0;
const u8 = (a) => (e.r32(a & ~3) >>> (8 * (a & 3))) & 0xff;
const UP_SLOT = 0x7EDB2AC0, TOUCH_SLOT = 0x7EDB3239, TPNL = 0x602B5EB4;
const SLOTS = [0x7EDB2AC0, 0x7EDB2ADB, 0x7EDB2AF8, 0x7EDB2B15, 0x7EDB2B32, 0x7EDB2BDD, 0x7EDB2C0F, 0x7EDB2C54, 0x7EDB2C7D, 0x7EDB3239];
// the stand-in for start check 15 (experiments/2026-12-04-myset-latch/NOTES.md section 1), as lab.sh sets it
e.hook(0x7ECD1D9F, 'check15', () => { R[D0] = 1; });
let armed = null, slots = false, logon = false;
const out = [];
e.hook(UP_SLOT, 'touch-inject', () => {
  if (slots) out.push(`slot ${h(UP_SLOT)}`);
  if (armed === null) return;
  R[A1] = armed; R[PC] = TOUCH_SLOT; out.push(`touch: slot ${h(UP_SLOT)} -> ${h(TOUCH_SLOT)} with a1 = ${armed}`); armed = null;
});
for (const a of SLOTS.slice(1)) e.hook(a, 'slot', () => { if (slots) out.push(`slot ${h(a)} a1 ${R[A1] | 0}`); });
// log_put of log-menu (the third entry): print myset_touch records (d0 = 2831, d1 = arg0, a0 = arg1)
e.hook(0x7E4C9531, 'log', () => {
  const w = R[D1] >>> 0, t = R[A0] >>> 0;
  if ((R[D0] & 0xffff) === 2832) { out.push(`log myset_label shown ${w & 255} mode ${(w >> 8) & 255}`); return; }
  if ((R[D0] & 0xffff) === 2833) { out.push(`log myset_list mode ${w & 255} entry ${(w >> 8) & 255} current ${(w >> 16) & 255} rows ${w >>> 24} mysets ${h(t)}`); return; }
  if ((R[D0] & 0xffff) === 2817) { out.push(`log myset_mode dial ${w & 255} last ${(w >> 8) & 255}`); return; }
  if ((R[D0] & 0xffff) !== 2831) return;
  out.push(`log myset_touch result ${w & 255} code ${(w >> 8) & 255} cell ${(w >> 16) & 255} rows ${w >>> 24} y ${t & 0xffff} mysets ${h((t >> 16) & 255)} mode ${t >>> 24}`);
});
// TRACE=addr,...: print d0 d1 d2 a0 a1 when the address runs
for (const a of (process.env.TRACE ?? '').split(',').filter(Boolean)) e.hook(parseInt(a, 16), 'trace', () => out.push(`${a}: d0 ${h(R[D0])} d1 ${h(R[D1])} d2 ${h(R[2])} a0 ${h(R[A0])} a1 ${h(R[A1])}`));
const logTest = [0xfc, null, 0x42, 0xd0, 0x4f, 0xbe];   // movbu (0xBE4FD042),dN (0xA8 + N)
for (const at of (process.env.LOGAT ?? '7E799643,7E7996B3').split(',').map((x) => parseInt(x, 16)))
  e.hook(at + 6, 'logon', () => {
    const n = u8(at + 1) - 0xa8;
    if (logon && n >= 0 && n < 4 && logTest.every((b, i) => b === null || u8(at + i) === b)) R[n] = 1;
  });
const run = (ms) => { const r = e.run({ maxLabMs: ms, maxMs: 600000 }); if (r.why !== 'labtime') { console.log('STOP', JSON.stringify(r), 'pc', h(r.pc ?? 0)); process.exit(2); } };
run(Number(process.env.BOOTMS ?? 1500));
for (const step of steps) {
  const f = step.split(':');
  if (f[0] === 'w') run(Number(f[1]));
  else if (f[0] === 'key') {
    if (!KEYS[f[1]]) { console.log('unknown key', f[1]); process.exit(2); }
    press(e, f[1]); run(120); release(e, f[1]); run(400);
  } else if (f[0] === 'touch') {
    const p = e.r32(TPNL) >>> 0;
    if (p === 0) { console.log('touch: the touch panel object is not made (0x602B5EB4 = 0)'); process.exit(2); }
    e.wr(p + 26, new Uint8Array([Number(f[2]) & 255, Number(f[2]) >> 8, Number(f[3]) & 255, Number(f[3]) >> 8]));
    armed = Number(f[1]);
    press(e, 'UP'); run(120); release(e, 'UP'); run(400);
    if (armed !== null) { console.log('touch: UP did not reach the slot 0x7EDB2AC0'); process.exit(2); }
  } else if (f[0] === 'slots') slots = true;
  else if (f[0] === 'logon') logon = true;
  else if (f[0] === 'dump') {   // dump:FILE: the user plane (0x8B54), the working set (0x8B64, 2 planes) and the Myset banks (0x85D4, 9 x 2 planes) as JSON
    const rd = (tag, n) => { const p = tagPtr(tag); return Array.from({ length: n }, (_, i) => e.r32(p + 4 * i) | 0); };
    fs.writeFileSync(f[1], JSON.stringify({ user: rd('8b54', 701), work: rd('8b64', 1402), banks: rd('85d4', 9 * 1402) }));
  }
  else if (f[0] === 'shot') host.writePng(f[1], compose(e));
  else if (f[0] === 'tag') console.log(`tag 0x${f[1]} = ${u8(tagPtr(f[1]))}`);
  else if (f[0] === 'mem') {
    const a = parseInt(f[1], 16), n = Number(f[2]); let s = '';
    for (let i = 0; i < n; i++) s += u8(a + i).toString(16).padStart(2, '0') + ' ';
    console.log(`mem ${h(a)}: ${s}`);
  } else { console.log('unknown step', step); process.exit(2); }
  if (out.length) console.log(`[${step}] ` + out.join(' | '));
  out.length = 0;
}
if (process.env.STATE_OUT) host.writeState(process.env.STATE_OUT, e.flashStateDoc());
