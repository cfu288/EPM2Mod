// mysetprobe.mjs BIN STATE_IN OUTDIR STEP...: the boot lab's play with traces on the Myset and mode-change paths.
// Research code for the feasibility note of issue 40, after experiments/2026-11-28-snap-focus/scripts/fnprobe.mjs.
// Env: REMAP=from:to changes changeMode's argument (see below). TRACE=addr[:name],... prints d0 d1 a0 when the address runs. STATE_OUT=file saves the settings state at the end.
// Steps: w:MS, key:NAME, hold:NAME:MS[:shotname] (a screenshot while held), shot:NAME, tag:HEX[:I] (u8 prm value),
//        poke8:HEXADDR:VALUE, mem:HEXADDR:LEN (hex dump), work:ID and pokework:ID:VALUE (the mode controller's working set, tag 0x8B64).
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { KEYS, press, release } = await imp('src/boot/e101keys.mjs');
const { R, D0, D1, D2, D3, A0, A1, SP } = await imp('src/boot/bootlab.mjs');

const [bin, stateFile, out, ...steps] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const e = createE101({
  rom: fw.rom, blocks: fw.blocks, flashState: host.readState(stateFile), card: null,
  rtc: host.rtcSeconds('2026-12-03T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
});
const probes = [];
// several probes may share one address: the lab keeps one hook per address, so they are chained here
const chain = new Map();
const addHook = (addr, fn) => { if (!chain.has(addr)) { chain.set(addr, []); e.hook(addr, 'probe' + addr.toString(16), () => { for (const f of chain.get(addr)) f(); }); } chain.get(addr).push(fn); };
const h = (v) => '0x' + (v >>> 0).toString(16);
const tagPtr = (hex, i = 0) => (e.r32(0x603A0E38 + 8 * (parseInt(hex, 16) >> 4) + 4) + Number(i)) >>> 0;
for (const t of (process.env.TRACE ?? '').split(',').filter(Boolean)) {
  const [a, name] = t.split(':');
  addHook(parseInt(a, 16), () => probes.push(`${name ?? a}(d0 ${h(R[D0])} d1 ${h(R[D1])} a0 ${h(R[A0])} a1 ${h(R[A1])})`));
}
// STACK=addr,...: when the address runs, print the words on the stack that point into code (a rough call chain)
for (const a of (process.env.STACK ?? '').split(',').filter(Boolean)) {
  addHook(parseInt(a, 16), () => {
    const sp = R[SP] >>> 0, out = [];
    for (let i = 0; i < 400 && out.length < 28; i++) { const v = e.r32(sp + 4 * i) >>> 0; if (v >= 0x7E421020 && v < 0x7F200000) out.push(h(v)); }
    probes.push(`STACK at ${a}: ${out.join(' ')}`);
  });
}
// GUILOG=regex: print the GUI's own log names (a1 of 0x7ECE6333 / 0x7ECE631E) that match, with d0
if (process.env.GUILOG) {
  const re = new RegExp(process.env.GUILOG);
  const cstr = (a) => { let t = ''; for (let i = 0; i < 80; i++) { const c = (e.r32((a + i) & ~3) >>> (8 * ((a + i) & 3))) & 0xff; if (!c) break; t += String.fromCharCode(c); } return t; };
  for (const a of [0x7ECE6333, 0x7ECE631E]) addHook(a, () => { const t = cstr(R[A1] >>> 0); if (re.test(t)) probes.push(`log "${t.trim()}" ${R[D0] | 0}`); });
}
// SETD0=addr:value,...: d0 := value when the address runs (a stand-in for a switch the lab does not model)
for (const t of (process.env.SETD0 ?? '').split(',').filter(Boolean)) { const [a, v] = t.split(':'); addHook(parseInt(a, 16), () => { R[D0] = Number(v); }); }
// REMAP=from:to[,from:to]: the function at REMAPAT (default changeMode 0x7E9E728B) gets d0 = `to` when it is called with `from`
const remap = Object.fromEntries((process.env.REMAP ?? '').split(',').filter(Boolean).map((x) => x.split(':').map(Number)));
addHook(parseInt(process.env.REMAPAT ?? '7E9E728B', 16), () => { const m = R[D0] >>> 0; if (remap[m] !== undefined) { R[D0] = remap[m]; probes.push(`REMAP ${process.env.REMAPAT ?? 'changeMode'} ${m} -> ${remap[m]}`); } });
const run = (ms) => { const r = e.run({ maxLabMs: ms, maxMs: 600000 }); if (r.why !== 'labtime') { console.log('STOP', JSON.stringify(r), 'pc', h(r.pc ?? 0), '| probes so far:', probes.join(' | ')); if (process.env.STATE_OUT) { host.writeState(process.env.STATE_OUT, e.flashStateDoc()); console.log('state at the stop saved to', process.env.STATE_OUT); } process.exit(2); } };
fs.mkdirSync(out, { recursive: true });
run(1500);
for (const step of steps) {
  const f = step.split(':');
  if (f[0] === 'w') run(Number(f[1]));
  else if (f[0] === 'key' || f[0] === 'hold') {
    if (!KEYS[f[1]]) { console.log('unknown key', f[1]); process.exit(2); }
    press(e, f[1]); run(f[0] === 'hold' ? Number(f[2]) : 120);
    if (f[3]) host.writePng(path.join(out, f[3] + '.png'), compose(e));
    if (f[0] === 'hold' && f[4]) for (const t of f[4].split('+')) { const p = tagPtr(t); probes.push(`held: tag 0x${t} = ${e.r32(p & ~3) >>> (8 * (p & 3)) & 0xff}`); }
    release(e, f[1]); run(400);
  } else if (f[0] === 'down') { press(e, f[1]); run(Number(f[2] ?? 300));      // down:KEY[:MS] and up:KEY: a key held over other steps
  } else if (f[0] === 'up') { release(e, f[1]); run(Number(f[2] ?? 400));
  } else if (f[0] === 'shot') host.writePng(path.join(out, f[1] + '.png'), compose(e));
  else if (f[0] === 'tag') { const p = tagPtr(f[1], f[2]); console.log(`tag 0x${f[1]}[${f[2] ?? 0}] at ${h(p)} = ${(e.r32(p & ~3) >>> (8 * (p & 3))) & 0xff}`); }
  else if (f[0] === 'work') {   // work:ID: the mode controller's working set (tag 0x8B64, 2 x 701 u32) for setting ID
    const w = tagPtr('8b64'), id = Number(f[1]);
    console.log(`work[${id}] = ${e.r32(w + 4 * id)} / ${e.r32(w + 4 * (701 + id))} (set at ${h(w)})`);
  } else if (f[0] === 'pokework') {   // pokework:ID:VALUE: write both planes of the working set
    const w = tagPtr('8b64'), id = Number(f[1]), v = Number(f[2]);
    for (const a of [w + 4 * id, w + 4 * (701 + id)]) e.wr(a, new Uint8Array([v & 255, (v >> 8) & 255, 0, 0]));
    console.log(`poked work[${id}] := ${v}`);
  } else if (f[0] === 'bank') {   // bank:B:ID: setting ID in Myset bank B (tag 0x85D4, 9 x 2 x 701 u32), both planes
    const w = tagPtr('85d4'), b = Number(f[1]), id = Number(f[2]);
    console.log(`bank ${b} [${id}] = ${e.r32(w + 4 * (1402 * b + id))} / ${e.r32(w + 4 * (1402 * b + 701 + id))}`);
  } else if (f[0] === 'poke8') {   // poke8:HEXADDR:VALUE: write one byte of memory (segment 3 is RAM after the start)
    const a = parseInt(f[1], 16); e.wr(a, new Uint8Array([Number(f[2]) & 255])); console.log(`poked ${h(a)} := ${Number(f[2])}`);
  } else if (f[0] === 'mem') {
    const a = parseInt(f[1], 16), n = Number(f[2]); let s = '';
    for (let i = 0; i < n; i++) { const v = (e.r32((a + i) & ~3) >>> (8 * ((a + i) & 3))) & 0xff; s += v.toString(16).padStart(2, '0') + ((i & 15) === 15 ? '\n' : ' '); }
    console.log(`mem ${h(a)}:\n${s}`);
  } else { console.log('unknown step', step); process.exit(2); }
  if (probes.length) console.log(`[${step}] ` + probes.join(' | '));
  probes.length = 0;
}
if (process.env.STATE_OUT) { host.writeState(process.env.STATE_OUT, e.flashStateDoc()); console.log('state saved to', process.env.STATE_OUT, 'bankSaveSeen', e.bankSaveSeen); }
console.log('done at lab ms', e.labMs().toFixed(0), '| errors', e.errLog.length, e.errLog.slice(-2).join(' ; '));
