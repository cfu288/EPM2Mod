// addlab.mjs: does a count written into a track survive the muxer's next add-sample? Calls the video track's
// add-sample (class 0x7F030DBC slot 7 = 0x7EEAE2BA, the `calls` entry of 0x7EEAE2C0) on a forged track.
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
  args = { a0: TRK, a1: REC, d0: BUFP }; stage = 'call'; mode = 'pad';
  for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
  const d0 = R[D0] >>> 0;
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell'; return { done: stage === 'done', d0 };
};
const counts = () => [e.r32(TRK + 404) >>> 0, e.r32(TRK + 408) >>> 0];
call(); // warm-up: the first pad call may not reach the function (toolslab.mjs)
forge(500, 40);
let r = call();
ok(r.done && JSON.stringify(counts()) === '[501,41]' && e.r32(TAB + 0x1000) === 1234, `baseline: 500/40 -> ${counts()} (d0 0x${r.d0.toString(16)})`);
forge(500, 40); e.w32(TRK + 404, 0); e.w32(TRK + 408, 0); // the reset, through the uncached view
r = call();
ok(r.done && JSON.stringify(counts()) === '[1,1]', `reset to 0/0 -> ${counts()} after one add (d0 0x${r.d0.toString(16)})`);
r = call();
ok(r.done && JSON.stringify(counts()) === '[2,2]', `second add -> ${counts()}`);
forge(1000, 100); r = call();
ok(r.done && r.d0 === 0xAB010003 && JSON.stringify(counts()) === '[1000,100]', `full 1000/100 of 1000/100: d0 0x${r.d0.toString(16)}, counts ${counts()}`);
console.log(fails ? `FAIL: ${fails} checks` : 'PASS: all checks'); process.exit(fails ? 1 : 0);
