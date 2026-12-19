// cardlab.mjs: the boot-lab check of usb-card-write (gen/usb-card-write/cardw.s). Run from the repository root with a
// card folder (DCIM/100OLYMP in it is fine):
//   E101_CARD=DIR emulator/emu-run IMAGE.BIN $PWD/experiments/2026-12-19-usb-card-write/lab/cardlab.mjs
// 1. Runs builder B 0x7F08993C (MTP) through a pad, as TPC_ON calls it, and finds 0x948B in its op list.
// 2. Calls the handler as the dispatcher does (`calls (a2)`, a0 = request, a1 = response), with stand-ins for the USB
//    data helpers 0x7F08EBB8 (the data phase's length) and 0x7F08EC2E (the next bytes of it), so the camera's own file
//    system writes to the lab's card. It writes the three files of the allow-list (one in C:\DCOLYMP, which the card
//    does not have) and reads each back from the card image; then it checks every refusal. log_put is stood in for.
// Exit 0 when all checks pass.
import { randomBytes } from 'node:crypto';
import { createBoot, listFat } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';

const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100;
const LOG_PUT = 0x7E4C9531;
const EV = { open: 3872, close: 3873, refused: 3874, error: 3875 };
const hex = (v) => '0x' + (v >>> 0).toString(16);
const e = createBoot({ blocksDir: process.env.BLOCKS });
if (!e.card) { console.log('FAIL: no card (set E101_CARD)'); process.exit(2); }
const CALLPAD = PAD + 0x800;
e.wr(CALLPAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE]));   // calls (a2); nop; nop; bra .
let mode = 'shell', saved = null, stage = '', fails = 0, pad = PAD, entry = 0, records = [];
let shown = 0;
const ok = (cond, what) => {
  console.log(`${cond ? 'PASS' : 'FAIL'} ${what}`);
  if (!cond) { fails++; if (process.env.DEBUG) { console.log('  console: ' + JSON.stringify(e.console.slice(shown))); console.log('  errors: ' + JSON.stringify(e.errLog?.slice(-5))); console.log('  card: ' + JSON.stringify({ unknown: [...(e.card.unknown || [])], writes: e.card.writes, reads: e.card.reads })); } }
  shown = e.console.length;
};
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') { mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) }; R[A0] = REQ; R[A1] = RESP; R[A2] = entry; R[PC] = pad; return; }
  e.ret(0);
});
e.hook(LOG_PUT, 'LOG', () => { records.push([R[D0] >>> 0, R[D1] >>> 0, R[A0] >>> 0]); e.ret(0); });
let data = Buffer.alloc(0), dataOff = 0, pieces = 0;
e.hook(0x7F08EBB8, 'RX-HEAD', () => { dataOff = 0; pieces = 0; e.ret(data.length); });
e.hook(0x7F08EC2E, 'RX-DATA', () => {
  const dst = R[A0] >>> 0, n = Math.min(R[D0] >>> 0, data.length - dataOff);
  e.wr(dst, data.subarray(dataOff, dataOff + n)); dataOff += n; pieces++; e.ret(1);
});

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
  data = payload; records = []; stage = 'call'; pad = CALLPAD; entry = handler; mode = 'pad';
  for (let i = 0; i < 3000 && stage !== 'done'; i++) run(20);
  const out = { done: stage === 'done', code: e.r16(RESP), count: e.r32(RESP + 12) >>> 0, param: e.r32(RESP + 16) >>> 0,
    records, drained: dataOff === data.length, pieces };
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell';
  return out;
};
const op = (m, payload = Buffer.alloc(0)) => {
  for (let k = 0; k < 3; k++) { const r = call(m, payload); if (r.code !== 0xEEEE) return r; }
  return { done: false, code: 0xEEEE, records: [] };
};
const path = (s) => Buffer.from(s, 'latin1');
const has = (rs, ev, w1) => rs.some((r) => r[0] === ev && (w1 === undefined || r[1] === w1));
const onCard = (p) => listFat(e.card.img).find((f) => f.path.toUpperCase() === p);

const files = [
  ['C:\\EPM2LOOK.BIN', '/EPM2LOOK.BIN', 1, randomBytes(100000)],
  ['C:\\DCOLYMP\\E1019999.BIN', '/DCOLYMP/E1019999.BIN', 0, randomBytes(70001)],
  ['C:\\EPM2CMD.BIN', '/EPM2CMD.BIN', 2, randomBytes(2000)],
];
if (process.env.ORDER === "rev") files.reverse();
if (process.env.EXCEPT) files.splice(0, files.length, ...files.filter((x) => !x[1].includes(process.env.EXCEPT)));
if (process.env.ONLY) files.splice(0, files.length, ...files.filter((x) => x[1].includes(process.env.ONLY)));
for (const [p, cardPath, want, bytes] of files) {
  const ro = op(1, path(p));
  ok(ro.code === 0x2001 && ro.param === want && has(ro.records, EV.open, 0x2001 << 16 | want),
    `open ${p}: answer ${hex(ro.code)} [${ro.param}], records ${JSON.stringify(ro.records)}`);
  // two writes: a first part, then the rest (the host sends the file in parts)
  const cut = 0xF800, w1 = op(2, bytes.subarray(0, cut)), w2 = op(2, bytes.subarray(cut));
  ok(w1.code === 0x2001 && w1.param === Math.min(cut, bytes.length) && w2.code === 0x2001 && w2.param === bytes.length
    && w1.drained && w2.drained && w1.pieces >= Math.ceil(Math.min(cut, bytes.length) / 16384),
    `write ${bytes.length} B in two parts: answers ${hex(w1.code)} [${w1.param}] ${hex(w2.code)} [${w2.param}], ${w1.pieces} pieces in the first`);
  const rc = op(3);
  run(Number(process.env.SETTLE_MS || 2000));  // the file system's own time after a close, before the card is read
  ok(rc.code === 0x2001 && rc.param === bytes.length && has(rc.records, EV.close, bytes.length),
    `close: answer ${hex(rc.code)} [${rc.param}], records ${JSON.stringify(rc.records)}`);
  const f = onCard(cardPath);
  ok(f && f.size === bytes.length && Buffer.from(f.data()).equals(bytes), `${cardPath} on the card reads back equal (${f?.size} B)`);
}
// a second write of the same file replaces it ("w")
const short = randomBytes(1000);
op(1, path('C:\\EPM2LOOK.BIN')); op(2, short); op(3);
const lf = onCard('/EPM2LOOK.BIN');
ok(lf && lf.size === 1000 && Buffer.from(lf.data()).equals(short), `a new open of EPM2LOOK.BIN replaces it (${lf?.size} B)`);

// refusals: nothing on the card changes
const before = listFat(e.card.img).map((f) => `${f.path} ${f.size}`).sort().join('|');
for (const [what, m, payload, reason] of [
  ['a path off the list', 1, path('C:\\EVIL.BIN'), 1],
  ['a picture folder (no DCIM path is on the list)', 1, path('C:\\DCIM\\100OLYMP\\LUTC9999.ORF'), 1],
  ['a folder that climbs', 1, path('C:\\DCOLYMP\\..\\EPM2LOOK.BIN'), 1],
  ['a longer name than the list', 1, path('C:\\EPM2LOOK.BINX'), 1],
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
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
