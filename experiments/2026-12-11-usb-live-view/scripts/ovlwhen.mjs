// ovlwhen.mjs: when does overlay B load, and when do the PTP table builders run? Boots the image in the boot lab with
// no USB cable and logs every call of the overlay loader 0x7E505005 (d0 = overlay mask, bit 1 = overlay B), of TPC_ON
// 0x7F089339 and of builders A 0x7F089754 and B 0x7F08993C, with the lab time and the caller, plus the loader's
// marks and the flag word 0x602A9B48 (bit 2 set = overlay B copied). Also reads the first word of overlay B's RAM
// image at 0x7F089754 (stock: cd a2 52 20, a call). Run: emulator/emu-run IMAGE $PWD/experiments/2026-12-11-usb-live-view/scripts/ovlwhen.mjs [MS]
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, D0, MDR } from '../../../emulator/e101/machine.mjs';

const ms = Number(process.argv[2] ?? 6000);
const e = createBoot({ blocksDir: process.env.BLOCKS });
const log = [];
const at = (name) => () => log.push(`${e.labMs().toFixed(1)} ms ${name} d0=0x${(R[D0] >>> 0).toString(16)} from 0x${(R[MDR] >>> 0).toString(16)}`);
e.hook(0x7E505005, 'OVL-LOAD', at('overlay loader'));
e.hook(0x7F089339, 'TPC-ON', at('TPC_ON'));
e.hook(0x7F089754, 'BUILDER-A', at('builder A'));
e.hook(0x7F08993C, 'BUILDER-B', at('builder B'));
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const r = e.run({ maxLabMs: ms, maxMs: 600000 });
console.log('stop', JSON.stringify(r));
console.log('marks', e.marks.map(([t]) => t).filter((t) => /^(Usr|2_|USTART)/.test(t)).join(' '));
console.log('flag 0x602A9B48 =', '0x' + (e.r32(0x602A9B48) >>> 0).toString(16));
console.log('word at builder A 0x7F089754 =', Buffer.from(e.rd(0x7F089754, 4)).toString('hex'));
for (const l of log) console.log(l);
