// rawedit.mjs STEP...: steps (w:MS, key:NAME[:MS], shot:NAME) with the stand-ins that let a RAW development run to the
// card without an image engine. Research code: emulator/boot/artbkt.mjs without the ART BKT hooks, with COUNT and
// CARDOUT. Run: emulator/emu-run IMAGE /path/to/rawedit.mjs STEP...   Env: E101_STATE, E101_CARD, E101_RTC, SHOTS,
//   STANDIN=1: skip play_cic_decode_raw and the histogram statistics, and treat the image-engine blocks as storage.
import fs from 'node:fs';
const ROOT = new URL('../../../emulator/e101/', import.meta.url).href;
const { createBoot, listFat, backtrace } = await import(ROOT + 'boot.mjs');
const { KEYS, press, release } = await import(ROOT + 'keys.mjs');
const { screenshot } = await import(ROOT + 'screen.mjs');
const { R, PC, SP, PSW, D0, D1, A0, A1, A2, A3, MDR } = await import(ROOT + 'machine.mjs');
const e = createBoot({ blocksDir: process.env.BLOCKS });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const ms = () => Number((e.m.devices.clock.t / 1e6).toFixed(1));
const hex = (v) => (v >>> 0).toString(16);
const say = (...a) => console.log(ms(), ...a);
if (process.env.STANDIN) {
  for (let b = 0x99000000; b < 0x9B000000; b += 0x100000) { try { e.block(b, 'scratch plain ' + hex(b)); } catch { /* a device block */ } }
  e.hook(0x7E947D61, 'stand-in: cic decode', () => { R[D0] = 0; R[PC] = 0x7E947D68 | 0; });
  e.hook(0x7E575651, 'stand-in: statistics', () => e.ret(0));
}
const N = { 0x7EAD0163: 'ERaw state_start_current_mode', 0x7EAD1AE1: 'ERaw save_current_start', 0x7EAD3430: 'ERaw end_current_mode_edit',
  0x7E94B011: 'play_save_raw', 0x7E688268: 'api_rec_Reserve_Media' };
const desc = () => Buffer.from(e.rd(0x605BAEC0, 32)).toString('latin1').replace(/\0.*$/, '').trimEnd();  // EXIF ImageDescription
// SAY=hex:name,...: print the time when the address runs (the order of two routines)
for (const t of (process.env.SAY ?? '').split(',').filter(Boolean)) { const [a, n] = t.split(':'); N[parseInt(a, 16)] = n ?? a; }
for (const [a, n] of Object.entries(N)) e.hook(Number(a), n, () => say(n, n.includes('save_current') ? `(ImageDescription "${desc()}")` : ''));
e.hook(0x7EDF7F60, 'cb', () => { if ((R[D1] >>> 0) !== 3) say('CB cmd', R[D0] >>> 0, 'status', R[D1] >>> 0, 'result', hex(R[A1])); });
e.hook(0x7E457CED, 'prm_set', () => { if ((R[D0] & 0xffff) === 0x9481) say('PRM_SET 0x9481 =', R[A1] >>> 0, 'from', hex(R[MDR])); });
e.hook(0x7E70DC24, 'rec_art_set_exif_data', () => say('developer: take', hex(R[A0]), 'mode byte +16479 =', e.rd(((R[A0] >>> 0) + 16479) >>> 0, 1)[0]));
// COUNT=hex[:name],...: how often each address runs. CARDOUT=folder: the files of the card's root after the run.
const counts = new Map();
for (const t of (process.env.COUNT ?? '').split(',').filter(Boolean)) { const [a, n] = t.split(':'); counts.set(n ?? a, 0); e.hook(parseInt(a, 16), 'count ' + a, () => counts.set(n ?? a, counts.get(n ?? a) + 1)); }
const fin = (why) => {
  if (counts.size) console.log('counts ' + [...counts].map(([a, n]) => `${a}=${n}`).join(' '));
  if (process.env.CARDOUT && e.card) {
    fs.mkdirSync(process.env.CARDOUT, { recursive: true });
    for (const x of listFat(e.card.img)) if (x.path.lastIndexOf('/') === 0) fs.writeFileSync(`${process.env.CARDOUT}/${x.path.slice(1)}`, x.data());
  }
  if (process.env.HEADS && e.card) {  // the first 64 KB of each JPEG (the EXIF block), for exiftool
    fs.mkdirSync(process.env.HEADS, { recursive: true });
    for (const x of listFat(e.card.img)) if (/\.JPG$/.test(x.path)) fs.writeFileSync(`${process.env.HEADS}/${x.path.split('/').pop()}`, x.data().subarray(0, 65536));
  }
  const files = e.card ? listFat(e.card.img).filter((f) => /DCIM/.test(f.path)).map((f) => `${f.path} ${f.size}`) : [];
  console.log(JSON.stringify({ end: why, ms: ms(), pc: hex(R[PC]), files, errlog: e.errLog.slice(-6), problem: e.m.cores.problem()?.message ?? 'none' }));
};
const run = (t) => { const r = e.run({ maxLabMs: t, maxMs: 1800000 }); if (r.why !== 'labtime') { fin(r); console.log(backtrace(e, R[SP] >>> 0, 10).join(' | ')); process.exit(2); } };
run(Number(process.env.BOOTMS || 1500));
for (const step of process.argv.slice(2)) {
  const f = step.split(':');
  console.log('STEP', step, ms());
  if (f[0] === 'w') run(Number(f[1]));
  else if (f[0] === 'key') { if (!KEYS[f[1]]) { console.log('unknown key', f[1]); process.exit(2); } press(e, f[1]); run(Number(f[2] || 120)); release(e, f[1]); run(400); }
  else if (f[0] === 'shot') { fs.mkdirSync(process.env.SHOTS, { recursive: true }); screenshot(e, `${process.env.SHOTS}/${f[1]}.png`); }
  else { console.log('unknown step', step); process.exit(2); }
}
fin('done');
