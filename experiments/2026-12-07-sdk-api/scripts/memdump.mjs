// memdump.mjs: boot the firmware in the boot lab for BOOTMS (default 3000) and print hex of RAM ranges.
// Run through emulator/emu-run IMAGE memdump.mjs ADDR:LEN ... (hex).
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW } from '../../../emulator/e101/machine.mjs';
const e = createBoot({ blocksDir: process.env.BLOCKS });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
e.run({ maxLabMs: Number(process.env.BOOTMS || 3000), maxMs: 300000 });
for (const a of process.argv.slice(2)) {
  const [s, n] = a.split(':').map((x) => parseInt(x, 16));
  console.log(s.toString(16), Buffer.from(e.rd(s, n)).toString('hex'));
}
