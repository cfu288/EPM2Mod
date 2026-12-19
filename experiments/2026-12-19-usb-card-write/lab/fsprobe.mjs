// fsprobe.mjs: the camera's file routines called straight from the boot lab, with no EPM2Mod code in the path, to
// find why a sequence of card writes fails. Run from the repository root with a card folder:
//   E101_CARD=DIR emulator/emu-run IMAGE.BIN $PWD/experiments/2026-12-19-usb-card-write/lab/fsprobe.mjs PLAN
// PLAN: steps separated by ';': `w PATH SIZE [PIECE]` (remove, open "w", write SIZE bytes in PIECE pieces, close),
// `m PATH` (mkdir), `r` (read every written file back from the card image and compare), `t MS` (lab time).
// Each call runs from the S_SHELL task through a pad, as cardlab.mjs calls the handler.
import { randomBytes } from 'node:crypto';
import { createBoot, listFat } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A3, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';

const PAD = 0x14000, STR = 0x15800, BUF = 0x608F3200;
const F = { open: [0x7E5C52DC, 20], write: [0x7E5C5339, 24], close: [0x7E5C5308, 12], remove: [0x7E5C53D8, 12],
  mkdir: [0x7E5C5407, 16] };
const e = createBoot({ blocksDir: process.env.BLOCKS });
let mode = 'shell', saved = null, stage = '', regs = {};
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') { mode = 'busy'; saved = Array.from(R); for (const [k, v] of Object.entries(regs)) R[k] = v; R[PC] = PAD; return; }
  e.ret(0);
});
e.hook(PAD + 7, 'DONE', () => { stage = 'done'; e.stopReason = 'done'; });
// RING=1: the deferred-call runner 0x7E45F2A2 counts its entries once (0x7E45F2B4); an entry posted while it runs (a
// lab completion posted from inside a callback) waits for the next interrupt. With RING=1 the runner runs again at its
// `ret` (0x7E45F2D5) while entries are left, as a new interrupt would run them at once on the camera
let reruns = 0;
if (process.env.RING) e.hook(0x7E45F2D5, 'RING-AGAIN', () => {
  const ring = R[A3] >>> 0;
  if (((e.r32(ring + 384) - e.r32(ring + 388)) & 31) !== 0) { reruns++; R[A0] = ring; R[PC] = 0x7E45F2A2; }
});
// CB=1: every call of the driver's completion handlers with a status other than 0 (who called, the status)
const cbs = [];
if (process.env.CB) for (const [at, nm] of [[0x7E5CDBFF, 'data-done'], [0x7E5CDCDA, 'status-done']])
  e.hook(at, nm, () => { if ((R[D0] & 0xFFFF) !== 0) cbs.push(`${nm} d0 ${(R[D0] & 0xFFFF).toString(16)} from ${(R[MDR] >>> 0).toString(16)} t ${e.labMs().toFixed(1)}`); });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
run(Number(process.env.BOOTMS || 6000));
// every card command of the probe and the model's answer (the model logs 300 commands; this keeps them all)
const sdTrace = [];
const sdCmd = e.sdCmd;
e.sdCmd = (c, host) => {
  const w = e.r32(c + 36), arg = e.r32(c + 40) >>> 0, count = e.r32(c + 64), type = e.r16(c + 14);
  const st = sdCmd(c, host);
  sdTrace.push(`${process.env.RECS ? Buffer.from(e.rd(c, 96)).toString("hex") + " " : ""}${host === undefined ? "async " : ""}t${type} CMD${w & 63}${(w & 0xC0) === 0x40 ? 'A' : ''} ${arg.toString(16)} x${count} -> ${st.toString(16)} r1 ${(e.r32(c + 44) >>> 0).toString(16)}`);
  return st;
};
const call = (name, r) => {
  const [fn, imm] = F[name], d = (fn - PAD) | 0;
  e.wr(PAD, Uint8Array.from([0xDD, d & 255, (d >> 8) & 255, (d >> 16) & 255, (d >>> 24) & 255, 0x00, imm, 0xCB, 0xCA, 0xFE]));
  for (let k = 0; k < 3; k++) {
    regs = r; stage = 'call'; mode = 'pad';
    for (let i = 0; i < 3000 && stage !== 'done'; i++) run(20);
    const out = { d0: R[D0] >>> 0, a0: R[A0] >>> 0, done: stage === 'done' };
    if (stage === 'done') { for (let j = 0; j < saved.length; j++) R[j] = saved[j]; mode = 'shell'; return out; }
    mode = 'shell';
  }
  return { done: false };
};
const str = (s, at = STR) => { e.wr(at, Buffer.from(s + '\0', 'latin1')); return at; };
const written = new Map();
let shown = 0;
let errs = 0;
const consoleNew = () => {
  const c = e.console.slice(shown); shown = e.console.length;
  const n = (e.errLog || []).slice(errs); errs = (e.errLog || []).length;
  return `${c.trim()} [card w${e.card.writes} r${e.card.reads}${n.length ? ' errors ' + JSON.stringify(n) : ''}]`;
};
for (const step of (process.argv[2] || '').split(';').map((s) => s.trim()).filter(Boolean)) {
  const [op, path, a, b] = step.split(/\s+/);
  if (op === 'm') { const r = call('mkdir', { [A0]: str(path), [D0]: 0 }); console.log(`mkdir ${path}: ${r.d0 | 0} ${consoleNew()}`); continue; }
  if (op === 't') { run(Number(path)); continue; }
  if (op === 'r') {
    for (const [p, data] of written) {
      const f = listFat(e.card.img).find((x) => x.path.toUpperCase() === '/' + p.slice(3).replaceAll('\\', '/'));
      console.log(`${f && Buffer.from(f.data()).equals(data) ? 'PASS' : 'FAIL'} read back ${p}: ${f ? f.size : 'missing'} of ${data.length} B`);
    }
    continue;
  }
  const size = Number(a), piece = Number(b || 16384), data = randomBytes(size);
  sdTrace.length = 0;
  const rm = call('remove', { [A0]: str(path) });
  const o = call('open', { [A0]: str(path), [A1]: str('w', STR + 0x100) });
  const h = o.a0;
  let total = 0, notes = [];
  if (h) {
    for (let off = 0; off < size; off += piece) {
      const n = Math.min(piece, size - off);
      e.wr(BUF, data.subarray(off, off + n));
      const w = call('write', { [A0]: BUF, [D0]: 1, [D1]: n, [A1]: h });
      total += w.d0;
      if (w.d0 !== n) { notes.push(`short at ${off}: ${w.d0}`); break; }
    }
    const c = call('close', { [A0]: h });
    notes.push(`close ${c.d0 | 0}`);
  }
  written.set(path, data);
  if (process.env.TRACE) console.log('  sd: ' + sdTrace.slice(-Number(process.env.TRACE)).join(' | '));
  if (process.env.RING) console.log(`  runner again: ${reruns}`);
  if (process.env.CB) { console.log('  callbacks: ' + cbs.slice(0, 12).join(' | ')); cbs.length = 0; }
  console.log(`write ${path}: remove ${rm.d0 | 0}, handle ${h.toString(16)}, ${total}/${size} B, ${notes.join(', ')} ${consoleNew()}`);
}
