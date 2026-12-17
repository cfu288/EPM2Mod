// console_run.mjs LINE...: boot the firmware in the om-emu boot lab, type each LINE on its debug console, print one
// JSON line per LINE: {line, prompt, console}. Run through emuenv (cli/tests/integration/test_console.py does this).
// The console port is plain storage in the lab: three hooks feed the S_SHELL getc from a queue.
// A LINE `@hold NAME`, `@free NAME` or `@wait MS` presses or releases a lab key or runs the lab on.
// Timing as the inventory runs of 2026-12-09: 3 s boot, up to 5 s for the prompt, 300 ms after it.
import { createBoot } from '../../emulator/e101/boot.mjs';
import { press, release } from '../../emulator/e101/keys.mjs';
import { R, PC, SP, PSW } from '../../emulator/e101/machine.mjs';

const e = createBoot({ blocksDir: process.env.BLOCKS });
const rx = [];
e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const labMs = () => e.m.devices.clock.t / 1e6;
let dead = null;
const run = (ms) => { if (dead) return; const r = e.run({ maxLabMs: ms, maxMs: 300000 }); if (r.why !== 'labtime') dead = r; };
run(3000);
for (const line of process.argv.slice(2)) {
  if (line.startsWith('@')) {
    const [op, arg] = line.slice(1).split(' ');
    if (op === 'hold') { press(e, arg); run(300); } else if (op === 'free') { release(e, arg); run(600); } else run(Number(arg));
    console.log(JSON.stringify({ line, prompt: !dead, console: '' }));
    continue;
  }
  const c0 = e.console.length, t0 = labMs();
  for (const ch of line + '\r') rx.push(ch.charCodeAt(0));
  let prompt = false;
  while (!dead && labMs() - t0 < 5000) {
    run(100);
    const text = e.console.slice(c0), echo = text.indexOf(line);
    if (echo >= 0 && text.indexOf('USR> ', echo) >= 0) { prompt = true; break; }
  }
  if (prompt) run(300);
  console.log(JSON.stringify({ line, prompt, console: e.console.slice(c0) }));
}
