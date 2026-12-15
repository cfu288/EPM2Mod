// nolimitlab.mjs: the boot-lab check of usb-tools-9's 0x948A nolimit (webcam-2). Run from the repository root:
//   emulator/emu-run BUILD.BIN $PWD/experiments/2026-12-13-webcam-rebuild/lab/nolimitlab.mjs
// 1. Runs builder B 0x7F08993C (MTP) through a pad, as TPC_ON calls it, and finds 0x948A in the op list.
// 2. Calls the handler as the dispatcher does on a constructed context: the frame limit word 0xA05B1D44, two track
//    objects (class word at +0, capacity, chunk capacity, count, chunks at +396..+408), the writes-off switch
//    0xBF0EB7FC and the session word 0xA06E034C. log_put is stood in for, so each Debug Log record is seen.
// Checks memory before and after and the records for modes 0, 1 and 2 and every refusal. Exit 0 when all pass.
// The pad mechanics are those of toolslab.mjs (feat/camera-api, experiments/2026-12-11-usb-live-view/scripts).
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../../emulator/e101/machine.mjs';

const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100;
const LIMIT = 0xA05B1D44, SWITCH = 0xBF0EB7FC, SESSION = 0xA06E034C, LOG_PUT = 0x7E4C9531;
const VIDEO = 0xA0F00000, AUDIO = 0xA0F01000, VCLASS = 0x7F030DBC, ACLASS = 0x7F030F04;
const e = createBoot({ blocksDir: process.env.BLOCKS });
const CALLPAD = PAD + 0x800;
e.wr(CALLPAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE]));
let mode = 'shell', saved = null, stage = '', fails = 0, pad = PAD, entry = 0, records = [];
const ok = (cond, what) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${what}`); if (!cond) fails++; };
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') { mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) }; R[A0] = REQ; R[A1] = RESP; R[A2] = entry; R[PC] = pad; return; }
  e.ret(0);
});
e.hook(LOG_PUT, 'LOG', () => { if (mode === 'busy') records.push([R[D0] >>> 0, R[D1] >>> 0, R[A0] >>> 0]); e.ret(0); });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
run(3000);

const disp = (x, at) => (x - at) | 0;
pad = PAD;
e.wr(pad, Uint8Array.from([...((p) => { const d = disp(0x7F08993C, p); return [0xDD, d & 255, (d >> 8) & 255, (d >> 16) & 255, (d >>> 24) & 255, 0x00, 0x04, 0xCB]; })(pad), 0xCA, 0xFE]));
e.hook(pad + 7, 'DONE', () => { stage = 'done'; mode = 'shell'; R[SP] = saved.sp; R[MDR] = saved.mdr; e.ret(0); });
stage = 'builder'; mode = 'pad';
for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
ok(stage === 'done', 'builder B returned to the pad');
let handler = 0;
const root = e.r32(0xA06DFC74) >>> 0;
for (let n = e.r32(root + 12) >>> 0, k = 0; n && k < 200; n = e.r32(n + 12) >>> 0, k++)
  if (e.r16(n) === 0x948A) handler = e.r32(n + 8) >>> 0;
ok(handler >= 0x7F0EB484 && handler < 0x7F0EB800, `0x948A registered, handler 0x${handler.toString(16)}`);
if (!handler) { console.log(`FAIL: ${fails} checks`); process.exit(1); }

e.hook(CALLPAD + 2, 'DONE-CALL', () => { stage = 'done'; e.stopReason = 'done'; });
const call = (p1, p2, p3) => {
  for (let a = RESP; a < RESP + 64; a += 4) e.w32(a, 0xEEEEEEEE);
  for (let a = REQ; a < REQ + 64; a += 4) e.w32(a, 0);
  e.w32(REQ + 16, p1); e.w32(REQ + 20, p2); e.w32(REQ + 24, p3);
  records = []; stage = 'call'; pad = CALLPAD; entry = handler; mode = 'pad';
  for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
  const out = { done: stage === 'done', code: e.r16(RESP), count: e.r32(RESP + 12) >>> 0, records };
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell';
  return out;
};
const track = (at, cls, cap, chunks, n, c) => { e.w32(at, cls); e.w32(at + 396, cap); e.w32(at + 400, chunks); e.w32(at + 404, n); e.w32(at + 408, c); };
const counts = (at) => [e.r32(at + 404) >>> 0, e.r32(at + 408) >>> 0];
const setup = ({ writes = 5, session = 1 } = {}) => {
  e.w32(LIMIT, 47850); e.w32(SWITCH, writes); e.w16(SESSION, session);
  track(VIDEO, VCLASS, 53946, 3597, 50000, 3333); track(AUDIO, ACLASS, 84375, 5625, 70000, 4666);
};
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const EV_NOLIMIT = 3846, EV_WRAP = 3847;

// the lab's first call through the pad does not reach the handler (as in toolslab.mjs): a warm-up, not a check
setup({ session: 0 });
const w = call(3, 0, 0);
console.log(`lab warm-up call (not a check): answer 0x${w.code.toString(16)}`);
// mode 0
setup();
let r = call(0, 0, 0);
ok(r.done && r.code === 0x2001 && e.r32(LIMIT) === 7158278 && same(r.records, [[EV_NOLIMIT, 7158278, 0x2001]]),
  `mode 0: answer 0x${r.code.toString(16)}, limit ${e.r32(LIMIT)}, records ${JSON.stringify(r.records)}`);
// mode 1
setup();
r = call(1, VIDEO, AUDIO);
ok(r.done && r.code === 0x2001 && same(counts(VIDEO), [0, 0]) && same(counts(AUDIO), [0, 0]) && e.r32(LIMIT) === 47850
  && same(r.records, [[EV_WRAP, VIDEO, 50000], [EV_WRAP, AUDIO, 70000]]),
  `mode 1: answer 0x${r.code.toString(16)}, video ${counts(VIDEO)}, audio ${counts(AUDIO)}, records ${JSON.stringify(r.records)}`);
// mode 2, video only
setup();
r = call(2, VIDEO, 0);
ok(r.done && r.code === 0x2001 && same(counts(VIDEO), [53946 - 60, 3597 - 4]) && same(counts(AUDIO), [70000, 4666])
  && same(r.records, [[EV_WRAP, VIDEO, 50000]]),
  `mode 2: answer 0x${r.code.toString(16)}, video ${counts(VIDEO)}, audio untouched ${counts(AUDIO)}`);
// refusals: nothing changes
for (const [what, opts, p, want, wantRecords] of [
  ['card writes on, mode 0', { writes: 0 }, [0, 0, 0], 0x2019, [[EV_NOLIMIT, 47850, 0x2019]]],
  ['no session, mode 0', { session: 0 }, [0, 0, 0], 0x2019, [[EV_NOLIMIT, 47850, 0x2019]]],
  ['card writes on, mode 1', { writes: 0 }, [1, VIDEO, AUDIO], 0x2019, []],
  ['no session, mode 1', { session: 0 }, [1, VIDEO, AUDIO], 0x2019, []],
  ['mode 3', {}, [3, VIDEO, AUDIO], 0x201D, []],
  ['a track with another class word', {}, [1, VIDEO + 4, 0], 0x201D, []],
  ['a cached track address', {}, [1, VIDEO - 0x40000000, 0], 0x201D, []],
  ['an odd track address', {}, [1, VIDEO + 2, 0], 0x201D, []],
]) {
  setup(opts);
  r = call(...p);
  ok(r.done && r.code === want && e.r32(LIMIT) === 47850 && same(counts(VIDEO), [50000, 3333]) && same(counts(AUDIO), [70000, 4666])
    && same(r.records, wantRecords), `${what}: answer 0x${r.code.toString(16)}, nothing changed, records ${JSON.stringify(r.records)}`);
}
for (const [what, n, c] of [['samples over the capacity', 53947, 3333], ['chunks over the capacity', 50000, 3598]]) {
  setup(); e.w32(VIDEO + 404, n); e.w32(VIDEO + 408, c);
  r = call(1, VIDEO, AUDIO);
  ok(r.done && r.code === 0x201D && same(counts(VIDEO), [n, c]) && same(counts(AUDIO), [70000, 4666]) && same(r.records, []),
    `${what}: answer 0x${r.code.toString(16)}, nothing changed`);
}
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
