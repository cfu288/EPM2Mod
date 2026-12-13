// gatelab.mjs: usb-tools-10's vgate (webcam-3). Run on a webcam-3 image:
//   emulator/emu-run BUILD.BIN $PWD/experiments/2026-12-13-webcam-rebuild/lab/gatelab.mjs
// Calls the video track's add-sample (0x7EEAE2BA, as addlab.mjs) on a forged track: with card writes on (or no
// session) a full table is refused as stock; with writes off and a session the gate wraps it to 0, the add goes on,
// and usb_table_wrap is written. log_put is stood in for so its records are seen. The audio gate is not called here.
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';
const e = createBoot({ blocksDir: process.env.BLOCKS });
const PAD = 0x14800, ENTRY = 0x7EEAE2BA;
const TRK = 0xA0F00000, REC = 0xA0F10000, NAL = 0xA0F10100, BUFP = 0xA0F10200, BUF = 0xA0F20000, TAB = 0xA0F30000;
e.wr(PAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE])); // calls (a2); nop; nop; bra .
let mode = 'shell', saved = null, stage = '', args = null, fails = 0;
const ok = (c, w) => { console.log(`${c ? 'PASS' : 'FAIL'} ${w}`); if (!c) fails++; };
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') { mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) };
    R[A0] = args.a0; R[A1] = args.a1; R[D0] = args.d0; R[D1] = 0; R[A2] = ENTRY; R[PC] = PAD; return; }
  e.ret(0);
});
// 0x7EEC6817 sets bit 4 of a per-CPU register 0x98100010/0x98100410 (meaning U); the lab stalls on it, so stand it in
e.hook(0x7EEC6817, 'CPUREG', () => e.ret(3400));
const LOG_PUT = 0x7E4C9531, SWITCH = 0xBF0EB7FC, SESSION = 0xA06E034C;
let records = [];
e.hook(LOG_PUT, 'LOG', () => { if (mode === 'busy') records.push([R[D0] >>> 0, R[D1] >>> 0, R[A0] >>> 0]); e.ret(0); });
e.hook(PAD + 2, 'DONE', () => { stage = 'done'; e.stopReason = 'done'; });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
run(3000);
const zero = (a, n) => { for (let i = 0; i < n; i += 4) e.w32(a + i, 0); };
const sc = e.r32(0x7F030C98) >>> 0; // the start code the parser compares (4 bytes)
const forge = (n, c) => {
  zero(TRK, 0x800); zero(REC, 0x400); zero(TAB, 0x3000);
  e.w32(TRK, 0x7F030DBC); e.w32(TRK + 48, 3003);
  e.w32(TRK + 396, 1000); e.w32(TRK + 400, 100); e.w32(TRK + 404, n); e.w32(TRK + 408, c);
  e.w32(TRK + 1004, TAB); e.w32(TRK + 1048, TAB + 0x1000); e.w32(TRK + 1068, TAB + 0x2000); // chunk, size, sync tables
  e.w32(REC + 4, 1); e.w32(REC + 8, 7); e.w32(REC + 12, 1); e.w32(REC + 16, NAL); e.w32(REC + 20, 1234);
  e.w32(NAL, 1); e.w32(NAL + 4, 0); e.w32(NAL + 8, 16);
  e.w32(BUFP, BUF); e.w32(BUF, sc); e.w32(BUF + 4, 0x65);
};
const call = () => {
  args = { a0: TRK, a1: REC, d0: BUFP }; records = []; stage = 'call'; mode = 'pad';
  for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
  const d0 = R[D0] >>> 0;
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell'; return { done: stage === 'done', d0 };
};
const counts = () => [e.r32(TRK + 404) >>> 0, e.r32(TRK + 408) >>> 0];
const guard = (writes, session) => { e.w32(SWITCH, writes); e.w16(SESSION, session); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
call(); // warm-up: the first pad call may not reach the function (toolslab.mjs)
for (const [what, w, s] of [['card writes on', 0, 1], ['no session', 5, 0]]) {
  guard(w, s); forge(1000, 100);
  const r = call();
  ok(r.done && r.d0 === 0xAB010003 && same(counts(), [1000, 100]) && same(records, []),
    `${what}, full 1000/100: refused as stock (d0 0x${r.d0.toString(16)}), counts ${counts()}, no record`);
}
guard(5, 1); forge(500, 40);
let r = call();
ok(r.done && r.d0 === 0 && same(counts(), [501, 41]) && same(records, []), `writes off, 500/40: ${counts()}, no wrap`);
forge(1000, 100); r = call();
ok(r.done && r.d0 === 0 && same(counts(), [1, 1]) && same(records, [[3847, TRK, 1000]]),
  `writes off, full 1000/100: wrapped and added -> ${counts()} (d0 0x${r.d0.toString(16)}), records ${JSON.stringify(records)}`);
r = call();
ok(r.done && same(counts(), [2, 2]) && same(records, []), `the next add goes on -> ${counts()}`);
forge(600, 100); r = call();
ok(r.done && r.d0 === 0 && same(counts(), [1, 1]) && same(records, [[3847, TRK, 600]]), `chunks full, 600/100: wrapped -> ${counts()}`);
console.log(fails ? `FAIL: ${fails} checks` : 'PASS: all checks'); process.exit(fails ? 1 : 0);
