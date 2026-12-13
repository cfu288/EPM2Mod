// labellab.mjs: boot a build in the boot lab and read its build label where peek would (the uncached view of the
// label text that build-label.json writes, 0x7EBB2FEC + 30), and in the cached view. Research code.
//   emulator/emu-run IMAGE $PWD/experiments/2026-12-13-webcam-rebuild/lab/labellab.mjs
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW } from '../../../emulator/e101/machine.mjs';

const e = createBoot({ blocksDir: process.env.BLOCKS });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
e.run({ maxLabMs: 3000, maxMs: 300000 });
const text = (base) => { let s = ''; for (let i = 0; i < 10; i++) s += String.fromCharCode(e.r16(base + 2 * i)); return s; };
console.log(JSON.stringify({ cached: text(0x7EBB300A), uncached: text(0xBEBB300A) }));
