// savelab.mjs LINES: send shell lines (split by |) in the boot lab, print each answer, then write the flash state
// to E101_STATE so a second boot reads it. Run: E101_STATE=FILE emulator/emu-run IMAGE $PWD/<this file> 'LINE|LINE'. Research code.
import { createBoot } from '../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW } from '../../emulator/e101/machine.mjs';

const e = createBoot({ blocksDir: process.env.BLOCKS });
const rx = [];
e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
const labMs = () => e.m.devices.clock.t / 1e6;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 900000 });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
run(3500);
const line = (text, ms = 5000) => {
  const c0 = e.console.length, t0 = labMs();
  for (const ch of text + '\r') rx.push(ch.charCodeAt(0));
  while (labMs() - t0 < ms) {
    run(100);
    const out = e.console.slice(c0), at = out.indexOf(text);
    if (at >= 0 && out.indexOf('USR> ', at) >= 0) return out.slice(at + text.length).replace('USR> ', '').trim();
  }
  return '(no prompt)';
};
for (const ch of ':\r') rx.push(ch.charCodeAt(0));
run(1000);
for (const l of process.argv[2].split('|')) console.log(`> ${l}\n${line(l)}`);
const w0 = Number(process.env.FLASHLOG_FROM ?? -1);
if (w0 >= 0) console.log(e.flashLog.filter((l) => parseFloat(l) >= w0).join('\n'));
if (e.saveState()) console.log('state saved');
