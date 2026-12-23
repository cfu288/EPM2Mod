// lab.mjs: the boot-lab check of usb-card-write (gen/usb-card-write/cardw.s). Run from the repository root with a
// card image (E101_CARD_IMG: a FAT16 image from mkfs.fat with the photo folder and a photo, from mkcard.py):
//   uv run python gen/usb-card-write/mkcard.py CARD.img
//   E101_CARD_IMG=CARD.img emulator/emu-run IMAGE.BIN $PWD/gen/usb-card-write/lab.mjs
// PREP (below) makes folders and files with the camera's own routines instead; in the boot lab a second mkdir fails.
// The lab's own card builder (E101_CARD=DIR) is not used: on its images the stock firmware's file routines, with no
// EPM2Mod code, stop writing a file at the second sector of a newly added cluster (experiments/2026-12-19-usb-card-write/: lab/fsprobe.mjs, NOTES.md section 4).
// 1. Runs builder B 0x7F08993C (MTP) through a pad, as TPC_ON calls it, and finds 0x948B in its op list.
// 2. Calls the handler as the dispatcher 0x7F08ECFD does (its phase words set as at 0x7F08ED2E-0x7F08ED4C, then
//    `calls (a2)`, a0 = request, a1 = response). The host's data phase goes through the stock receive helpers
//    0x7F08EBB8 and 0x7F08EC2E and their buffer check (the boot lab's S-USBRX answers only the USB task's part), so a
//    buffer the camera refuses is refused here too, and the camera's own file system writes to the lab's card. It writes the four files of the allow-list in one sequence (one in C:\DCOLYMP,
//    which the card does not have, one in the photo folder) and reads each back; then it checks every refusal, and
//    at the end reads every file and the photo back byte-exact. log_put is stood in for. The file sizes stay under the
//    boot lab's own card-write stall (about 145 KB in one file, TODO.md).
// Exit 0 when all checks pass.
import { randomBytes } from 'node:crypto';
import { createBoot, listFat } from '../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../emulator/e101/machine.mjs';

const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100;
const LOG_PUT = 0x7E4C9531;
const EV = { open: 3872, close: 3873, refused: 3874, error: 3875 };
const hex = (v) => '0x' + (v >>> 0).toString(16);
const e = createBoot({ blocksDir: process.env.BLOCKS });
if (!e.card) { console.log('FAIL: no card (set E101_CARD)'); process.exit(2); }
const CALLPAD = PAD + 0x800;
e.wr(CALLPAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE]));   // calls (a2); nop; nop; bra .
let mode = 'shell', saved = null, stage = '', fails = 0, pad = PAD, entry = 0, records = [], fsRegs = null;
let shown = 0;
const ok = (cond, what) => {
  console.log(`${cond ? 'PASS' : 'FAIL'} ${what}`);
  if (!cond) { fails++; if (process.env.DEBUG) { console.log('  console: ' + JSON.stringify(e.console.slice(shown))); console.log('  errors: ' + JSON.stringify(e.errLog?.slice(-5))); console.log('  card: ' + JSON.stringify({ unknown: [...(e.card.unknown || [])], writes: e.card.writes, reads: e.card.reads })); } }
  shown = e.console.length;
};
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') {
    mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) };
    if (fsRegs) for (const [k, v] of Object.entries(fsRegs)) R[k] = v; else { R[A0] = REQ; R[A1] = RESP; R[A2] = entry; }
    R[PC] = pad; return;
  }
  e.ret(0);
});
e.hook(LOG_PUT, 'LOG', () => { records.push([R[D0] >>> 0, R[D1] >>> 0, R[A0] >>> 0]); e.ret(0); });
let data = Buffer.alloc(0), pieces = 0, bufs = new Set();
e.hook(0x7F08EC2E, 'RX-DATA', () => { pieces++; bufs.add(R[A0] >>> 0); });   // observer: the stock helper runs

R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
run(Number(process.env.BOOTMS || 6000));

// 1. builder B through a pad: `call 0x7F08993C,[],4; nop; bra .`
const d = (0x7F08993C - PAD) | 0;
e.wr(PAD, Uint8Array.from([0xDD, d & 255, (d >> 8) & 255, (d >> 16) & 255, (d >>> 24) & 255, 0x00, 0x04, 0xCB, 0xCA, 0xFE]));
e.hook(PAD + 7, 'DONE', () => { stage = 'done'; mode = 'shell'; R[SP] = saved.sp; R[MDR] = saved.mdr; e.ret(0); });
stage = 'builder'; mode = 'pad';
for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
ok(stage === 'done', 'builder B returned to the pad');
const nodes = new Map();
const root = e.r32(0xA06DFC74) >>> 0;
for (let n = e.r32(root + 12) >>> 0, k = 0; n && k < 300; n = e.r32(n + 12) >>> 0, k++)
  nodes.set(e.r16(n), { phase: e.r16(n + 2), nosession: e.r16(n + 4), handler: e.r32(n + 8) >>> 0 });
const node = nodes.get(0x948B), handler = node?.handler ?? 0;
ok(handler >= 0x7E9B8F2F && handler < 0x7E9B939A && node.phase === 2 && node.nosession === 0,
  `0x948B registered: handler ${hex(handler)}, phase ${node?.phase} (host to camera), needs a session`);
ok(nodes.get(0x1005)?.handler === 0x7F0938D7 && nodes.get(0x1004)?.handler !== undefined && nodes.has(0x911C),
  'builder B still registers 0x1005 GetStorageInfo, 0x1004 and the update ops after the hook');
if (!handler) { console.log(`FAIL: ${fails} checks`); process.exit(1); }

// 2. calls of the handler. A call right after a plain run() may not reach it (the response stays 0xEEEE): sent again.
e.hook(CALLPAD + 2, 'DONE-CALL', () => { stage = 'done'; e.stopReason = 'done'; });
const call = (m, payload) => {
  for (let a = RESP; a < RESP + 64; a += 4) e.w32(a, 0xEEEEEEEE);
  for (let a = REQ; a < REQ + 64; a += 4) e.w32(a, 0);
  e.w16(REQ, 0x948B); e.w32(REQ + 16, m);
  // the dispatcher's phase words: 0xA06DECC4 = 2 (data phase next), 0xA06DECCA = the op's phase, 0xA06DECCC = -2
  e.w32(0xA06DECC4, 2); e.w16(0xA06DECCA, node.phase); e.w32(0xA06DECCC, -2);
  const head = Buffer.alloc(12);   // the host's data container: length, type 2 (data), the op, a transaction id
  head.writeUInt32LE(12 + payload.length, 0); head.writeUInt16LE(2, 4); head.writeUInt16LE(0x948B, 6); head.writeUInt32LE(1, 8);
  e.usbRx = { data: Buffer.concat([head, payload]), off: 0 };
  data = payload; pieces = 0; bufs = new Set(); records = []; stage = 'call'; pad = CALLPAD; entry = handler; mode = 'pad';
  for (let i = 0; i < 3000 && stage !== 'done'; i++) run(20);
  const out = { done: stage === 'done', code: e.r16(RESP), count: e.r32(RESP + 12) >>> 0, param: e.r32(RESP + 16) >>> 0,
    records, drained: e.usbRx.off === e.usbRx.data.length, pieces, bufs: [...bufs].map(hex).join(',') };
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell'; e.usbRx = null;
  return out;
};
const op = (m, payload = Buffer.alloc(0)) => {
  for (let k = 0; k < 3; k++) { const r = call(m, payload); if (r.code !== 0xEEEE) return r; }
  return { done: false, code: 0xEEEE, records: [] };
};
const path = (s) => Buffer.from(s, 'latin1');
const CLOSE = Buffer.from([0]);   // the host's close data (camcard.CLOSE_DATA): the Mac helper sends no data phase for none
const has = (rs, ev, w1) => rs.some((r) => r[0] === ev && (w1 === undefined || r[1] === w1));
const onCard = (p) => listFat(e.card.img).find((f) => f.path.toUpperCase() === p);

// PREP: the card's folders and a photo, made by the camera's own file routines before the checks (a card image from
// mkfs.fat has no folders): `m PATH` mkdir, `w PATH SIZE` a file of SIZE random bytes; steps separated by ';'
const FSPAD = PAD + 0x400, FS = { open: [0x7E5C52DC, 20], write: [0x7E5C5339, 24], close: [0x7E5C5308, 12], mkdir: [0x7E5C5407, 16] };
e.hook(FSPAD + 7, 'DONE-FS', () => { stage = 'done'; e.stopReason = 'done'; });
const fscall = (name, r) => {
  const [fn, imm] = FS[name], dd = (fn - FSPAD) | 0;
  e.wr(FSPAD, Uint8Array.from([0xDD, dd & 255, (dd >> 8) & 255, (dd >> 16) & 255, (dd >>> 24) & 255, 0x00, imm, 0xCB, 0xCA, 0xFE]));
  for (let k = 0; k < 3; k++) {
    fsRegs = r; stage = 'call'; pad = FSPAD; mode = 'pad';
    for (let i = 0; i < 3000 && stage !== 'done'; i++) run(20);
    fsRegs = null;
    if (stage === 'done') { const out = { d0: R[D0] >>> 0, a0: R[A0] >>> 0 }; for (let j = 0; j < saved.regs.length; j++) R[j] = saved.regs[j]; mode = 'shell'; return out; }
    mode = 'shell';
  }
  return { d0: -1, a0: 0 };
};
const STR = PAD + 0x600, FBUF = 0x608F3200;
const cstr = (text, at) => { e.wr(at, Buffer.from(text + '\0', 'latin1')); return at; };
const prepped = [];
const photo = onCard('/DCIM/100OLYMP/P1010001.JPG');   // a photo already on the card (gen/usb-card-write/mkcard.py)
if (photo) prepped.push(['C:\\DCIM\\100OLYMP\\P1010001.JPG', Buffer.from(photo.data())]);
for (const step of (process.env.PREP || '').split(';').map((x) => x.trim()).filter(Boolean)) {
  const [op, p, n] = step.split(/\s+/);
  if (op === 'm') { const r = fscall('mkdir', { [A0]: cstr(p, STR), [D0]: 0 }); console.log(`prep mkdir ${p}: ${hex(r.d0)}`); continue; }
  const bytes = randomBytes(Number(n));
  const h = fscall('open', { [A0]: cstr(p, STR), [A1]: cstr('w', STR + 0x100) }).a0;
  e.wr(FBUF, bytes);
  const w = h ? fscall('write', { [A0]: FBUF, [D0]: 1, [D1]: bytes.length, [A1]: h }).d0 : 0;
  if (h) fscall('close', { [A0]: h });
  prepped.push([p, bytes]);
  console.log(`prep ${p}: ${w} of ${bytes.length} B`);
}
const files = [
  ['C:\\EPM2LOOK.BIN', '/EPM2LOOK.BIN', 1, randomBytes(70001)],
  ['C:\\DCOLYMP\\E1019999.BIN', '/DCOLYMP/E1019999.BIN', 0, randomBytes(66000)],
  ['C:\\EPM2CMD.BIN', '/EPM2CMD.BIN', 2, randomBytes(2000)],
  ['C:\\DCIM\\100OLYMP\\LUTC9999.ORF', '/DCIM/100OLYMP/LUTC9999.ORF', 3, randomBytes(64001)],
];
if (process.env.ORDER === "rev") files.reverse();
if (process.env.EXCEPT) files.splice(0, files.length, ...files.filter((x) => !x[1].includes(process.env.EXCEPT)));
if (process.env.ONLY) files.splice(0, files.length, ...files.filter((x) => x[1].includes(process.env.ONLY)));
for (const [p, cardPath, want, bytes] of files) {
  const ro = op(1, path(p));
  ok(ro.code === 0x2001 && ro.param === want && has(ro.records, EV.open, 0x2001 << 16 | want),
    `open ${p}: answer ${hex(ro.code)} [${ro.param}], receive buffer ${ro.bufs}, records ${JSON.stringify(ro.records)}`);
  // two writes: a first part, then the rest (the host sends the file in parts)
  const cut = 0xF800, w1 = op(2, bytes.subarray(0, cut)), w2 = op(2, bytes.subarray(cut));
  ok(w1.code === 0x2001 && w1.param === Math.min(cut, bytes.length) && w2.code === 0x2001 && w2.param === bytes.length
    && w1.drained && w2.drained && w1.pieces >= Math.ceil(Math.min(cut, bytes.length) / 16384),
    `write ${bytes.length} B in two parts: answers ${hex(w1.code)} [${w1.param}] ${hex(w2.code)} [${w2.param}], ${w1.pieces} pieces in the first`);
  const rc = op(3, CLOSE);
  run(Number(process.env.SETTLE_MS || 2000));  // the file system's own time after a close, before the card is read
  ok(rc.code === 0x2001 && rc.param === bytes.length && has(rc.records, EV.close, bytes.length),
    `close: answer ${hex(rc.code)} [${rc.param}], records ${JSON.stringify(rc.records)}`);
  const f = onCard(cardPath);
  ok(f && f.size === bytes.length && Buffer.from(f.data()).equals(bytes), `${cardPath} on the card reads back equal (${f?.size} B)`);
}
// a second write of the same file replaces it ("w")
const short = randomBytes(1000);
op(1, path('C:\\EPM2LOOK.BIN')); op(2, short); op(3, CLOSE);
const lf = onCard('/EPM2LOOK.BIN');
ok(lf && lf.size === 1000 && Buffer.from(lf.data()).equals(short), `a new open of EPM2LOOK.BIN replaces it (${lf?.size} B)`);

// remove (mode 4): a listed file goes, a second remove answers 0x2001 too, an unlisted path is refused; then the pack back
const EV_REMOVE = 3876;
let rr = op(4, path('C:\\EPM2LOOK.BIN'));
ok(rr.code === 0x2001 && rr.param === 1 && has(rr.records, EV_REMOVE, 0x2001 << 16 | 1) && !onCard('/EPM2LOOK.BIN'),
  `remove C:\\EPM2LOOK.BIN: answer ${hex(rr.code)} [${rr.param}], gone from the card, records ${JSON.stringify(rr.records)}`);
rr = op(4, path('C:\\EPM2LOOK.BIN'));
ok(rr.code === 0x2001 && has(rr.records, EV_REMOVE), `remove it again (fileif_remove answers 0 for no file): answer ${hex(rr.code)}, records ${JSON.stringify(rr.records)}`);
rr = op(4, path('C:\\DCIM\\100OLYMP\\P1010001.JPG'));
ok(rr.code === 0x201D && has(rr.records, EV.refused, 1 << 16 | 4) && (prepped.length === 0 || onCard('/DCIM/100OLYMP/P1010001.JPG')),
  `remove an unlisted path: answer ${hex(rr.code)}, the photo stays, records ${JSON.stringify(rr.records)}`);
op(1, path('C:\\EPM2LOOK.BIN')); op(2, short); op(3, CLOSE);
ok(Buffer.from(onCard('/EPM2LOOK.BIN')?.data() ?? []).equals(short), 'the look pack written back after the remove');

// refusals: nothing on the card changes
const before = listFat(e.card.img).map((f) => `${f.path} ${f.size}`).sort().join('|');
for (const [what, m, payload, reason] of [
  ['a path off the list', 1, path('C:\\EVIL.BIN'), 1],
  ['a picture folder of 2 digits', 1, path('C:\\DCIM\\10OLYMPX\\LUTC9999.ORF'), 1],
  ['another file in a picture folder', 1, path('C:\\DCIM\\100OLYMP\\P1010002.JPG'), 1],
  ['a folder that climbs', 1, path('C:\\DCOLYMP\\..\\EPM2LOOK.BIN'), 1],
  ['a longer name than the list', 1, path('C:\\EPM2LOOK.BINX'), 1],
  ['a path of 101 B, over the 64 B the handler reads', 1, path('C:\\' + 'A'.repeat(98)), 1],
  ['write with no open file', 2, randomBytes(5000), 2],
  ['close with no open file', 3, Buffer.alloc(0), 2],
  ['mode 7', 7, randomBytes(100), 5],
]) {
  const r = op(m, payload);
  ok(r.code === 0x201D && r.drained && has(r.records, EV.refused, reason << 16 | m),
    `${what}: answer ${hex(r.code)}, data read to its end ${r.drained}, records ${JSON.stringify(r.records)}`);
}
const after = listFat(e.card.img).map((f) => `${f.path} ${f.size}`).sort().join('|');
ok(before === after, 'the refusals left the card as it was');
for (const [p, bytes] of [...prepped, ...files.filter((f) => f[1] !== '/EPM2LOOK.BIN').map((f) => [f[0], f[3]]), ['C:\\EPM2LOOK.BIN', short]]) {
  const f = onCard('/' + p.slice(3).replaceAll('\\', '/'));
  ok(f && Buffer.from(f.data()).equals(bytes), `at the end ${p} reads back byte-exact (${f?.size} of ${bytes.length} B)`);
}
// remove (mode 4) of every path of the allow-list: each answers 0x2001 [entry] and its file is gone
for (const [p, cardPath, want] of files) {
  const r = op(4, path(p));
  ok(r.code === 0x2001 && r.param === want && has(r.records, EV_REMOVE, 0x2001 << 16 | want) && !onCard(cardPath),
    `remove ${p}: answer ${hex(r.code)} [${r.param}], gone from the card, records ${JSON.stringify(r.records)}`);
}
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
