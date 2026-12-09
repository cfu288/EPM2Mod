// shellrun.mjs: experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs with one addition: CARDOUT=folder gets the files of the
// card's root after the run (EPM2CMD.LOG, EPM2LOG.BIN). Research code (experiments/2026-12-08-combined-1/NOTES.md).
// sdkrun.mjs: boot the E-PM2 firmware in the om-emu boot lab, type shell lines on its debug console, report each.
// Run through emulator/emu-run IMAGE sdkrun.mjs OUTDIR LINE... (sdkapi.py does this).
// The console port 0x98700000 is plain storage in the lab: three hooks below feed the S_SHELL getc from a queue.
// Each LINE gives one JSON report line on stdout: the console text, whether the prompt came back, the lab time,
// a fault, the indirect call targets reached from the `sdk api` handlers, and a screenshot when the screen changed.
// Env: BOOTMS (default 3000), CMDMS (the longest wait for the prompt, default 4000), TAILMS (run on after the prompt,
// default 600), ISITES (file of "hexpc reg" lines: the calls (aN) / jmp (aN) sites to watch), GUICHECK=1 (at the end
// press MENU and report whether the screen changed: the GUI still runs), STOPONHANG=1 (stop at the first line
// whose prompt does not come back), CARDLS=1 (at the end list the card's files and the blocks written),
// WATCH (comma-separated hex addresses: each entry reached is reported with d0 and d1, per line).
// A LINE `@press NAME` presses a lab key (e101keys.mjs: MENU, S1, S2, CUSTOM1 ...) for 150 ms, `@hold NAME` /
// `@free NAME` press or release it, `@wait MS` runs the lab for MS ms; none of them types on the console.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { createBoot, listFat } from '../../../emulator/e101/boot.mjs';
import { compose, png } from '../../../emulator/e101/screen.mjs';
import { press, release } from '../../../emulator/e101/keys.mjs';
import { R, PC, SP, PSW, A0, D0, D1 } from '../../../emulator/e101/machine.mjs';

const out = process.argv[2]; fs.mkdirSync(out, { recursive: true });
const lines = process.argv.slice(3);
const env = process.env;
const e = createBoot({ blocksDir: env.BLOCKS });
const rx = [];
e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
let targets = null;
if (env.ISITES) for (const l of fs.readFileSync(env.ISITES, 'utf8').split('\n').filter(Boolean)) {
  const [pc, reg] = l.split(' '), site = parseInt(pc, 16), ri = A0 + Number(reg);
  e.hook(site, 'isite', () => { if (targets) targets.add(`${pc}>${(R[ri] >>> 0).toString(16)}`); });
}
let calls = null;
for (const a of (env.WATCH || '').split(',').filter(Boolean)) {
  const site = parseInt(a, 16);
  e.hook(site, 'watch', () => { if (calls && calls.length < 200) calls.push(`${a}(${(R[D0] >>> 0).toString(16)},${(R[D1] >>> 0).toString(16)})`); });
}
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const labMs = () => e.m.devices.clock.t / 1e6;
let dead = null;
const run = (ms) => { if (dead) return dead; const r = e.run({ maxLabMs: ms, maxMs: 300000 }); if (r.why !== 'labtime') dead = r; return r; };
const frame = () => { const f = compose(e); return { f, h: crypto.createHash('sha1').update(f.rgb).digest('hex').slice(0, 12) }; };
run(Number(env.BOOTMS || 3000));
const boot = frame();
fs.writeFileSync(path.join(out, 'boot.png'), png(boot.f.rgb, boot.f.w, boot.f.h));
let prev = boot.h, shot = 0;
const say = (o) => console.log(JSON.stringify(o));
say({ boot: true, stop: dead, screen: boot.h, consoleTail: e.console.slice(-200) });
for (const line of lines) {
  if (line.startsWith('@')) {  // a lab action, not a console line
    const [op, arg] = line.slice(1).split(' ');
    calls = [];
    if (op === 'press') { press(e, arg); run(150); release(e, arg); run(600); }
    else if (op === 'hold') { press(e, arg); run(300); }
    else if (op === 'free') { release(e, arg); run(600); }
    else if (op === 'wait') run(Number(arg));
    else if (op === 'tags') {  // @tags HEX+HEX: the u8 value of each prm tag (the store the take setup reads with prm_get)
      const ptr = (t) => (e.r32(0x603A0E38 + 8 * (parseInt(t, 16) >> 4) + 4)) >>> 0;
      say({ tags: Object.fromEntries(arg.split('+').map((t) => { const p = ptr(t); return [t, (e.r32(p & ~3) >>> (8 * (p & 3))) & 0xff]; })) });
    }
    else if (op === 'tagdump') {  // @tagdump FILE: 8 bytes at each of the 4096 prm tag slots' pointers ("slot ptr word0 word1")
      const rows = [];
      for (let i = 0; i < 4096; i++) { const p = e.r32(0x603A0E38 + 8 * i + 4) >>> 0; rows.push(`${i.toString(16)} ${p.toString(16)} ${p ? (e.r32(p & ~3) >>> 0).toString(16) + ' ' + (e.r32((p & ~3) + 4) >>> 0).toString(16) : '-'}`); }
      fs.writeFileSync(arg, rows.join('\n') + '\n');
    }
    const fr = frame(); let png_ = null;
    if (fr.h !== prev) { png_ = `${String(++shot).padStart(2, '0')}.png`; fs.writeFileSync(path.join(out, png_), png(fr.f.rgb, fr.f.w, fr.f.h)); }
    prev = fr.h;
    say({ line, action: true, stop: dead, screen: fr.h, png: png_, calls });
    calls = null;
    continue;
  }
  const c0 = e.console.length, t0 = labMs(), err0 = e.errLog ? e.errLog.length : 0;
  targets = new Set(); calls = [];
  for (const ch of line + '\r') rx.push(ch.charCodeAt(0));
  let prompt = false;
  const limit = Number(env.CMDMS || 4000);
  while (!dead && labMs() - t0 < limit) {
    run(100);
    const text = e.console.slice(c0), echo = text.indexOf(line);
    if (echo >= 0 && text.indexOf('USR> ', echo) >= 0) { prompt = true; break; }
  }
  const tPrompt = labMs() - t0;
  if (prompt) run(Number(env.TAILMS || 600));
  const fr = frame(); let png_ = null;
  if (fr.h !== prev) { png_ = `${String(++shot).padStart(2, '0')}.png`; fs.writeFileSync(path.join(out, png_), png(fr.f.rgb, fr.f.w, fr.f.h)); }
  prev = fr.h;
  say({ line, prompt, ms: Math.round(tPrompt), stop: dead, screen: fr.h, png: png_, rebooted: e.console.slice(c0).includes('CPU0!'),
    errs: e.errLog ? e.errLog.slice(err0, err0 + 5) : [], targets: [...targets], calls, console: e.console.slice(c0) });
  targets = null; calls = null;
  if (env.STOPONHANG && !prompt) break;  // the shell task is blocked: later lines would only queue
}
if (env.GUICHECK && !dead) {
  const a = frame().h; press(e, 'MENU'); run(120); release(e, 'MENU'); run(600);
  const b = frame(); fs.writeFileSync(path.join(out, 'guicheck.png'), png(b.f.rgb, b.f.w, b.f.h));
  say({ guicheck: a !== b.h, stop: dead });
}
if (env.CARDLS && e.card) say({ card: listFat(e.card.img).map((f) => `${f.path} ${f.size}`), cardWrites: e.card.writes });
if (env.CARDOUT && e.card) {
  fs.mkdirSync(env.CARDOUT, { recursive: true });
  for (const f of listFat(e.card.img)) if (f.path.lastIndexOf('/') === 0) fs.writeFileSync(path.join(env.CARDOUT, f.path.slice(1)), f.data());
}
