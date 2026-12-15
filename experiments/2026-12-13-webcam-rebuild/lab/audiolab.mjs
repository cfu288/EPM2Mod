// audiolab.mjs: usb-tools-10's agate (webcam-3), and both gates with the card writes on against stock. Run on a webcam-3 image:
//   emulator/emu-run BUILD.BIN $PWD/experiments/2026-12-13-webcam-rebuild/lab/gatelab.mjs
// Calls the video track's add-sample (0x7EEAE2BA, as addlab.mjs) on a forged track: with card writes on (or no
// session) a full table is refused as stock; with writes off and a session the gate wraps it to 0, the add goes on,
// and usb_table_wrap is written. log_put is stood in for so its records are seen. The audio gate is not called here.
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';
const e = createBoot({ blocksDir: process.env.BLOCKS });
const PAD = 0x14800, VIDEO_ENTRY = 0x7EEAE2BA, AUDIO_ENTRY = 0x7EEB116A;
let ENTRY = VIDEO_ENTRY;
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
const sc = e.r32(0x7F030C98) >>> 0;
const forge = (cls, n, c) => {
  zero(TRK, 0x800); zero(REC, 0x400); zero(TAB, 0x3000);
  e.w32(TRK, cls); e.w32(TRK + 48, cls === 0x7F030DBC ? 3003 : 1024);
  e.w32(TRK + 396, 1000); e.w32(TRK + 400, 100); e.w32(TRK + 404, n); e.w32(TRK + 408, c);
  e.w32(TRK + 1004, TAB); e.w32(TRK + 1048, TAB + 0x1000); e.w32(TRK + 1068, TAB + 0x2000);
  // the audio track's chunk entries: base +208, index +204, 12 bytes each (0x7EEB11E0-0x7EEB11EE)
  if (cls === 0x7F030F04) { e.w32(TRK + 208, TAB + 0x2800); e.w32(TRK + 204, 1); }
  e.w32(REC + 4, 1); e.w32(REC + 8, 7); e.w32(REC + 12, 1); e.w32(REC + 16, NAL); e.w32(REC + 20, 1234);
  e.w32(NAL, 1); e.w32(NAL + 4, 0); e.w32(NAL + 8, 16);
  e.w32(BUFP, BUF); e.w32(BUF, sc); e.w32(BUF + 4, 0x65);
};
// The audio path's next step, 0x7EEB11EA, is a `udf` instruction the emulator does not run (the call stalls there):
// the lab stops each audio call at it, after the capacity test and both counts' increments (0x7EEB11AE-0x7EEB11DF).
let cut = false;
e.hook(0x7EEB11EA, 'A-CUT', () => { if (mode === 'busy') { cut = true; stage = 'done'; e.stopReason = 'done'; } });
// the word the audio add-sample keeps at its (0,sp) (the sample record), read just before and after the hook site
let spWords = [];
e.hook(0x7EEB117D, 'A-BEFORE', () => { if (mode === 'busy') spWords.push(['before', e.r32(R[SP] >>> 0) >>> 0, R[A1] >>> 0]); });
e.hook(0x7EEB1184, 'A-AFTER', () => { if (mode === 'busy') spWords.push(['after', e.r32(R[SP] >>> 0) >>> 0, R[A0] >>> 0]); });
const call = () => {
  args = { a0: TRK, a1: REC, d0: BUFP }; records = []; spWords = []; cut = false; stage = 'call'; mode = 'pad';
  for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
  if (stage !== "done") console.log(`stuck at pc 0x${(R[PC] >>> 0).toString(16)}`);
  const d0 = R[D0] >>> 0;
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell'; return { done: stage === 'done', d0: cut ? 0 : d0, cut };
};
const counts = () => [e.r32(TRK + 404) >>> 0, e.r32(TRK + 408) >>> 0];
const guard = (writes, session) => { e.w32(SWITCH, writes); e.w16(SESSION, session); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const AUDIO = 0x7F030F04, VIDEO = 0x7F030DBC;
const digest = () => { let h = 0; for (const [a, n] of [[TRK, 0x800], [TAB, 0x3000], [REC, 0x100]]) { const b = e.rd(a, n); for (const x of b) h = (h * 31 + x) >>> 0; } return h.toString(16); };
call(); // warm-up
// 1. the normal recording path (card writes on): the same results and memory as stock (compare this part's lines
//    with the same script on the stock image)
for (const [name, entry, cls] of [['video', VIDEO_ENTRY, VIDEO], ['audio', AUDIO_ENTRY, AUDIO]]) {
  ENTRY = entry;
  for (const [n, c] of [[0, 0], [500, 40], [999, 99], [1000, 100]]) {
    guard(0, 1); forge(cls, n, c);
    const r = call();
    console.log(`WRITES-ON ${name} ${n}/${c}: done ${r.done}${r.cut ? ' (cut at the udf)' : ''} d0 0x${r.d0.toString(16)} counts ${counts()} memory ${digest()} records ${records.length}`);
  }
}
if (process.env.STOCK) process.exit(0);  // the stock image has no gate: only part 1
// 2. the audio gate
ENTRY = AUDIO_ENTRY;
for (const [what, w, s] of [['card writes on', 0, 1], ['no session', 5, 0]]) {
  guard(w, s); forge(AUDIO, 1000, 100);
  const r = call();
  ok(r.done && r.d0 === 0xAB010003 && same(counts(), [1000, 100]) && same(records, []),
    `audio, ${what}, full 1000/100: refused as stock (d0 0x${r.d0.toString(16)}), counts ${counts()}`);
}
guard(5, 1); forge(AUDIO, 500, 40);
let r = call();
const a500 = counts();
ok(r.done && a500[0] === 501 && same(records, []), `audio, writes off, 500/40: ${a500} (d0 0x${r.d0.toString(16)}), no wrap`);
forge(AUDIO, 1000, 100); r = call();
ok(r.done && counts()[0] === 1 && same(records, [[3847, TRK, 1000]]),
  `audio, writes off, full 1000/100: wrapped and added -> ${counts()} (d0 0x${r.d0.toString(16)}), records ${JSON.stringify(records)}`);
ok(spWords.length === 2 && spWords[0][1] === REC && spWords[1][1] === REC && spWords[1][2] === TRK,
  `audio: the caller's (0,sp) (the record) and a0 kept across agate: ${JSON.stringify(spWords)}`);
r = call();
ok(r.done && counts()[0] === 2 && same(records, []), `audio, the next add goes on -> ${counts()}`);
console.log(fails ? `FAIL: ${fails} checks` : 'PASS: all checks'); process.exit(fails ? 1 : 0);
