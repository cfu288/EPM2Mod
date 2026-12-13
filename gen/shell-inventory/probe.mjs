// probe.mjs: boot the stock firmware in the om-emu boot lab, type shell lines on its debug console, and report for
// each line every word the shell compared the word qzqz with (the strcmp oracle) and every code address that
// read it (a compare the oracle does not see shows up there).
// Run through emulator/emu-run IMAGE gen/shell-inventory/probe.mjs LINE... (inventory.py does this).
// Env: BOOTMS (default 3000), CMDMS (the longest wait for the prompt, default 3000), TAILMS (default 300).
// BOOTWALL: the real-time cap of one run step of a line, in ms (default 15000); see run below.
import { createBoot } from '../../emulator/e101/boot.mjs';
import { mem } from '../../emulator/e101/machine.mjs';
import { R, PC, SP, PSW, MDR, A0, A1, A3, D3 } from '../../emulator/e101/machine.mjs';

const PROBE = 'qzqz';          // a word no table holds: every compare with it fails, so the shell tries them all
const COMPARES = [0x7E500DCA, 0x7E50831A];  // strcmp(a0, a1) of the dispatcher and most sub-dispatchers; a second copy (per wdt)
const DISPATCH = 0x7E503C87;   // the U_SHELL dispatcher's loop: a3 = argv, d3 = argc
const env = process.env;
const e = createBoot({ blocksDir: env.BLOCKS });
const rx = [];
e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
let cur = null;  // the line being run: {probe, words: Map word -> site, reads: Set pc}
for (const at of COMPARES) e.hook(at, 'strcmp', () => {
  if (!cur || cur.at < 0) return;
  const a = e.cstr(R[A0] >>> 0, 64), b = e.cstr(R[A1] >>> 0, 64), ra = R[MDR] >>> 0;
  const other = a === cur.probe ? [b, R[A1]] : b === cur.probe ? [a, R[A0]] : null;
  if (other && !cur.words.has(other[0])) cur.words.set(other[0], { site: ra, str: other[1] >>> 0 });
});
e.hook(DISPATCH, 'dispatch', () => {
  if (!cur || cur.argv) return;
  const argc = R[D3] | 0, argv = R[A3] >>> 0;
  cur.argv = [];
  for (let i = 0; i < argc && i < 16; i++) cur.argv.push(e.r32(argv + 4 * i));
  const tok = cur.at >= 0 ? cur.argv[cur.at] : 0;
  if (tok) mem.setWatchpoints([{ id: 1, lo: tok, hi: tok + cur.probe.length + 1, kind: 1, stop: false }],
    { stop() {}, log(r) { if (cur) cur.reads.add(r.pc >>> 0); } });
});
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const labMs = () => e.m.devices.clock.t / 1e6;
let dead = null;
// A step that ends on the real-time cap with the lab clock moved is only slow on this computer: it goes on. With the
// clock still, the lab has stopped (a sleep with no wake, a spin): the boot ends there. So a result does not depend
// on the computer's speed.
const run = (ms, wall = Number(env.BOOTWALL || 15000)) => {
  const end = labMs() + ms;
  while (!dead) {
    const l0 = labMs(), r = e.run({ maxLabMs: end - l0, maxMs: wall });
    if (r.why === 'labtime') return r;
    if (r.why === 'maxMs' && labMs() > l0) continue;
    dead = r.why === 'maxMs' ? { why: 'the lab clock stopped' } : r;
  }
  return dead;
};
run(Number(env.BOOTMS || 3000), 600000);
const say = (o) => console.log(JSON.stringify(o));
const hx = (n) => '0x' + (n >>> 0).toString(16).toUpperCase().padStart(8, '0');
rx.push(...':\r'.split('').map((c) => c.charCodeAt(0)));
run(500);
say({ boot: true, stop: dead });
for (const line of process.argv.slice(2)) {
  const toks = line.trim().split(/\s+/);
  cur = { probe: PROBE, at: toks.indexOf(PROBE), words: new Map(), reads: new Set(), argv: null };
  const c0 = e.console.length, t0 = labMs();
  for (const ch of line + '\r') rx.push(ch.charCodeAt(0));
  let prompt = false;
  while (!dead && labMs() - t0 < Number(env.CMDMS || 3000)) {
    run(50);
    const text = e.console.slice(c0), echo = text.indexOf(line);
    if (echo >= 0 && text.indexOf('USR> ', echo + line.length) >= 0) { prompt = true; break; }
  }
  if (prompt) run(Number(env.TAILMS || 300));
  mem.setWatchpoints([]);
  const text = e.console.slice(c0);
  say({ line, prompt, stop: dead, rebooted: text.includes('CPU0!'),
    words: [...cur.words].map(([w, v]) => [w, hx(v.site), hx(v.str)]), reads: [...cur.reads].map(hx), console: text });
  cur = null;
  if (!prompt) break;
}
