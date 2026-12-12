// sdklab.mjs: the shell's `sdk` lines whose strings lie where usb-tools-6 puts objsync (0x7EBF2280-0x7EBF2512 of the
// `sdk` name list). Run from the repository root on two images and compare the output:
//   emulator/emu-run build/usb-tools-5.BIN $PWD/experiments/2026-12-11-usb-live-view/scripts/sdklab.mjs
//   emulator/emu-run build/usb-tools-6.BIN $PWD/experiments/2026-12-11-usb-live-view/scripts/sdklab.mjs
// The console goes to U_SHELL as in movlab.mjs; each line's answer is printed. Research code.
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW } from '../../../emulator/e101/machine.mjs';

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
for (const l of (process.argv[2] ?? 'sdk api M68|sdk api M67|sdk api M69|sdk').split('|')) console.log(`> ${l}\n${line(l)}`);
