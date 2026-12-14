// areas.mjs: the memory manager's table of areas (0x60515000, 52-byte records: name, mode, address, size, ...) after a
// lab boot, to see which areas the USB upload buffer 0xA08F3200 overlaps. Run: emulator/emu-run IMAGE $PWD/experiments/2026-12-14-usb-flash-check/areas.mjs
import { createBoot } from '../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW } from '../../emulator/e101/machine.mjs';
const e = createBoot({ blocksDir: process.env.BLOCKS });
e.hook(0x7E44E8D5, 'S-RXFAST', () => {});
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
e.run({ maxLabMs: 3000, maxMs: 300000 });
const b = Buffer.from(e.rd(0x60515000, 4096));
for (let o = 0; o + 52 <= b.length; o += 52) {
  const r = b.subarray(o, o + 52); if (r.every((x) => !x)) continue;
  const name = r.toString('latin1').replace(/[^\x20-\x7e]+/g, '|');
  const w = [...Array(13).keys()].map((i) => r.readUInt32LE(4 * i).toString(16));
  console.log(o / 52, JSON.stringify(name), w.join(' '));
}
