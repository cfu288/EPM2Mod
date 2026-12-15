// dbglab.mjs OUT LINE...: boot in the boot lab, type `:` and each LINE on the user shell, run on, then write
// OUT.ram (RAM 0xA0000000 + 0x08000000), OUT.json (each line's console text, its lab time, the GUI state before and
// after, the flash state's sha256). The emulator is deterministic: the same boot with other lines (or none) gives a
// control (`@wait MS` idles as long as a line took), and a byte diff of two OUT.ram files shows what a line changed. Research code.
//   emulator/emu-run IMAGE $PWD/experiments/2026-12-13-webcam-rebuild/lab/dbglab.mjs OUT [LINE...]
import fs from 'node:fs';
import crypto from 'node:crypto';
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW } from '../../../emulator/e101/machine.mjs';

const [out, ...lines] = process.argv.slice(2);
const e = createBoot({ blocksDir: process.env.BLOCKS });
const rx = [];
e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const labMs = () => e.m.devices.clock.t / 1e6;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
const gui = () => e.r16(0xBE4FD096);
const type = (line) => {
  const c0 = e.console.length, t0 = labMs(), g0 = gui();
  for (const ch of line + '\r') rx.push(ch.charCodeAt(0));
  let prompt = false;
  while (labMs() - t0 < 8000) {
    run(20);
    const text = e.console.slice(c0), echo = text.indexOf(line);
    if (echo >= 0 && text.indexOf('USR> ', echo + line.length) >= 0) { prompt = true; break; }
  }
  const text = e.console.slice(c0);
  return { line, prompt, ms: Math.round(labMs() - t0), bytes: text.length, gui: [g0, gui()], text };
};
run(3000);
const report = { lines: [type(':')] };
for (const line of lines) {
  if (line.startsWith('@wait ')) { const ms = Number(line.slice(6)); run(ms); report.lines.push({ line, ms }); continue; }
  report.lines.push(type(line));
}
run(1000);
report.flash = crypto.createHash('sha256').update(JSON.stringify(e.flashStateDoc())).digest('hex');
fs.writeFileSync(out + '.ram', e.rd(0xA0000000, 0x08000000));
fs.writeFileSync(out + '.json', JSON.stringify(report, null, 1));
