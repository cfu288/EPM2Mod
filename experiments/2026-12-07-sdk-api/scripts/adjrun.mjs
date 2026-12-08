// adjrun.mjs: the USB shell path without USB. Boots the firmware in the boot lab, then runs the two ADJ handlers a host
// would reach with PTP op 0x902B sub-op 15 (a shell line, flag bit 0 = capture the console text) and op 0x902A
// sub-op 47 (read the captured text back), each with the request block the ADJ dispatcher passes, from the S_SHELL
// task (adj.s). The PTP transport (USB, the SCSI wrapper, OpenSession) is not run: the lab has no USB device.
// Run through emulator/emu-run IMAGE adjrun.mjs "LINE" [FLAGS] (FLAGS default 1).
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW } from '../../../emulator/e101/machine.mjs';

const line = process.argv[2] ?? 'help', flags = Number(process.argv[3] ?? 1);
const e = createBoot({ blocksDir: process.env.BLOCKS });
// adj.s, linked at 0x14000 (ld -Ttext=0x00014000 --defsym adj_shell=0x7f08433a --defsym adj_readback=0x7f083cbc)
const TRAMP = 0x14000, REQ1 = 0x15000, REQ2 = 0x15200, TEXT = 0x15100, OUT = 0x20000;
const code = 'f2e0fcddfc5f010061fcdc00500100dd2b03077ff01cfcdc00520100dda0fc067fe010fcddfc5f010071f2f200de0000';
let armed = false, done = false;
e.hook(0x7E44B0DA, 'ADJ-JUMP', () => { if (armed) { armed = false; R[PC] = TRAMP; } else e.ret(0); });
e.hook(0x7E44E8D5, 'S-RXFAST', () => {});
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 300000 });
let r = run(3000);
const overlay = e.rd(0x7F08433A, 4); // overlay B must be in RAM for the handlers
console.log('boot', JSON.stringify(r), 'overlay B at 0x7f08433a:', Buffer.from(overlay).toString('hex'));
e.wr(TRAMP, Uint8Array.from(Buffer.from(code, 'hex')));
for (let a = REQ1; a < REQ1 + 0x300; a += 4) e.w32(a, 0);
const txt = Buffer.from(line + '\0', 'latin1');
e.wr(TEXT, Uint8Array.from(txt));
e.w32(REQ1 + 4, 15); e.w32(REQ1 + 8, flags); e.w32(REQ1 + 36, txt.length - 1); e.w32(REQ1 + 44, TEXT);  // p1, p2, data length, data
e.w32(REQ2 + 4, 47); e.w32(REQ2 + 44, OUT);
e.hook(0x1402C, 'ADJ-DONE', () => { done = true; });
const c0 = e.console.length;
armed = true;
for (let i = 0; i < 60 && !done; i++) r = run(100);
const n = e.r32(REQ2 + 40), text = Buffer.from(e.rd(OUT, Math.min(n, 16384))).toString('latin1').replace(/\0+$/, '');
console.log(JSON.stringify({
  line, flags, done, stop: r.why === 'labtime' ? null : r,
  sub15: { response: e.r16(REQ1 + 48).toString(16), param1: e.r32(REQ1 + 52) | 0 },
  sub47: { response: e.r16(REQ2 + 48).toString(16), length: n },
}));
console.log('--- read back over sub-op 47:'); console.log(text);
console.log('--- console (serial port) meanwhile:'); console.log(e.console.slice(c0));
