// objlab.mjs: the lab check of 0x9489 objsync (usb-tools-6, MTP-OBJECTS.md). Run from the repository root:
//   E101_CARD=DIR emulator/emu-run build/usb-tools-6.BIN $PWD/experiments/2026-12-11-usb-live-view/scripts/objlab.mjs
// DIR: a card folder with DCIM/100OLYMP/ and one or more files in it.
// 1. Runs builder B 0x7F08993C (MTP) through a pad, as toolslab.mjs does: 0x9489 must be in the op list with no data
//    phase and its handler in segment 2.
// 2. objsync with no session (stock: no object list): answers 0x2019, sends no event.
// 3. OpenSession 0x7F09368A builds the object list; objsync without our live session (live_on 0): 0x2019, the list as
//    it was, no event.
// 4. live 3 (usb-tools-6) opens our session only: answers 0x2001, sets live_on, tells the factory responder of an
//    OpenSession (0x1002), does not call the PC link callback (no shooting) and leaves writes_off as it was.
// 5. With our session open, the shell makes a new folder DCIM/101OLYMP through the camera's own file system (the lab's
//    folder lister returns no files inside 100OLYMP, so a new folder stands in for a new photo; a file at that level is
//    not admitted by the scan's DCF filter). objsync answers 0x2001 with the first new handle and the number of new
//    nodes, the list holds the new folder under that handle, the nodes of before keep their handles and names, and the
//    event sender 0x7F08ECAF is called with 0x4002 once for each new handle. A second objsync adds nothing. live 0x200
//    ends the session (live_on 0, 0x1003 to the factory responder).
// Exit status 0 when every check passes. Research code.
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';

const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100;
const DB = 0xA06DFD98, LIVE_ON = 0xBF0EB7F4, POOL = 0xBDDD6000;
const e = createBoot({ blocksDir: process.env.BLOCKS });
const CALLPAD = PAD + 0x800;
e.wr(CALLPAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE]));
const labMs = () => e.m.devices.clock.t / 1e6;
const h = (x) => '0x' + (x >>> 0).toString(16);
let mode = 'shell', saved = null, stage = '', fails = 0, pad = PAD, entry = 0;
const rx = [];
const ok = (cond, what) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${what}`); if (!cond) fails++; };
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') { mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) }; R[A0] = REQ; R[A1] = RESP; R[A2] = entry; R[PC] = pad; return; }
  e.ret(rx.length ? 1 : 0);
});
e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
const events = [];
e.hook(0x7F08ECAF, 'EVENT', () => { events.push({ code: R[D0] & 0xFFFF, p1: R[D1] >>> 0 }); });
e.hook(0x7F08EAF5, 'SEND', () => e.ret(0));
let cb = null, notes = [];
e.hook(0x7ECE0A5F, 'PC-CALLBACK', () => { cb = { group: R[D0] >>> 0, status: R[D1] >>> 0 }; e.ret(0); });
e.hook(0x7F08D214, 'ADJ-NOTE', () => { notes.push(e.r16(R[A0])); e.ret(0); });
if (process.env.DIAG) {  // the scan's filter: each entry's name and depth, and its verdict
  const nm = (x) => Buffer.from(e.rd(x >>> 0, 12)).toString('latin1');
  e.hook(0x7F08A7E3, 'FILTER', () => console.log(`filter a0=${h(R[A0])} a1 ${nm(R[A1])} a0 ${nm(R[A0])} d0=${h(R[D0])} d1=${h(R[D1])} (20)=${e.r16(R[SP] + 20)} (24)=${e.r16(R[SP] + 24)}`));
  e.hook(0x7F08A821, 'FILTER-RET', () => console.log(`  -> ${h(R[D0])}`));
  e.hook(0x7F08FFF2, 'SCAN', () => console.log(`scan depth d1=${R[D1]} max a1=${R[A1]} handle d0=${R[D0]}`));
  e.hook(0x7F0958AB, 'LISTER', () => console.log(`lister path ${nm(R[A0])}${nm((R[A0] >>> 0) + 12)} d0=${h(R[D0])}`));
  e.hook(0x7F09007F, 'LISTER-RET', () => console.log(`  lister -> ${h(R[D0])}`));
  e.hook(0x7F090E7B, 'ENTRY', () => console.log(`entry a0 ${nm(R[A0])} d0=${h(R[D0])}`));
}
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 900000 });
const boot = run(3500);
ok(boot.why === 'labtime', `boot: ${boot.why} at ${h(boot.pc)}`);

const line = (text, ms = 8000) => {
  const c0 = e.console.length, t0 = labMs();
  for (const ch of text + '\r') rx.push(ch.charCodeAt(0));
  while (labMs() - t0 < ms) {
    e.stopReason = null;
    const r = run(100);
    if (r.why !== 'labtime' && r.why !== 'done') return `(lab stopped: ${r.why} at ${h(r.pc)})`;
    const out = e.console.slice(c0), at = out.indexOf(text);
    if (at >= 0 && out.indexOf('USR> ', at) >= 0) return out.slice(at + text.length).replace('USR> ', '').trim();
  }
  return '(no prompt)';
};
for (const ch of ':\r') rx.push(ch.charCodeAt(0));  // a bare ':' gives the console to U_SHELL (movlab.mjs)
run(1000);

// 1. builder B through a pad: `call BUILDER,[],4`, then DONE at PAD+7
const disp = (x, at) => (x - at) | 0;
{
  const d = disp(0x7F08993C, PAD);
  e.wr(PAD, Uint8Array.from([0xDD, d & 255, (d >> 8) & 255, (d >> 16) & 255, (d >>> 24) & 255, 0x00, 0x04, 0xCB, 0xCA, 0xFE]));
  e.hook(PAD + 7, 'DONE', () => { stage = 'done'; mode = 'shell'; R[SP] = saved.sp; R[MDR] = saved.mdr; e.ret(0); });
  stage = 'builder'; mode = 'pad'; pad = PAD;
  for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
}
ok(stage === 'done', 'builder B returned to the pad');
const nodes = {};
{
  const root = e.r32(0xA06DFC74) >>> 0;
  for (let n = e.r32(root + 12) >>> 0, k = 0; n && k < 200; n = e.r32(n + 12) >>> 0, k++)
    nodes[e.r16(n).toString(16)] = { phase: e.r16(n + 2), noSession: e.r16(n + 4), handler: e.r32(n + 8) >>> 0 };
}
const sync = nodes['9489'];
ok(sync && sync.phase === 0 && sync.noSession === 0 && sync.handler === 0x7EBF2280,
  `op 0x9489 in builder B's list: ${JSON.stringify(sync)}`);
if (!sync) { console.log('FAIL: no objsync'); process.exit(1); }

e.hook(CALLPAD + 2, 'DONE-CALL', () => { stage = 'done'; e.stopReason = 'done'; });
const call = (at, p1 = 0, p2 = 0, p3 = 0) => {
  for (let a = RESP; a < RESP + 64; a += 4) e.w32(a, 0xEEEEEEEE);
  for (let a = REQ; a < REQ + 64; a += 4) e.w32(a, 0);
  e.w32(REQ + 16, p1); e.w32(REQ + 20, p2); e.w32(REQ + 24, p3);
  e.stopReason = null;
  stage = 'call'; pad = CALLPAD; entry = at; mode = 'pad'; events.length = 0;
  for (let i = 0; i < 100 && stage !== 'done'; i++) run(100);
  const out = { done: stage === 'done', code: e.r16(RESP), count: e.r32(RESP + 12) >>> 0, p1: e.r32(RESP + 16) >>> 0, p2: e.r32(RESP + 20) >>> 0, events: events.slice() };
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell';
  return out;
};
const db = () => ({ mode: e.r16(DB), inUse: e.r16(DB + 8), count: e.r32(DB + 24) >>> 0, first: e.r32(DB + 32) >>> 0 });
const objects = () => {  // handle -> 8.3 name, from the node pool
  const d = db(), out = {};
  for (let i = 0; i < d.count + 64; i++) {
    const at = POOL + 48 * i, hnd = e.r32(at) >>> 0;
    if (hnd >= d.first && hnd < d.first + d.count) out[hnd] = Buffer.from(e.rd(at + 24, 11)).toString('latin1');
  }
  return out;
};

// 2. no session: stock has no object list (after one warm-up call, as toolslab.mjs: the lab's first call through the
// pad does not come back)
let r = call(sync.handler);
console.log(`lab warm-up call (not a check): 0x${r.code.toString(16)}`);
r = call(sync.handler);
ok(r.done && r.code === 0x2019 && r.count === 0 && r.events.length === 0, `objsync with no session: 0x${r.code.toString(16)}, events ${JSON.stringify(r.events)}`);

// 3. OpenSession, then objsync without live_on
r = call(0x7F09368A, 1);
const d0 = db(), before = objects();
ok(r.done && r.code === 0x2001 && d0.inUse === 1 && d0.mode === 0 && d0.count > 0,
  `OpenSession: 0x${r.code.toString(16)}, list ${JSON.stringify(d0)}, objects ${JSON.stringify(before)}`);
r = call(0x7F093B30, 0xFFFFFFFF, 0, 0);
console.log(`GetObjectHandles (all): 0x${r.code.toString(16)}, list ${JSON.stringify(db())}, objects ${JSON.stringify(objects())}`);
if (process.env.STOP_AFTER_OPEN) process.exit(0);
e.w32(LIVE_ON, 0);
r = call(sync.handler);
ok(r.done && r.code === 0x2019 && r.events.length === 0 && db().count === d0.count, `objsync without our live session: 0x${r.code.toString(16)}, list ${JSON.stringify(db())}`);

// 4. live 3
const LIVE = nodes['9487'].handler, WRITES_OFF = LIVE_ON + 8;
e.w32(WRITES_OFF, 5);
cb = null; notes = [];
r = call(LIVE, 3);
ok(r.done && r.code === 0x2001 && e.r32(LIVE_ON) === 1 && cb === null && e.r32(WRITES_OFF) === 5 && notes.join() === String(0x1002),
  `live 3: 0x${r.code.toString(16)}, live_on ${e.r32(LIVE_ON)}, PC callback ${JSON.stringify(cb)}, writes_off ${e.r32(WRITES_OFF)}, notes ${notes.map(h)}`);
e.w32(WRITES_OFF, 0);

// 5. a new folder, objsync
for (const l of ['file cd /DCIM', 'file mkdir 101OLYMP', 'file ls -l']) console.log(`> ${l}\n${line(l)}`);
r = call(sync.handler);
const d1 = db(), after = objects();
const added = Object.entries(after).filter(([k, v]) => before[k] !== v);
ok(r.done && r.code === 0x2001 && r.count === 2 && r.p2 === added.length && r.p2 >= 1 && d1.count === d0.count + r.p2,
  `objsync after a new folder: 0x${r.code.toString(16)}, parameters ${r.count}: first new ${r.p1}, added ${r.p2}; list ${JSON.stringify(d1)}`);
ok(added.length >= 1 && Number(added[0][0]) === r.p1 && added.some(([, v]) => v.startsWith('101OLYMP')), `the new nodes: ${JSON.stringify(added)}`);
ok(Object.entries(before).every(([k, v]) => after[k] === v), 'the nodes of before keep their handles and names');
ok(r.events.length === added.length && r.events.every((ev, n) => ev.code === 0x4002 && ev.p1 === Number(added[n][0])),
  `ObjectAdded sent: ${JSON.stringify(r.events)}`);
r = call(sync.handler);
ok(r.done && r.code === 0x2001 && r.p2 === 0 && r.events.length === 0 && db().count === d1.count, `objsync again: 0x${r.code.toString(16)}, added ${r.p2}, events ${r.events.length}`);
notes = [];
r = call(LIVE, 0x200);
ok(r.done && r.code === 0x2001 && e.r32(LIVE_ON) === 0 && notes.join() === String(0x1003), `live 0x200: 0x${r.code.toString(16)}, live_on ${e.r32(LIVE_ON)}, notes ${notes.map(h)}`);
r = call(sync.handler);
ok(r.done && r.code === 0x2019 && r.events.length === 0, `objsync after the session ended: 0x${r.code.toString(16)}`);
if (e.card) console.log(`card: ${e.card.reads} blocks read, ${e.card.writes} written`);
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
