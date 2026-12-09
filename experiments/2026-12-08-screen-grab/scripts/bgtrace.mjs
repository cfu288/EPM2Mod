// bgtrace.mjs BIN OUTDIR STEP...: the boot lab with a made-up picture area, to see where the firmware puts a menu's
// background picture (NOTES.md section 6). Research code. Run it with tools/node.sh node and OM_EMU_DIR set.
// Env: JPG=file is the one picture every record of the made-up directory at flash 0x41040000 names (640 x 480).
//   APIFAKE=80:5,80:1 gives the lab's stand-in for PLAY_MAIN back (default here: none, so the ROM load runs).
//   RET0=addr,... answers the function with 0 and prints d0, d1 and 52 words at a0 (7E945357: the IMG engine job
//   of the decode and of the resize, which the lab cannot run). FN=addr:name[:words],... prints each call's d0,
//   d1, a0 and its return value. STACK=addr,... prints the code words on the stack. STATE=file is a settings state.
// Steps: w:MS, key:NAME[:MS], shot:NAME, mem:HEXADDR:WORDS, dump:HEXADDR:BYTES:FILE, find:HEX+HEX (RAM words equal
//   to a value). After each step it prints the API messages and the display controller's registers that changed.
import fs from 'node:fs';
import path from 'node:path';
const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { KEYS, press, release } = await imp('src/boot/e101keys.mjs');
const { R, D0, D1, D2, D3, A0, A1, SP, MDR } = await imp('src/boot/bootlab.mjs');
const [bin, out, ...steps] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const e = createE101({ rom: fw.rom, blocks: fw.blocks, flashState: process.env.STATE ? host.readState(process.env.STATE) : null, card: null,
  rtc: host.rtcSeconds('2026-12-03T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  apiFake: (process.env.APIFAKE ?? '').split(',').filter(Boolean) });
const h = (v) => '0x' + (v >>> 0).toString(16);
const L = [];
const say = (s) => L.push(`${e.labMs().toFixed(1)} ${s}`);
// the synthetic picture area: every record names one JPEG
if (process.env.JPG) {
  const jpg = fs.readFileSync(process.env.JPG), dir = Buffer.alloc(8192, 0xff);
  for (let n = 0; n < 510; n++) { dir.writeUInt32LE(0x41042000, 32 + 16 * n); dir.writeUInt32LE(jpg.length, 36 + 16 * n); dir.writeUInt32LE(0, 40 + 16 * n); dir.writeUInt32LE(0, 44 + 16 * n); }
  e.flash.add(0x41040000, new Uint8Array(dir), 'synthetic picture directory');
  e.flash.add(0x41042000, new Uint8Array(jpg), 'synthetic picture');
}
const chain = new Map();
const addHook = (addr, fn) => { if (!chain.has(addr)) { chain.set(addr, []); e.hook(addr, 'p' + addr.toString(16), () => { for (const f of chain.get(addr)) f(); }); } chain.get(addr).push(fn); };
const words = (a, n) => Array.from({ length: n }, (_, i) => (e.r32(a + 4 * i) >>> 0).toString(16)).join(' ');
const stack = () => { const sp = R[SP] >>> 0, o = []; for (let i = 0; i < 300 && o.length < 14; i++) { const v = e.r32(sp + 4 * i) >>> 0; if (v >= 0x7E421020 && v < 0x7F200000) o.push(v.toString(16)); } return o.join(' '); };
// name(d0,d1,a0) and its return value (hook at the return address in MDR)
const rets = new Set();
const fn = (addr, name, extra) => addHook(addr, () => {
  const ra = R[MDR] >>> 0, d0 = R[D0], d1 = R[D1], a0 = R[A0];
  const tag = `${name}(d0 ${h(d0)} d1 ${h(d1)} a0 ${h(a0)})${extra ? ' ' + extra() : ''}`;
  const depth = R[SP] >>> 0;
  pend.push({ ra, tag, depth });
  if (!rets.has(ra)) { rets.add(ra); addHook(ra, () => { for (let i = pend.length - 1; i >= 0; i--) if (pend[i].ra === (ra) ) { say(`${pend[i].tag} -> d0 ${h(R[D0])} a0 ${h(R[A0])}`); pend.splice(i, 1); break; } }); }
});
const pend = [];
for (const t of (process.env.FN ?? '').split(',').filter(Boolean)) { const [a, n, w] = t.split(':'); fn(parseInt(a, 16), n ?? a, w ? () => `[a0: ${words(R[A0] >>> 0, Number(w))}]` : null); }
for (const t of (process.env.RET0 ?? '').split(',').filter(Boolean)) addHook(parseInt(t, 16), () => { say(`RET0 ${t} d0 ${h(R[D0])} d1 ${h(R[D1])} a0 ${h(R[A0])} [a0: ${words(R[A0] >>> 0, 52)}] stack ${stack()}`); e.ret(0); });
for (const t of (process.env.STACK ?? '').split(',').filter(Boolean)) addHook(parseInt(t, 16), () => say(`STACK ${t}: ${stack()}`));
const run = (ms) => { const r = e.run({ maxLabMs: ms, maxMs: 900000 }); if (r.why !== 'labtime') { console.log(L.join('\n')); console.log('STOP', JSON.stringify(r)); process.exit(2); } };
fs.mkdirSync(out, { recursive: true });
const regs = () => { const o = {}; for (let a = 0; a < 0x300; a += 4) { const v = e.store.get(0x9A900000 + a); if (v !== undefined) o[a.toString(16)] = v >>> 0; } return o; };
run(Number(process.env.BOOTMS ?? 1500));
let before = regs(); let tl = 0;
const flush = (step) => {
  console.log(`== ${step}`); console.log(L.join('\n')); L.length = 0;
  for (; tl < e.takeLog.length; tl++) console.log('  api ' + e.takeLog[tl]);
  const now = regs(); for (const k of Object.keys(now)) if (now[k] !== before[k]) console.log(`  dispreg +0x${k}: ${h(before[k] ?? 0)} -> ${h(now[k])}`); before = now;
};
flush('boot');
for (const step of steps) {
  const f = step.split(':');
  if (f[0] === 'w') run(Number(f[1]));
  else if (f[0] === 'key') { press(e, f[1]); run(120); release(e, f[1]); run(Number(f[2] ?? 600)); }
  else if (f[0] === 'shot') host.writePng(path.join(out, f[1] + '.png'), compose(e));
  else if (f[0] === 'mem') console.log(`mem ${f[1]}: ${words(parseInt(f[1], 16), Number(f[2]))}`);
  else if (f[0] === 'dump') { const a = parseInt(f[1], 16), n = Number(f[2]); fs.writeFileSync(path.join(out, f[3]), e.rd(a, n)); }
  else if (f[0] === 'find') { const want = f[1].split('+').map((x) => parseInt(x, 16) >>> 0), hits = {}; const buf = Buffer.from(e.rd(0x60000000, 0x700000)); for (let o = 0; o < buf.length; o += 2) { const v = buf.readUInt32LE(o > buf.length - 4 ? buf.length - 4 : o), w = buf.readUInt16LE(o); for (const x of want) if ((x > 0xffff && v === x) || (x <= 0xffff && w === x)) (hits[x.toString(16)] ??= []).push((0x60000000 + o).toString(16)); } console.log('find ' + JSON.stringify(hits)); }
  flush(step);
}
console.log('done', e.labMs().toFixed(0), 'errors', e.errLog.length, e.errLog.slice(-6).join(' ; '));
