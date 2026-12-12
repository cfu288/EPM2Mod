// toolslab.mjs: the lab check of the flash builds usb-tools-1 and usb-tools-2 (with GATHER=1). Run from the repository root:
//   [GATHER=1] emulator/emu-run build/usb-tools-N.BIN $PWD/experiments/2026-12-11-usb-live-view/scripts/toolslab.mjs
// 1. Runs builder A 0x7F089754 (Storage) and builder B 0x7F08993C (MTP) through a pad, as TPC_ON calls them, and walks
//    each op list from the root *(0xA06DFC74): 0x9484 and 0x9487 must be there with their phases, and the stock
//    registration that each hook site sits in (0x9117 in A, 0x1001 in B) must be unchanged.
// 2. Calls the handlers that the list holds with `calls`, as the dispatcher does (0x7F08ED72), with the send
//    0x7F08EAF5 and the PC link callback 0x7ECE0A5F stood in for, and checks each answer and what was sent.
// Exit status 0 when every check passes. The pad mechanics are ramlab.mjs's.
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';

const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100, FAKE_PC = 0x15200;
const PC_OBJECT = 0x605EFEB0, PC_VTABLE = 0x7EED03BC;
const e = createBoot({ blocksDir: process.env.BLOCKS });
const CALLPAD = PAD + 0x800;
e.wr(CALLPAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE]));
let mode = 'shell', sent = null, cb = null, saved = null, stage = '', fails = 0, pad = PAD, pads = 0, entry = 0;
const ok = (cond, what) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${what}`); if (!cond) fails++; };
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') { mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) }; R[A0] = REQ; R[A1] = RESP; R[A2] = entry; R[PC] = pad; return; }
  e.ret(0);
});
e.hook(0x7F08EAF5, 'SEND', () => { sent = { ptr: R[A0] >>> 0, chunk: R[D0] >>> 0, total: R[D1] >>> 0 }; e.ret(0); });
e.hook(0x7ECE0A5F, 'PC-CALLBACK', () => { cb = { obj: R[A0] >>> 0, group: R[D0] >>> 0, status: R[D1] >>> 0, param: R[A1] >>> 0 }; e.ret(0); });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
run(3000);

// 1. the builders, each through its own pad: `call BUILDER,regs,n`, then the DONE hook at PAD+7
const disp = (x, at) => (x - at) | 0;
const newPad = (bytes) => {
  pad = PAD + 0x40 * pads++;
  e.wr(pad, Uint8Array.from([...bytes(pad), 0xCA, 0xFE]));
  e.hook(pad + 7, 'DONE', () => { stage = 'done'; mode = 'shell'; R[SP] = saved.sp; R[MDR] = saved.mdr; e.ret(0); });
};
const list = () => {
  const root = e.r32(0xA06DFC74) >>> 0, nodes = {};
  for (let n = e.r32(root + 12) >>> 0, k = 0; n && k < 200; n = e.r32(n + 12) >>> 0, k++)
    nodes[e.r16(n).toString(16)] = { phase: e.r16(n + 2), noSession: e.r16(n + 4), handler: e.r32(n + 8) >>> 0 };
  return nodes;
};
const handlers = {};
for (const [name, at, regs, n, stock] of [
  ['A', 0x7F089754, 0x20, 0x08, ['9117', 0, 0]],
  ['B', 0x7F08993C, 0x00, 0x04, ['1001', 1, 1]],
]) {
  newPad((p) => { const d = disp(at, p); return [0xDD, d & 255, (d >> 8) & 255, (d >> 16) & 255, (d >>> 24) & 255, regs, n, 0xCB]; });
  stage = 'builder'; mode = 'pad';
  for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
  ok(stage === 'done', `builder ${name} returned to the pad`);
  const nodes = list();
  console.log(`builder ${name}: ${Object.keys(nodes).length} nodes`);
  const s = nodes[stock[0]];
  ok(s && s.phase === stock[1] && s.noSession === stock[2], `builder ${name}: stock op 0x${stock[0]} phase ${s?.phase}, no-session ${s?.noSession}`);
  for (const [op, phase] of [['9484', 1], ['9487', 0], ...(process.env.GATHER ? [['9488', 1]] : [])]) {
    const v = nodes[op];
    ok(v && v.phase === phase && v.noSession === 0 && v.handler >= 0x7F0EB484 && v.handler < 0x7F0EB800,
      `builder ${name}: op 0x${op} handler 0x${v?.handler.toString(16)}, phase ${v?.phase}, no-session ${v?.noSession}`);
    if (v) handlers[op] = v.handler;
  }
}
if (!handlers['9484'] || !handlers['9487']) { console.log(`FAIL: ${fails} checks`); process.exit(1); }

// 2. the handlers, called as the dispatcher calls them (one pad, written once; see ramlab.mjs)
e.hook(CALLPAD + 2, 'DONE-CALL', () => { stage = 'done'; e.stopReason = 'done'; });
const call = (at, p1, p2, p3 = 0, p4 = 0) => {
  for (let a = RESP; a < RESP + 64; a += 4) e.w32(a, 0xEEEEEEEE);
  for (let a = REQ; a < REQ + 64; a += 4) e.w32(a, 0);
  e.w32(REQ + 16, p1); e.w32(REQ + 20, p2); e.w32(REQ + 24, p3); e.w32(REQ + 28, p4);
  sent = null; cb = null; stage = 'call';
  pad = CALLPAD; entry = at; mode = 'pad';
  for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
  const out = { done: stage === 'done', code: e.r16(RESP), count: e.r32(RESP + 12) >>> 0, sent, cb };
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell';
  return out;
};
const w = call(handlers['9487'], 0, 0);
console.log(`lab warm-up call (not a check): answer 0x${w.code.toString(16)}`);
const PEEK = handlers['9484'], LIVE = handlers['9487'];
for (const [what, adr, len, want, sends] of [
  ['code at 0xBE421020, 64 B', 0xBE421020, 64, 0x2001, true],
  ['a video page, 0xBD73E000, 0x180000 B', 0xBD73E000, 0x180000, 0x2001, true],
  ['the shown-page word 0xA0505F40, 4 B', 0xA0505F40, 4, 0x2001, true],
  ['odd address', 0xBE421021, 64, 0x201D, false],
  ['cached address 0x7E421020', 0x7E421020, 64, 0x201D, false],
  ['address below 0x80000000', 0x00001000, 64, 0x201D, false],
  ['length 0', 0xBE421020, 0, 0x201D, false],
  ['length 0x200001', 0xBE421020, 0x200001, 0x201D, false],
  ['range past 0xC0000000', 0xBFFFFFF0, 0x20, 0x201D, false],
]) {
  const r = call(PEEK, adr, len);
  const good = r.done && r.code === want && r.count === 0 && (sends ? r.sent && r.sent.ptr === adr && r.sent.total === len && r.sent.chunk === len : r.sent === null);
  ok(good, `peek ${what}: answer 0x${r.code.toString(16)}, sent ${JSON.stringify(r.sent)}${r.done ? '' : ' (the pad did not end)'}`);
}
const oldWord = e.r32(PC_OBJECT) >>> 0;
console.log(`PC object word after the boot: 0x${oldWord.toString(16)}, its class word 0x${oldWord ? (e.r32(oldWord) >>> 0).toString(16) : "-"}`);
e.w32(PC_OBJECT, 0);
for (const [what, p, want] of [['parameter 0', 0, 0x201D], ['parameter 3', 3, 0x201D], ['parameter 1, no PC object', 1, 0x2019]]) {
  const r = call(LIVE, p, 0);
  ok(r.done && r.code === want && r.count === 0 && r.cb === null, `live ${what}: answer 0x${r.code.toString(16)}, callback ${JSON.stringify(r.cb)}`);
}
e.w32(FAKE_PC, 0x7E421020);  // an object of another class
e.w32(PC_OBJECT, FAKE_PC);
let r = call(LIVE, 1, 0);
ok(r.done && r.code === 0x2019 && r.cb === null, `live parameter 1, object of another class: answer 0x${r.code.toString(16)}`);
e.w32(FAKE_PC, PC_VTABLE);
for (const p of [1, 2]) {
  r = call(LIVE, p, 0);
  ok(r.done && r.code === 0x2001 && r.count === 0 && r.cb && r.cb.obj === FAKE_PC && r.cb.group === 2 && r.cb.status === 50 && r.cb.param === p,
    `live parameter ${p}, PC object: answer 0x${r.code.toString(16)}, callback ${JSON.stringify(r.cb)}`);
}
e.w32(PC_OBJECT, oldWord);
if (process.env.GATHER) {  // usb-tools-2: 0x9488 gather
  const GATHER = handlers['9488'], P0 = 0xBD73E000, P1 = 0xBD8BE000, SPARE = 0xF0000;
  for (const page of [P0, P1]) for (let y = 0; y < 480; y += 1) {
    const row = new Uint8Array(2048);
    for (let x = 0; x < 2048; x++) row[x] = (y * 7 + x + (page === P1 ? 100 : 0)) & 255;
    e.wr(page + y * 2048, row);
  }
  for (const [page, rows, rowBytes] of [[P0, 480, 1080], [P1, 480, 1080], [P0 + 2048 * 10 + 40, 5, 8]]) {
    const r = call(GATHER, page, rows, rowBytes, 2048);
    const base = (page >= P1 ? P1 : P0) + SPARE;
    let same = r.sent && r.sent.ptr === base && r.sent.total === rows * rowBytes && r.sent.chunk === rows * rowBytes;
    for (const y of [0, 1, rows >> 1, rows - 1]) {
      const a = Buffer.from(e.rd(page + y * 2048, rowBytes)), b = Buffer.from(e.rd(base + y * rowBytes, rowBytes));
      same = same && a.equals(b);
    }
    ok(r.done && r.code === 0x2001 && r.count === 0 && same,
      `gather 0x${page.toString(16)} ${rows} x ${rowBytes}: answer 0x${r.code.toString(16)}, sent ${JSON.stringify(r.sent)}, rows copied ${same}`);
  }
  for (const [what, adr, rows, rowBytes, stride] of [
    ['address outside the pages', 0xBE421020, 1, 4, 4],
    ['address in lines 480-767', P0 + SPARE, 1, 4, 4],
    ['address not a multiple of 4', P0 + 2, 1, 4, 4],
    ['rows 0', P0, 0, 4, 4],
    ['rows 481', P0, 481, 4, 2048],
    ['row bytes over the stride', P0, 2, 2048, 1024],
    ['stride over 2048', P0, 2, 4, 4096],
    ['last row past line 479', P0 + 2048 * 479, 2, 4, 2048],
    ['block over 0x90000', P0, 480, 2048, 2048],
  ]) {
    const r = call(GATHER, adr, rows, rowBytes, stride);
    ok(r.done && r.code === 0x201D && r.sent === null, `gather ${what}: answer 0x${r.code.toString(16)}, sent ${JSON.stringify(r.sent)}`);
  }
}
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
