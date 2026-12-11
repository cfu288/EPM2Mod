// ramlab.mjs: the RAM test of the USB live view plan, in the boot lab. Run from the repository root:
//   E101_CARD=DIR emulator/emu-run IMAGE $PWD/experiments/2026-12-11-usb-live-view/scripts/ramlab.mjs BLOB
// DIR holds EPM2RAM.BIN (the blob that ramtools.s makes); BLOB is the same file on the computer, the reference.
// 1. Boots the image and types on the shell console (as the USB shell runs them): `file cd /`, then
//    `file memload EPM2RAM.BIN 7f092180 300` and `file memload EPM2RAM.BIN 7f092180 512`; after each it reports
//    which bytes of 0x7F092000-0x7F092600 changed (is memload byte-exact or sector-wide?).
// 2. Runs builder A 0x7F089754 (the op list of a Storage connection) through a pad and walks the list from the
//    root *(0xA06DFC74): the nodes of 0x9124, 0x9119 and 0x9121 must point at the blob's three entries.
// 3. Calls the blob's entries with `calls`, as the dispatcher does (0x7F08ED72), with the send 0x7F08EAF5 stood in
//    for (the lab has no USB device), and checks each answer and what would be sent.
// Exit status 0 when every check passes.
import fs from 'node:fs';
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';

const blob = new Uint8Array(fs.readFileSync(process.argv[2]));
const BASE = 0x7F092180, LO = 0x7F092000, HI = 0x7F092600;
const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100;
const e = createBoot({ blocksDir: process.env.BLOCKS });
// The handler pad, written before the boot: a pad written later into a page the lab had already decoded ran its
// old (zero) bytes the first time.
const CALLPAD = PAD + 0x800;
e.wr(CALLPAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE]));
const rx = [];
let mode = 'shell', sent = null, saved = null, stage = '', fails = 0, pad = PAD, pads = 0, entry = 0;
const ok = (cond, what) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${what}`); if (!cond) fails++; };
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') { mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) }; R[A0] = REQ; R[A1] = RESP; R[A2] = entry; R[PC] = pad; return; }
  e.ret(rx.length ? 1 : 0);
});
e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
e.hook(0x7F08EAF5, 'SEND', () => { sent = { ptr: R[A0] >>> 0, chunk: R[D0] >>> 0, total: R[D1] >>> 0 }; e.ret(0); });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const labMs = () => e.m.devices.clock.t / 1e6;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
run(3000);

const line = (text) => {
  const c0 = e.console.length, t0 = labMs();
  for (const ch of text + '\r') rx.push(ch.charCodeAt(0));
  while (labMs() - t0 < 5000) {
    run(100);
    const out = e.console.slice(c0), at = out.indexOf(text);
    if (at >= 0 && out.indexOf('USR> ', at) >= 0) return out;
  }
  return null;
};
const snap = () => Uint8Array.from(e.rd(LO, HI - LO));
const changed = (a, b) => { const out = []; for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) out.push(LO + i); return out; };
const span = (xs) => xs.length ? `${xs.length} bytes, 0x${xs[0].toString(16)}-0x${xs[xs.length - 1].toString(16)}` : 'none';

// 1. memload
const stock = snap();
for (const ch of ':\r') rx.push(ch.charCodeAt(0));  // a bare ':' passes the console's lines to U_SHELL, the shell that USB op 0x902B runs
run(1000);
console.log('cd:', JSON.stringify(line('file cd /')?.trim()));
const t300 = line('file memload EPM2RAM.BIN 7f092180 300');
console.log('memload 300:', JSON.stringify(t300?.trim()));
const a300 = changed(stock, snap());
console.log('changed after LEN 300:', span(a300));
const t512 = line('file memload EPM2RAM.BIN 7f092180 512');
console.log('memload 512:', JSON.stringify(t512?.trim()));
const now = snap(), a512 = changed(stock, now);
console.log('changed after LEN 512:', span(a512));
ok(Buffer.from(now.subarray(BASE - LO, BASE - LO + 512)).equals(Buffer.from(blob)), 'RAM 0x7F092180-0x7F092380 equals the blob');
ok(a512.every((a) => a >= BASE && a < BASE + 512), 'no byte outside 0x7F092180-0x7F092380 changed');

// 2. builder A through a pad: call 0x7F089754,[a2],8, then the DONE hook at PAD+7
const disp = (x, at) => (x - at) | 0;
// A pad's end: back to the shell's RX status call as if it had answered 0, so the lab runs on as before. Each pad
// is new code at a new address: the lab keeps decoded instructions of code it ran (or decoded) before.
const newPad = (bytes) => {
  pad = PAD + 0x40 * pads++;
  e.wr(pad, Uint8Array.from([...bytes(pad), 0xCA, 0xFE]));  // `bra .` ends the lab's decoded block: the next pad's bytes are never decoded early
  e.hook(pad + 7, 'DONE', () => { stage = 'done'; mode = 'shell'; R[SP] = saved.sp; R[MDR] = saved.mdr; e.ret(0); });
};
newPad((at) => { const d = disp(0x7F089754, at); return [0xDD, d & 255, (d >> 8) & 255, (d >> 16) & 255, (d >>> 24) & 255, 0x20, 0x08, 0xCB]; });
stage = 'builder';
mode = 'pad';
for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
ok(stage === 'done', 'builder A returned to the pad');
const root = e.r32(0xA06DFC74) >>> 0;
const nodes = {};
for (let n = e.r32(root + 12) >>> 0, k = 0; n && k < 100; n = e.r32(n + 12) >>> 0, k++)
  nodes[e.r16(n).toString(16)] = { node: n, phase: e.r16(n + 2), handler: e.r32(n + 8) >>> 0 };
console.log('list root', root.toString(16), Object.keys(nodes).length, 'nodes');
for (const [op, at, phase] of [['9124', 0x7F092180, 1], ['9119', 0x7F092274, 2], ['9121', 0x7F092322, 0]]) {
  const v = nodes[op];
  ok(v && v.handler === at && v.phase === phase, `op 0x${op}: handler 0x${v?.handler.toString(16)}, phase ${v?.phase}`);
}
ok(!nodes['9484'], 'no op 0x9484 in stock builder A (the RAM test uses 0x9124)');

// 3. the entries, called as the dispatcher calls them
// One pad for every handler call, written once: `calls (a2)` as the dispatcher has it at 0x7F08ED72, then the end.
// The lab keeps decoded code, so the pad's bytes never change; each call only sets a2 (the entry), a0 and a1.
// As getversions.mjs (usb-update) does: stop the lab at the pad's end, then put every register back, so the lab
// goes on from where it stopped.
e.hook(CALLPAD + 2, 'DONE-CALL', () => { stage = 'done'; e.stopReason = 'done'; });
let entered = 0;
e.hook(0x7F092180, 'PEEK-IN', () => { entered++; });
const call = (at, p1, p2) => {
  for (let a = RESP; a < RESP + 64; a += 4) e.w32(a, 0xEEEEEEEE);
  for (let a = REQ; a < REQ + 64; a += 4) e.w32(a, 0);
  e.w32(REQ + 16, p1); e.w32(REQ + 20, p2);
  sent = null; stage = 'call';
  pad = CALLPAD; entry = at; mode = 'pad';  // the S_SHELL task's RX status call jumps to the pad (as getversions.mjs)
  for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
  const out = { done: stage === 'done', code: e.r16(RESP), count: e.r32(RESP + 12) >>> 0, sent };
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];  // back at the RX status call
  mode = 'shell';
  return out;
};
// In two runs on 2026-12-11 the first call through the pad after the builder never reached its entry, and every
// later call did. The run's result shows whether that is the lab: one call is made first and only printed.
const w = call(0x7F092322, 0, 0);
console.log(`lab warm-up call (not a check): answer 0x${w.code.toString(16)}, entered ${entered}`);
const PEEK = 0x7F092180, cases = [
  ['code at 0xBE421020, 64 B', 0xBE421020, 64, 0x2001, true],
  ['a video page, 0xBD73E000, 0x180000 B', 0xBD73E000, 0x180000, 0x2001, true],
  ['odd address', 0xBE421021, 64, 0x201D, false],
  ['cached address 0x7E421020', 0x7E421020, 64, 0x201D, false],
  ['address below 0x80000000', 0x00001000, 64, 0x201D, false],
  ['length 0', 0xBE421020, 0, 0x201D, false],
  ['length 0x200001', 0xBE421020, 0x200001, 0x201D, false],
  ['range past 0xC0000000', 0xBFFFFFF0, 0x20, 0x201D, false],
];
for (const [what, adr, len, want, sends] of cases) {
  const r = call(PEEK, adr, len);
  const good = r.done && r.code === want && r.count === 0 && (sends ? r.sent && r.sent.ptr === adr && r.sent.total === len && r.sent.chunk === len : r.sent === null);
  ok(good, `peek ${what}: answer 0x${r.code.toString(16)}, sent ${JSON.stringify(r.sent)}${r.done ? '' : ' (the pad did not end)'}`);
  if (sends && what.startsWith('code')) {
    const a = Buffer.from(e.rd(0x7E421020, 64)), b = Buffer.from(e.rd(adr, 64));
    ok(a.equals(b), 'the uncached view 0xBE421020 holds the bytes of 0x7E421020');
  }
}
for (const [what, entry] of [['0x9119 entry', 0x7F092274], ['0x9121 entry', 0x7F092322]]) {
  const r = call(entry, 0, 0);
  ok(r.done && r.code === 0x2005 && r.count === 0 && r.sent === null, `${what}: answer 0x${r.code.toString(16)}`);
}
console.log(`peek entered ${entered} times`);
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
