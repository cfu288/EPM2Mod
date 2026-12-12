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
// 5. objsync's rule at every call: the handles and nodes of before stay as they were, and each node it adds gets a
//    handle above every handle seen and one ObjectAdded. Then: the list holds the card's three files and not its empty
//    one; objsync waits (0x2019) while a movie writes to the card; it answers 0x2002 with no end marker in 9,000
//    slots; DeleteObject of the first file clears that slot only; the last file taken out of the list comes back
//    under a new handle, and the deleted and taken-out handles are not used again. live 0x200 ends the session.
// The card folder: DCIM/100OLYMP/ with P1010001.JPG, P1010002.JPG, PB130001.ORF and an empty P1010003.JPG.
// Exit status 0 when every check passes. Research code.
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';

const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100;
const DB = 0xA06DFD98, LIVE_ON = 0xBF0EB7F4, WRITES_OFF = 0xBF0EB7FC, POOL = 0xBDDD6000;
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
if (process.env.DIAG2) {  // the database open's arguments, from OpenSession and from objsync
  e.hook(0x7F08FA0B, 'DB-OPEN', () => console.log(`db open d0=${h(R[D0])} d1=${h(R[D1])} a0=${h(R[A0])} a1=${h(R[A1])} ` +
    `stack ${[36, 40, 44].map((o) => h(e.r32(R[SP] + o)))} from ${h(R[MDR])}`));
  e.hook(0x7F08FFF2, 'SCAN', () => console.log(`  scan depth ${R[D1]} handle ${R[D0]} count ${e.r32(0xA06DFDB0)}`));
  e.hook(0x7F090E7B, 'ENTRY', () => console.log(`  entry ${Buffer.from(e.rd(R[A0] >>> 0, 12)).toString('latin1')}`));
  e.hook(0x7F08FA34, 'DB-OPEN-RET', () => console.log(`  db open -> ${h(R[D0])} count ${e.r32(0xA06DFDB0)}`));
  e.hook(0x7F08FA48, 'DB-CLOSE-RET', () => console.log(`db close: in use ${e.r16(0xA06DFDA0)} count ${e.r32(0xA06DFDB0)}`));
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
ok(sync && sync.phase === 0 && sync.noSession === 0 && sync.handler >= 0x7EBF2280 && sync.handler < 0x7EBF2512,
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
if (process.env.STOP_AFTER_OPEN) { for (let n = 0; n < 8; n++) console.log(`slot ${n}: ${Array.from({ length: 12 }, (_, w) => h(e.r32(POOL + 48 * n + 4 * w))).join(' ')}`); process.exit(0); }
e.w32(LIVE_ON, 0);
r = call(sync.handler);
ok(r.done && r.code === 0x2019 && r.events.length === 0 && db().count === d0.count, `objsync without our live session: 0x${r.code.toString(16)}, list ${JSON.stringify(db())}`);

// 4. live 3
const LIVE = nodes['9487'].handler;
e.w32(WRITES_OFF, 5);
cb = null; notes = [];
r = call(LIVE, 3);
ok(r.done && r.code === 0x2001 && e.r32(LIVE_ON) === 1 && cb === null && e.r32(WRITES_OFF) === 5 && notes.join() === String(0x1002),
  `live 3: 0x${r.code.toString(16)}, live_on ${e.r32(LIVE_ON)}, PC callback ${JSON.stringify(cb)}, writes_off ${e.r32(WRITES_OFF)}, notes ${notes.map(h)}`);
e.w32(WRITES_OFF, 0);

// 5. objsync's rule, checked at every call: the handles and nodes of before stay as they were (none shifted, none
// reused), and each node it adds gets a handle above every handle seen so far and one ObjectAdded. The lab's folder
// lister returns no entries on some calls (OpenSession's too), so the first calls add the files OpenSession missed.
const MARK = 0xDEADDEAD, MOV_STATE = 0xA05B03D0;
const nodesNow = () => {  // handle -> size|cluster|name, from slot 1 to the end marker
  const d = db(), out = {};
  for (let n = 1; n < 9000; n++) {
    const at = POOL + 48 * n, hnd = e.r32(at) >>> 0;
    if (hnd === MARK) break;
    if (hnd) out[hnd] = `${e.r32(at + 16) >>> 0}|${e.r32(at + 20) >>> 0}|${Buffer.from(e.rd(at + 24, 11)).toString('latin1')}`;
  }
  return out;
};
let seenTop = Math.max(...Object.keys(nodesNow()).map(Number));
const gone = new Set();
const sync1 = (what) => {
  const prev = nodesNow(), t = call(sync.handler), now = nodesNow();
  const added = Object.keys(now).map(Number).filter((k) => !(k in prev));
  const strip = (v) => v && v.replace(/\|\d+\|/, "|"); // cluster and name: the size may follow the card
  const kept = Object.entries(prev).every(([k, v]) => strip(now[k]) === strip(v));
  const evs = t.events.map((ev) => ev.p1);
  const good = t.code === 0x2001
    ? kept && added.every((k) => k > seenTop && !gone.has(k)) && JSON.stringify(evs) === JSON.stringify(added) &&
      t.p2 === added.length && (added.length === 0 || t.p1 === added[0]) && t.events.every((ev) => ev.code === 0x4002)
    : JSON.stringify(now) === JSON.stringify(prev) && evs.length === 0;
  ok(t.done && good, `${what}: 0x${t.code.toString(16)}, ${Object.keys(prev).length} -> ${Object.keys(now).length} nodes, ` +
    `added ${JSON.stringify(added)} (first ${t.p1}, ${t.p2}), events ${JSON.stringify(evs)}, handles of before kept ${kept}`);
  if (added.length) seenTop = Math.max(seenTop, ...added);
  return { t, now };
};
let full = null;
for (let k = 1, run1 = null; k <= 10; k++) {
  const { now } = sync1(`objsync ${k} (until the list holds the card)`);
  if (run1 && JSON.stringify(now) === JSON.stringify(run1) && Object.keys(now).length >= 5) { full = now; break; }
  run1 = now;
}
ok(full !== null && !Object.values(full ?? {}).some((v) => v.endsWith('P1010003JPG')),
  `the list holds the card, without the empty file: ${JSON.stringify(full)}`);
// a movie that writes to the card: objsync waits
const movState = e.r32(MOV_STATE);
e.w32(MOV_STATE, 6); e.w32(WRITES_OFF, 0);
r = call(sync.handler);
ok(r.done && r.code === 0x2019 && r.events.length === 0, `objsync while a movie writes to the card: 0x${r.code.toString(16)}`);
e.w32(WRITES_OFF, 1);
sync1('objsync while a movie records with the card writes off');
e.w32(WRITES_OFF, 0); e.w32(MOV_STATE, movState);
// a list too long for the scan's half: no end marker in the first 9,000 slots
const end = Object.keys(full).length;  // no removed slots yet: the marker is in the slot after the last node
let markAt = 0;
for (let n = 1; n < 9000; n++) if ((e.r32(POOL + 48 * n) >>> 0) === MARK) { markAt = POOL + 48 * n; break; }
e.w32(markAt, 0x12345678);
r = call(sync.handler);
e.w32(markAt, MARK);
ok(r.done && r.code === 0x2002 && r.events.length === 0 && JSON.stringify(nodesNow()) === JSON.stringify(full),
  `objsync with no end marker in the first 9000 slots: 0x${r.code.toString(16)}, the list as it was (${end} nodes)`);
// DeleteObject on the first file (stock): its slot is cleared and its handle is not used again
const files = Object.entries(full).filter(([, v]) => /JPG|ORF/.test(v)).map(([k]) => Number(k));
const DELETE = nodes['100b'].handler;
r = call(DELETE, files[0], 0);
const afterDelete = nodesNow();
gone.add(files[0]);
console.log(`DeleteObject ${files[0]}: 0x${r.code.toString(16)}, list ${JSON.stringify(afterDelete)}`);
ok(!(files[0] in afterDelete) && files.slice(1).every((k) => afterDelete[k] === full[k]),
  `DeleteObject removed handle ${files[0]} and kept the others where they were (stock leaves a removed slot)`);
// card order [A removed, B, C]: B taken out of the list, as if a photo had been written into a slot before C since.
// First a movie starts writing during the scan: nothing is added. Then B comes back under a new handle and C keeps its.
const mid = files[1], cFile = files[2], midAt = POOL + 48 * (mid - db().first + 1);
e.wr(midAt, new Uint8Array(48));
e.w32(DB + 24, db().count - 1);
gone.add(mid);
let armed = true;
e.hook(0x7F08FA34, 'MOVIE-DURING-SCAN', () => { if (armed) { e.w32(MOV_STATE, 6); e.w32(WRITES_OFF, 0); } });
const beforeMovie = nodesNow();
r = call(sync.handler);
armed = false;
e.w32(MOV_STATE, movState);
ok(r.done && r.code === 0x2019 && r.events.length === 0 && JSON.stringify(nodesNow()) === JSON.stringify(beforeMovie),
  `a movie that starts writing during the scan: 0x${r.code.toString(16)}, nothing added`);
let back = false;
for (let k = 1; k <= 10 && !back; k++) {
  const { t, now } = sync1(`objsync ${k} with handle ${mid} taken out before ${cFile}`);
  back = t.code === 0x2001 && Object.values(now).includes(full[mid]) && !(mid in now);
}
const names = Object.values(nodesNow()).map((v) => v.split('|')[2]);
ok(back && nodesNow()[cFile] === full[cFile] && new Set(names).size === names.length,
  `B came back under a new handle, C kept handle ${cFile}, no name twice; handles ${[...gone]} are not used again`);
// C's size in the list made smaller, as if the computer had seen it while it was written: the next complete scan
// gives the list the card's size again and adds no second C
const cAt = POOL + 48 * (cFile - db().first + 1), cSize = e.r32(cAt + 20) >>> 0;
e.w32(cAt + 20, 10);
let fixed = false;
for (let k = 1; k <= 10 && !fixed; k++) {
  const { t } = sync1(`objsync ${k} with the size of ${cFile} at 10`);
  fixed = t.code === 0x2001 && (e.r32(cAt + 20) >>> 0) === cSize;
}
const names2 = Object.values(nodesNow()).map((v) => v.split('|')[2]);
ok(fixed && new Set(names2).size === names2.length, `C's size is the card's again (${cSize}), and C is listed once`);
notes = [];
r = call(LIVE, 0x200);
ok(r.done && r.code === 0x2001 && e.r32(LIVE_ON) === 0 && notes.join() === String(0x1003), `live 0x200: 0x${r.code.toString(16)}, live_on ${e.r32(LIVE_ON)}, notes ${notes.map(h)}`);
r = call(sync.handler);
ok(r.done && r.code === 0x2019 && r.events.length === 0, `objsync after the session ended: 0x${r.code.toString(16)}`);
if (e.card) console.log(`card: ${e.card.reads} blocks read, ${e.card.writes} written`);
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
