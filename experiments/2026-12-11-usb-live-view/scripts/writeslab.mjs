// writeslab.mjs: the lab check of the card-write switch of usb-tools-3. Run from the repository root:
//   emulator/emu-run build/usb-tools-3.BIN $PWD/experiments/2026-12-11-usb-live-view/scripts/writeslab.mjs
// The lab cannot record a movie (NOTES.md, ENCODER-NO-CARD.md section 5), so this calls the parts directly:
// 1. Builds builder A's op list through a pad and finds live (0x9487) and the word writes_off (WRITES_OFF, uncached).
// 2. live with a stand-in PC object: 1 and 2 leave writes_off 0; 0x101 and 0x102 set it to 1; 0, 3 and 0x201 are
//    refused and leave it as it was; the callback gets the low byte.
// 3. QT_FILE's writer 0x7E6D70A0, called as stream_write calls it, with a stand-in FILE* and a fileif_fwrite stand-in
//    that reports a full write: for each of writes_off 0/1 and session word 0/1, fileif_fwrite is entered once
//    unless both are 1, the writer returns 0 and posts no error. A short write posts RECMOVIE_ERROR 0x04070028.
// 4. CloseSession 0x7F0937BE with the session open and writes_off 1: answers 0x2001, the session word and
//    writes_off are 0 after it. TPC_OFF 0x7F089442 (the USB task's disconnect command) clears writes_off.
// 0. Overlay B is copied from flash at every start: writes_off, set to 5 at 10 ms of a start from reset (before the
//    overlay loader at 22.8 ms), reads 0 after the start (a power-off or a battery pull is such a start).
// Exit status 0 when every check passes. The pads follow toolslab.mjs and noclab.mjs.
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';

const WRITES_OFF = Number(process.env.WRITES_OFF ?? 0xBF0EB7FC), SESSION = 0xA06E034C;
const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100, FAKE_PC = 0x15200, WPAD = 0x14600, BUF = 0x16000;
const PC_OBJECT = 0x605EFEB0, PC_VTABLE = 0x7EED03BC;
const e = createBoot({ blocksDir: process.env.BLOCKS });
const CALLPAD = PAD + 0x800;
e.wr(CALLPAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE]));
// `call 0x7E6D70A0,[d2,d3,a2],16` as stream_write does (0x7E6D6F28), then stop
const rel = (0x7E6D70A0 - WPAD) | 0;
e.wr(WPAD, Uint8Array.from([0xDD, rel & 255, (rel >> 8) & 255, (rel >> 16) & 255, (rel >>> 24) & 255, 0xE0, 0x10, 0xCB, 0xCA, 0xFE]));
let mode = 'shell', cb = null, saved = null, stage = '', fails = 0, pad = PAD, pads = 0, entry = 0, wargs = null;
const ok = (cond, what) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${what}`); if (!cond) fails++; };
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') {
    mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) };
    if (wargs) { R[D0] = wargs.d0; R[A0] = wargs.a0; } else { R[A0] = REQ; R[A1] = RESP; R[A2] = entry; }
    R[PC] = pad; return;
  }
  e.ret(0);
});
e.hook(0x7F08EAF5, 'SEND', () => e.ret(0));
e.hook(0x7ECE0A5F, 'PC-CALLBACK', () => { cb = { obj: R[A0] >>> 0, group: R[D0] >>> 0, status: R[D1] >>> 0, param: R[A1] >>> 0 }; e.ret(0); });
let fw = 0, short = false, events = [];
e.hook(0x7E5C5339, 'S-FWRITE', () => { fw++; e.ret(short ? 0 : R[D1]); });
e.hook(0x7E880F0C, 'S-EVPOST', () => { events.push((R[D0] >>> 0).toString(16)); e.ret(0); });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
run(10);
e.w32(WRITES_OFF, 5);
run(2990);
ok((e.r32(WRITES_OFF) >>> 0) === 0, `writes_off set to 5 before the overlay copy reads ${e.r32(WRITES_OFF) >>> 0} after the start`);

// 1. builder A through a pad
const at = 0x7F089754;
pad = PAD;
{
  const d = (at - pad) | 0;
  e.wr(pad, Uint8Array.from([0xDD, d & 255, (d >> 8) & 255, (d >> 16) & 255, (d >>> 24) & 255, 0x20, 0x08, 0xCB, 0xCA, 0xFE]));
}
e.hook(pad + 7, 'DONE', () => { stage = 'done'; mode = 'shell'; R[SP] = saved.sp; R[MDR] = saved.mdr; e.ret(0); });
stage = 'builder'; mode = 'pad';
for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
ok(stage === 'done', 'builder A returned to the pad');
const nodes = {};
const root = e.r32(0xA06DFC74) >>> 0;
for (let n = e.r32(root + 12) >>> 0, k = 0; n && k < 200; n = e.r32(n + 12) >>> 0, k++) nodes[e.r16(n).toString(16)] = e.r32(n + 8) >>> 0;
const LIVE = nodes['9487'];
ok(LIVE >= 0x7F0EB500 && LIVE < 0x7F0EB800, `live is registered at 0x${(LIVE ?? 0).toString(16)}`);
ok((e.r32(WRITES_OFF) >>> 0) === 0, 'writes_off is 0 after the op list build');

e.hook(CALLPAD + 2, 'DONE-CALL', () => { stage = 'done'; e.stopReason = 'done'; });
e.hook(WPAD + 7, 'DONE-WRITE', () => { stage = 'done'; e.stopReason = 'done'; });
const call = (where, p1, viaPad = CALLPAD, args = null) => {
  for (let a = RESP; a < RESP + 64; a += 4) e.w32(a, 0xEEEEEEEE);
  for (let a = REQ; a < REQ + 64; a += 4) e.w32(a, 0);
  e.w32(REQ + 16, p1);
  cb = null; stage = 'call'; pad = viaPad; entry = where; wargs = args; mode = 'pad';
  for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
  const out = { done: stage === 'done', code: e.r16(RESP), d0: R[D0] >>> 0, cb };
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell'; wargs = null;
  return out;
};
call(LIVE, 0);  // the lab's first call after the builder never reaches its entry (toolslab.mjs): not a check

// 2. live and writes_off
const oldWord = e.r32(PC_OBJECT) >>> 0;
e.w32(FAKE_PC, PC_VTABLE);
e.w32(PC_OBJECT, FAKE_PC);
for (const [p, want, after] of [[1, 0x2001, 0], [0x101, 0x2001, 1], [0, 0x201D, 1], [3, 0x201D, 1], [0x201, 0x201D, 1], [2, 0x2001, 0], [0x102, 0x2001, 1]]) {
  const r = call(LIVE, p);
  const word = e.r32(WRITES_OFF) >>> 0;
  const cbOk = want === 0x2001 ? r.cb && r.cb.param === (p & 0xFF) && r.cb.status === 50 : r.cb === null;
  ok(r.done && r.code === want && word === after && cbOk,
    `live 0x${p.toString(16)}: answer 0x${r.code.toString(16)}, writes_off ${word}, callback ${JSON.stringify(r.cb)}`);
}
e.w32(PC_OBJECT, oldWord);

// 3. the writer
const file0 = e.r32(0xA05B1304);
e.w32(0xA05B1304, 0x60FFF000);  // any nonzero FILE*: the writer tests it for 0 only
for (const [off, session, wantWrites, after] of [[0, 0, 1, 0], [0, 1, 1, 0], [1, 0, 1, 1], [1, 1, 0, 2], [7, 1, 0, 8]]) {
  e.w32(WRITES_OFF, off); e.w16(SESSION, session);
  fw = 0; events = [];
  const r = call(0, 0, WPAD, { d0: 0x100000, a0: BUF });
  const word = e.r32(WRITES_OFF) >>> 0;
  ok(r.done && fw === wantWrites && r.d0 === 0 && events.length === 0 && word === after,
    `writer, writes_off ${off}, session ${session}: fileif_fwrite entered ${fw} times, returned 0x${r.d0.toString(16)}, writes_off after ${word}, events ${events}`);
}
e.w32(WRITES_OFF, 0); e.w16(SESSION, 1);
short = true; fw = 0; events = [];
let r = call(0, 0, WPAD, { d0: 0x100000, a0: BUF });
ok(r.done && fw === 1 && events.includes('4070028'), `writer, short write: error event posted (${events})`);
short = false;
e.w32(0xA05B1304, file0);

// 4. CloseSession
e.w16(SESSION, 1); e.w32(WRITES_OFF, 1);
r = call(0x7F0937BE, 0);
ok(r.done && r.code === 0x2001 && e.r16(SESSION) === 0 && (e.r32(WRITES_OFF) >>> 0) === 0,
  `CloseSession: answer 0x${r.code.toString(16)}, session word ${e.r16(SESSION)}, writes_off ${e.r32(WRITES_OFF) >>> 0}`);
e.w32(WRITES_OFF, 3);
r = call(0x7F089442, 0);
// its hook runs first; the rest of TPC_OFF waits on the USB task, which the lab does not run, so it does not return
ok((e.r32(WRITES_OFF) >>> 0) === 0, `TPC_OFF: writes_off ${e.r32(WRITES_OFF) >>> 0} after its hook (returned: ${r.done})`);
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
