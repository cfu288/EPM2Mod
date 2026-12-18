// fwmtplab.mjs IMAGE.BIN: the boot-lab check of usb-flash-mtp (gen/usb-flash-mtp/fwmtp.s). Run from the repository root:
//   emulator/emu-run IMAGE.BIN $PWD/experiments/2026-12-18-usb-flash-mtp/lab/fwmtplab.mjs IMAGE.BIN
// 1. Runs builder B 0x7F08993C (MTP) through a pad, as TPC_ON calls it, and finds the 9 update ops in its op list,
//    each with builder A's phase and session flag and the handler fwop.
// 2. Calls each op's handler from that list (fwop) as the dispatcher does (`calls (a2)`, a0 = request with the op at
//    +0 and parameters from +16, a1 = response), with stand-ins for the USB data helpers 0x7F08EAA5, 0x7F08EBB8 and
//    0x7F08EC2E (as exp/usb-flash-check fwcheck.mjs does). IMAGE.BIN is uploaded and checked with 0x9121.
// 3. Checks the gate of 0x9123: refused before a check, refused after a chunk sent after the check, run after a
//    passed check. log_put is stood in for, so each Debug Log record is seen. No flash write or erase may happen.
// The lab has no USB transport and no camera application: what 0x9123's event starts on the camera is not run here.
// Exit 0 when all checks pass.
import fs from 'node:fs';
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';

const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100, BUF = 0x16000;
const LOG_PUT = 0x7E4C9531, UPBUF = 0x608F3200, CHUNK = 0xF800;
const EV = { reg: 3856, op: 3857, check: 3858, refused: 3859 };
const STOCK = { 0x911C: [0, 0x7F09205A], 0x9121: [0, 0x7F092322], 0x9122: [0, 0x7F09207E], 0x9123: [0, 0x7F092453],
  0x9117: [0, 0x7F092453], 0x9120: [1, 0x7F09210B], 0x9119: [2, 0x7F092274], 0x9124: [1, 0x7F092180], 0x9125: [2, 0x7F0924FB] };
const hex = (v) => '0x' + (v >>> 0).toString(16);
const img = fs.readFileSync(process.argv[2]);
const e = createBoot({ blocksDir: process.env.BLOCKS });
const CALLPAD = PAD + 0x800;
e.wr(CALLPAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE]));   // calls (a2); nop; nop; bra .
let mode = 'shell', saved = null, stage = '', fails = 0, pad = PAD, entry = 0, records = [];
const ok = (cond, what) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${what}`); if (!cond) fails++; };
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') { mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) }; R[A0] = REQ; R[A1] = RESP; R[A2] = entry; R[PC] = pad; return; }
  e.ret(0);
});
e.hook(LOG_PUT, 'LOG', () => { records.push([R[D0] >>> 0, R[D1] >>> 0, R[A0] >>> 0]); e.ret(0); });
let data = null, dataOff = 0;
e.hook(0x7F08EAA5, 'BUF-GET', () => e.ret(undefined, BUF));
e.hook(0x7F08EBB8, 'RX-HEAD', () => { dataOff = 0; e.ret(data ? data.length : 0); });
e.hook(0x7F08EC2E, 'RX-DATA', () => {
  const dst = R[A0] >>> 0, n = Math.min(R[D0] >>> 0, data.length - dataOff);
  e.wr(dst, data.subarray(dataOff, dataOff + n)); dataOff += n; e.ret(1);
});
e.hook(0x7E44E8D5, 'S-RXFAST', () => {});
let initiate = 0;
e.hook(0x7F092453, 'UPDATE-INITIATE', () => { initiate++; });             // observer: the stock 0x9123 handler
const hiWrites = [];
e.hook(0x7E44F197, 'FLASH-WRITE', () => { hiWrites.push(e.labMs()); });

R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
run(3000);

// 1. builder B through a pad: `call 0x7F08993C,[],4; nop; bra .`
const d = (0x7F08993C - PAD) | 0;
e.wr(PAD, Uint8Array.from([0xDD, d & 255, (d >> 8) & 255, (d >> 16) & 255, (d >>> 24) & 255, 0x00, 0x04, 0xCB, 0xCA, 0xFE]));
e.hook(PAD + 7, 'DONE', () => { stage = 'done'; mode = 'shell'; R[SP] = saved.sp; R[MDR] = saved.mdr; e.ret(0); });
records = []; stage = 'builder'; mode = 'pad';
for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
ok(stage === 'done', 'builder B returned to the pad');
const nodes = new Map();
const root = e.r32(0xA06DFC74) >>> 0;
for (let n = e.r32(root + 12) >>> 0, k = 0; n && k < 300; n = e.r32(n + 12) >>> 0, k++)
  nodes.set(e.r16(n), { phase: e.r16(n + 2), nosession: e.r16(n + 4), handler: e.r32(n + 8) >>> 0 });
const fwop = nodes.get(0x911C)?.handler ?? 0;
const allOk = Object.entries(STOCK).every(([op, [phase]]) => {
  const n = nodes.get(+op); return n && n.handler === fwop && n.phase === phase && n.nosession === 0;
});
ok(fwop >= 0x7EE3CCA0 && fwop < 0x7EE3CEA4 && allOk, `builder B registered all 9 update ops to fwop (0x${fwop.toString(16)})`);
ok(nodes.has(0x1004) && nodes.get(0x1004).handler === 0x7F093825 && nodes.get(0x1004).phase === 1,
  'builder B still registers 0x1004 GetStorageIDs after the hook');
ok(records.some((r) => r[0] === EV.reg && r[1] === 9), `usb_fw_reg written: ${JSON.stringify(records)}`);
if (!fwop) { console.log(`FAIL: ${fails} checks`); process.exit(1); }

// 2. ops through fwop
e.hook(CALLPAD + 2, 'DONE-CALL', () => { stage = 'done'; e.stopReason = 'done'; });
// A call through the pad right after a plain run() does not reach the handler (the response stays 0xEEEE), as the
// first call in nolimitlab.mjs: such a call is sent again. Every handler writes its response code, so 0xEEEE means
// the handler did not run.
const op = (code, params = [], payload = null) => {
  for (let k = 0; k < 3; k++) { const r = call(code, params, payload); if (r.code !== 0xEEEE) return r; }
  return { done: false, code: 0xEEEE, param: 0, records: [] };
};
const call = (code, params, payload) => {
  for (let a = RESP; a < RESP + 64; a += 4) e.w32(a, 0xEEEEEEEE);
  for (let a = REQ; a < REQ + 64; a += 4) e.w32(a, 0);
  e.w16(REQ, code); params.forEach((p, i) => e.w32(REQ + 16 + 4 * i, p));
  data = payload; records = []; stage = 'call'; pad = CALLPAD; entry = fwop; mode = 'pad';
  for (let i = 0; i < 200 && stage !== 'done'; i++) run(20);
  const out = { done: stage === 'done', code: e.r16(RESP), param: e.r32(RESP + 16) >>> 0, records };
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell';
  return out;
};
const has = (rs, ev, w1) => rs.some((r) => r[0] === ev && (w1 === undefined || r[1] === w1));
const flashBefore = e.flashLog.length;

let r = op(0x911C);
ok(r.done && r.code === 0x2001 && has(r.records, EV.op, 0x2001 << 16 | 0x911C),
  `0x911C over the MTP list: answer ${hex(r.code)}, records ${JSON.stringify(r.records)}`);

r = op(0x9123);
ok(r.done && r.code === 0x2002 && initiate === 0 && has(r.records, EV.refused, 1 << 16 | 0x9123),
  `0x9123 before a check: answer ${hex(r.code)}, stock handler not called (${initiate}), usb_fw_refused reason 1: ${JSON.stringify(r.records)}`);

const info = Buffer.alloc(12); info.writeUInt32LE(0x80000001, 0); info.writeUInt16LE(0xB001, 4); info.writeUInt32LE(img.length, 8);
const ri = op(0x9125, [0x80000001], info);
let bad = 0, chunks = 0, chunkRecords = 0;
for (let off = 0; off < img.length; off += CHUNK) {
  const part = img.subarray(off, off + CHUNK), a = op(0x9119, [off, part.length], part);
  chunks++; if (a.code !== 0x2001) bad++;
  chunkRecords += a.records.filter((x) => x[0] === EV.op).length;
}
const same = Buffer.compare(Buffer.from(e.rd(UPBUF, img.length)), img) === 0;
const rc = op(0x9121);
const polls = [];
for (let i = 0; i < 3; i++) { polls.push(op(0x9122)); run(1000); }
const passed = e.r16(0xA06E02EE);
ok(ri.code === 0x2001 && bad === 0 && same && rc.code === 0x2001 && passed === 1 && chunkRecords <= 3,
  `upload and check over the MTP list: 0x9125 ${hex(ri.code)}, ${chunks - bad}/${chunks} 0x9119 0x2001, buffer equals the image ${same}, `
  + `0x9121 ${hex(rc.code)}, check passed (0xA06E02EE ${passed}); 0x9119 records ${chunkRecords}`);
ok(polls.some((p) => p.records.some((x) => x[0] === EV.check)), `usb_fw_check written: ${JSON.stringify(polls.map((p) => [hex(p.code), p.param, p.records]))}`);

// the check has not passed (its word cleared by hand, as 0x9121 does at its start): reason 2
e.w16(0xA06E02EE, 0);
r = op(0x9123);
ok(r.done && r.code === 0x2002 && initiate === 0 && has(r.records, EV.refused, 2 << 16 | 0x9123),
  `0x9123 while 0xA06E02EE is 0: answer ${hex(r.code)}, usb_fw_refused reason 2: ${JSON.stringify(r.records)}`);
e.w16(0xA06E02EE, passed);

// after the passed check, 0x9123 runs the stock handler. A second check cannot follow: the check descrambles the
// buffer in place, so it passes once per upload, and the camera takes one upload per power-on (NOTES.md 3)
r = op(0x9123);
ok(r.done && r.code === 0x2001 && initiate === 1 && has(r.records, EV.op, 0x2001 << 16 | 0x9123),
  `0x9123 after a passed check: answer ${hex(r.code)}, the stock handler ran (${initiate}), records ${JSON.stringify(r.records)}`);

// a chunk after the check makes the data unchecked: 0x9123 is refused with reason 1
const last = Math.floor((img.length - 1) / CHUNK) * CHUNK;
op(0x9119, [last, img.length - last], img.subarray(last));  // the stock handler refuses it (the count is full)
r = op(0x9123);
ok(r.done && r.code === 0x2002 && initiate === 1 && has(r.records, EV.refused, 1 << 16 | 0x9123),
  `0x9119 after the check, then 0x9123: answer ${hex(r.code)}, stock handler not called again, usb_fw_refused reason 1: ${JSON.stringify(r.records)}`);
run(5000);
const fl = e.flashLog.slice(flashBefore);
ok(fl.length === 0 && hiWrites.filter((t) => t > 3000).length === 0,
  `no flash write or erase in the lab after the first op (S-FLASHWRITE/S-FLASHERASE ${fl.length})`);
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
