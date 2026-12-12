// noclab.mjs: the emulator part of the card-free encoder probe (ENCODER-NO-CARD.md section 4). Run from the
// repository root:
//   E101_STATE=P.json [E101_CARD=DIR | E101_CD=0] emulator/emu-run IMAGE \
//     $PWD/experiments/2026-12-11-usb-live-view/scripts/noclab.mjs [override] [patch]
// P.json: a P-mode state (emulator/mkstate IMAGE P.json p). DIR: the card; with `patch` it must hold P1.BIN and
// P2.BIN from `noblob.py` (the two 512-byte write-off blobs). E101_CD=0 runs with no card.
// 1. Boots (with one lab stand-in: a lens without trouble), then on the U_SHELL console (as the USB shell): `sdk mediastatus` with no argument, with one, with two;
//    after each it reads the override word 0x602B1FA4. `override` leaves it at 0xF000 for the movie press.
// 2. `patch`: `file cd /`, then `file memload P1.BIN 7e6d70a0 512` and `file memload P2.BIN 7e6f26c0 512`; checks
//    that RAM equals each blob and that the two call sites hold the write-off bytes.
//    `call`: runs the QT_FILE writer directly (section 2b below); `nopress` stops before step 3.
// 3. Presses the movie button as the camera tools do (`ui key skey 4617 0`, 0.5 s, `... 1`), runs 6 s of lab time,
//    presses it again, runs 6 s. Observers (no stand-ins) print each step of the path: the start check and its
//    refusals, the movie API, the recorder, the file reservation, the encoder set-up, the writers, fwrite, fopen,
//    fclose and the app events; at the end the hit counts and the card's files.
// Research code: prints what happened; exit status 0 unless the boot or a check of step 2 fails.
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
for (const ch of ':\r') rx.push(ch.charCodeAt(0));  // a bare ':' gives the console to U_SHELL, the shell of USB op 0x902B
run(1000);

// 1. sdk mediastatus
const ov = () => h(e.r32(0xA02B1FA4));
console.log(`override 0x602B1FA4 at start: ${ov()}`);
for (const l of ['sdk mediastatus', 'sdk mediastatus x f000', 'sdk mediastatus f000', 'sdk mediastatus ffff']) {
  const out = line(l);
  console.log(`> ${l}\n${out.split('\n').slice(0, 14).join('\n')}\n  override now ${ov()}`);
}
if (args.has('override')) console.log(`> sdk mediastatus f000 -> ${line('sdk mediastatus f000').split('\n')[0]}; override ${ov()}`);

// 2. the write-off patch
if (args.has('patch')) {
  console.log('> file cd / ->', line('file cd /'));
  const dir = process.env.E101_CARD;
  for (const [file, adr, site, want] of [['P1.BIN', 0x7E6D70A0, 0x7E6D70C6, '88cbcbcbcbcbcb'], ['P2.BIN', 0x7E6F26C0, 0x7E6F274C, '8ccbcbcbcbcbcb']]) {
    console.log(`> file memload ${file} ${adr.toString(16)} 512 ->`, line(`file memload ${file} ${adr.toString(16)} 512`));
    const blob = fs.readFileSync(`${dir}/${file}`);
    ok(Buffer.from(e.rd(adr, 512)).equals(blob), `RAM ${h(adr)}+512 equals ${file}`);
    ok(Buffer.from(e.rd(site, 7)).toString('hex') === want, `${h(site)} holds ${want}`);
    const unc = ((adr & 0x1FFFFFFF) | 0xA0000000) >>> 0;  // the address `peek` reads on the camera
    ok(Buffer.from(e.rd(unc, 512)).equals(blob), `uncached view ${h(unc)} equals ${file}`);
  }
}

// 2b. `call`: run the QT_FILE writer 0x7E6D70A0 directly, as stream_write calls it, with a stand-in FILE* and a
// fileif_fwrite stand-in that counts and reports a full write. Stock: fwrite is entered once. Patched: never, and
// the writer still returns 0 with no RECMOVIE_ERROR (0x04070028).
if (args.has('call')) {
  let fw = 0;
  e.hook(0x7E5C5339, 'S-FWRITE', () => { fw++; e.ret(R[D1]); });
  const ev0 = counts.get('app-event2') ?? 0, file0 = e.r32(0xA05B1304);
  e.w32(0xA05B1304, 0x60FFF000);  // any nonzero FILE*: the writer only tests it for 0 before the call
  callArgs = { a0: BUF, d0: 0x100000 }; padDone = false; padMode = 'pad';
  for (let i = 0; i < 50 && !padDone; i++) run(100);
  const ret = R[D0] >>> 0;
  if (padDone) for (let k = 0; k < saved.length; k++) R[k] = saved[k];
  padMode = 'shell';
  e.w32(0xA05B1304, file0);
  const ev = (counts.get('app-event2') ?? 0) - ev0;
  console.log(`writer call: ${padDone ? 'returned' : 'did not return'} d0=${h(ret)}; fileif_fwrite entered ${fw} times; app events posted ${ev}`);
  ok(padDone && ret === 0 && ev === 0 && fw === (args.has('patch') ? 0 : 1),
    args.has('patch') ? 'patched writer returns 0, never enters fileif_fwrite, posts no error' : 'stock writer enters fileif_fwrite once and returns 0');
}

// 3. the movie button, as camh264.press_movie
const press = (why) => {
  console.log(`> ui key skey 4617 0 (${why}) ->`, line('ui key skey 4617 0'));
  run(500);
  console.log(`> ui key skey 4617 1 (${why}) ->`, line('ui key skey 4617 1'));
};
if (args.has('nopress')) { console.log(fails ? `FAIL: ${fails} checks` : 'checks passed'); process.exit(fails ? 1 : 0); }
const n0 = events.length;
press('start');
let r = run(6000);
console.log(`after 6 s: ${r.why} at ${h(r.pc)}; GUI state word? override ${ov()}; pool id 89 ${h(e.r32(0xA05B25A4))}`);
press('stop');
r = run(6000);
console.log(`after 6 s more: ${r.why} at ${h(r.pc)}`);
console.log('--- events after the first press');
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
