// movlab.mjs: the emulator part of the `mov exec` probe (ENCODER-DIRECT.md section 7). Run from the repository
// root:
//   E101_STATE=STATE.json [E101_CARD=DIR | E101_CD=0] emulator/emu-run IMAGE \
//     $PWD/experiments/2026-12-11-usb-live-view/scripts/movlab.mjs [through]
// STATE.json: a P-mode or movie-mode state (emulator/mkstate IMAGE STATE.json p|movie). E101_CD=0 runs with no card.
// Boots with noclab.mjs's two lab stand-ins (a lens without trouble; a divisor of 0 becomes 1), gives the console to
// U_SHELL (the shell of USB op 0x902B), then sends `mov through`, `mov get`, `mov exec 1`, runs 6 s of lab time,
// `mov through`, `mov exec 2`, runs 6 s, `mov through`. Observers print each step: MOV_TASK RECORD_START 0x7E6C3F85
// and RECORD_END 0x7E6C3F9A, the pool-and-pipeline state 0x7E6C4C41, MOVREC record_start 0x7E6ED5FC, the encoder
// set-up, the file calls, the app events and the GUI start check (which `mov exec` should never enter).
// `through`: only the read lines and `app show hist`, then stop.
// Research code (copies noclab.mjs's set-up): exit status 0 if the boot and every line got a prompt back.
import fs from 'node:fs';
import { createBoot, listFat } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, D0, D1, D2, D3, MDR } from '../../../emulator/e101/machine.mjs';

const args = new Set(process.argv.slice(2));
const e = createBoot({ blocksDir: process.env.BLOCKS });
const labMs = () => e.m.devices.clock.t / 1e6;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 900000 });
const h = (x) => '0x' + (x >>> 0).toString(16);
const str = (a) => { a >>>= 0; if (a < 0x60000000) return ''; const b = e.rd(a, 80); const z = b.indexOf(0); return Buffer.from(b.subarray(0, z < 0 ? 80 : z)).toString('latin1'); };
let fails = 0;
const ok = (c, what) => { console.log(`${c ? 'PASS' : 'FAIL'} ${what}`); if (!c) fails++; };

const rx = [];
// The call pad (as ramlab.mjs): written before the boot, because the lab keeps code it has decoded. It runs
// `call 0x7E6D70A0,[d2,d3,a2],16` as stream_write does (0x7E6D6F28), then stops at its end.
const PAD = 0x14000, BUF = 0x16000;
const rel = (0x7E6D70A0 - PAD) | 0;
e.wr(PAD, Uint8Array.from([0xDD, rel & 255, (rel >> 8) & 255, (rel >> 16) & 255, (rel >>> 24) & 255, 0xE0, 0x10, 0xCB, 0xCA, 0xFE]));
let padMode = 'shell', saved = null, callArgs = null, padDone = false;
e.hook(PAD + 7, 'PAD-DONE', () => { padDone = true; e.stopReason = 'pad'; });
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (padMode === 'pad') {
    padMode = 'busy'; saved = Array.from(R);
    R[A0] = callArgs.a0; R[D0] = callArgs.d0; R[PC] = PAD; return;
  }
  e.ret(rx.length ? 1 : 0);
});
e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });

// Observers: print at most `max` hits of each, count them all.
const counts = new Map(), events = [];
const obs = (pc, name, fmt = () => '', max = 6) => e.hook(pc, name, () => {
  const n = (counts.get(name) ?? 0) + 1; counts.set(name, n);
  if (n <= max) events.push(`${labMs().toFixed(1)} ms ${name} ${fmt()}`);
});
obs(0x7EA928E6, 'isTakeEnable', () => `kind d0=${R[D0]} d1=${R[D1]}`, 40);
obs(0x7EA9298B, 'media-state(4)', () => `= ${h(R[D0])}`, 40);
obs(0x7EA924A7, 'isMediaFreeMovie');
obs(0x7EA87BFC, 'REFUSAL', () => `code ${h(R[D0])} line ${R[D1]} ${str(R[A1])}`, 20);
obs(0x7E681C99, 'api_movie_Start_Record_Movie');
obs(0x7E6C3F85, 'MOV_CMD RECORD_START');
obs(0x7E6C3F9A, 'MOV_CMD RECORD_END');
obs(0x7E6ED5FC, 'record_start');
obs(0x7E6EE106, 'state_aud_wait', () => `limit(40)=${e.r32(0xA05B1D44)}`, 2);
obs(0x7E6EE006, 'limit-check', () => '', 2);
obs(0x7E6EE9BC, 'frame-in', () => '', 2);
obs(0x7E6D7442, 'IMDF50 reserve');
obs(0x7E6D74A6, 'IMDF51 record end');
obs(0x7E6D74E7, 'IMDF56 cancel');
obs(0x7E6D80B3, 'rec_init');
obs(0x7E6D8554, 'rec_start');
obs(0x7E6D860B, 'rec_end');
obs(0x7E6D8668, 'rec_free');
obs(0x7EEC1BEA, 'AVSCA init');
obs(0x7EEA2DFC, 'AFileSink write', () => `len d0=${R[D0]}`);
obs(0x7E6D70A0, 'QT_FILE write', () => `size d0=${R[D0]} d1=${R[D1]} FILE*=${h(e.r32(0xA05B1304))}`);
obs(0x7E6D70C6, 'QT_FILE call site', () => `size d2=${R[D2]}`);
obs(0x7E6F26D1, 'MOV_FILE write');
obs(0x7E5C5339, 'fileif_fwrite', () => `a0=${h(R[A0])} d0=${R[D0]} d1=${R[D1]} from ${h(R[MDR])}`, 20);
obs(0x7E5C52DC, 'fileif_fopen', () => `${str(R[A0])} mode ${str(R[A1])} from ${h(R[MDR])}`, 20);
obs(0x7E5C5308, 'fileif_fclose', () => `from ${h(R[MDR])}`, 20);
obs(0x7E6D7109, 'QT_FILE close');
obs(0x7E880EFF, 'app-event', () => `${h(R[D0])} ${h(R[D1])}`, 20);
obs(0x7E880F0C, 'app-event2', () => `${h(R[D0])} ${h(R[D1])}`, 20);
for (const p of [0x7E6D1406, 0x7E6D144F, 0x7E6D13BD]) obs(p, 'MOV print', () => str(R[A0]).trim(), 40);

// Lab stand-in (the lab has no lens): api_rec_Get_Lens_Trouble_Status answers 0, as with a lens fitted. Without it
// every movie press is refused at 0x7EA92BCB (code 0x20011, line 14680), after the media checks have passed.
e.hook(0x7E68ACE4, 'S-LENSOK', () => e.ret(0));
// Lab stand-in: 0x7E6904E7, reached from the movie start, divides by a value the lab leaves 0 (no lens or sensor
// data); a divisor of 0 becomes 1 so the start goes on (the result is not used by this probe).
const div0 = [];
e.hook(0x7E69053A, 'S-DIV0-MOV', () => { if ((R[D1] >>> 0) === 0) { R[D1] = 1; div0.push(labMs().toFixed(1)); } });

obs(0x7E6C4C41, 'MOV_TASK pool+pipeline state');
obs(0x7E6C4F30, 'MOV_TASK next state 0x7E6C4F30');
obs(0x7E6D1A9B, 'mov exec handler', () => `argc ${R[D0]}`);
obs(0x7E6DDA43, 'MOV queue post', () => `cmd d1=${h(R[D1])}`, 20);

R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const boot = run(3500);
ok(boot.why === 'labtime', `boot: ${boot.why} at ${h(boot.pc)}`);

const line = (text, ms = 5000) => {
  const c0 = e.console.length, t0 = labMs();
  for (const ch of text + '\r') rx.push(ch.charCodeAt(0));
  while (labMs() - t0 < ms) {
    const r = run(100);
    if (r.why !== 'labtime') return `(lab stopped: ${r.why} at ${h(r.pc)})`;
    const out = e.console.slice(c0), at = out.indexOf(text);
    if (at >= 0 && out.indexOf('USR> ', at) >= 0) return out.slice(at + text.length).replace('USR> ', '').trim();
  }
  return '(no prompt)';
};

for (const ch of ':\r') rx.push(ch.charCodeAt(0));  // a bare ':' gives the console to U_SHELL
run(1000);

const words = () => `cmdmask 0x605B03D4=${h(e.r32(0xA05B03D4))} movrec state 0x605B1F48=${h(e.r32(0xA05B1F48))} pool id89=${h(e.r32(0xA05B25A4))}`;
const say = (l, ms) => {
  const out = line(l, ms);
  const bad = out.startsWith('(');
  ok(!bad, `> ${l} answered`);
  console.log(`> ${l}\n${out.split('\n').slice(0, 20).join('\n')}\n  ${words()}`);
};
console.log(`before: ${words()}`);
say('mov through');
say('mov get');
if (args.has('through')) {
  // `through`: the read lines only, then a line of another family to show the shell and the GUI still answer
  say('mov through');
  say('app show hist');
  if (e.card) console.log(`card: ${e.card.reads} blocks read, ${e.card.writes} written`);
  console.log(fails ? `FAIL: ${fails} checks` : 'checks passed');
  process.exit(fails ? 1 : 0);
}
const n0 = events.length;
say('mov exec 1');
let r = run(6000);
console.log(`after 6 s: ${r.why} at ${h(r.pc)}`);
say('mov through');
say('mov exec 2');
r = run(6000);
console.log(`after 6 s more: ${r.why} at ${h(r.pc)}`);
say('mov through');
console.log('--- events after `mov exec 1`');
for (const ev of events.slice(n0)) console.log(ev);
console.log(`S-DIV0-MOV stood in ${div0.length} times`);
console.log('--- hit counts');
for (const [k, v] of counts) console.log(`${k}: ${v}`);
if (e.card) {
  console.log(`card: ${e.card.reads} blocks read, ${e.card.writes} written`);
  for (const f of listFat(e.card.img)) console.log(`  ${f.path} ${f.size} B`);
}
console.log(fails ? `FAIL: ${fails} checks` : 'checks passed');
process.exit(fails ? 1 : 0);
