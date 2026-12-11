// getversions.mjs: what the PTP op 0x9120 GetVersions answers, without USB. Boots the firmware in the boot lab, then
// calls the handler 0x7F09210B from the S_SHELL task (as adjrun.mjs does for ADJ) through a `calls` pad. The data
// buffer getter 0x7F08EAA5 and the send 0x7F08EAF5 are stood in for (the lab has no USB device): the send's buffer
// is printed. Run through emulator/emu-run IMAGE experiments/2026-12-11-usb-update/scripts/getversions.mjs
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, D0, D1 } from '../../../emulator/e101/machine.mjs';

const HANDLER = 0x7F09210B, PAD = 0x14000, RESP = 0x15000, BUF = 0x16000;
const e = createBoot({ blocksDir: process.env.BLOCKS });
let armed = false, sent = null, done = false;
e.hook(0x7E44B0DA, 'GO', () => {
  if (!armed) { e.ret(0); return; }
  armed = false; R[A0] = RESP; R[A1] = RESP; R[PC] = PAD;
});
e.hook(0x7F08EAA5, 'BUF-GET', () => e.ret(undefined, BUF));
e.hook(0x7F08EAF5, 'SEND', () => { sent = { ptr: R[A0] >>> 0, chunk: R[D0], total: R[D1] }; e.ret(0); });
e.hook(PAD + 6, 'DONE', () => { done = true; e.stopReason = 'done'; });
e.hook(0x7E44E8D5, 'S-RXFAST', () => {});
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
let r = e.run({ maxLabMs: 3000, maxMs: 300000 });
console.log('boot', JSON.stringify(r), 'handler bytes:', Buffer.from(e.rd(HANDLER, 4)).toString('hex'));
const disp = (HANDLER - PAD) | 0;  // calls d32: FC FF disp32, pc-relative to the instruction
e.wr(PAD, Uint8Array.from([0xFC, 0xFF, disp & 255, (disp >> 8) & 255, (disp >> 16) & 255, (disp >>> 24) & 255, 0xCB]));
for (let a = RESP; a < RESP + 64; a += 4) e.w32(a, 0);
armed = true;
for (let i = 0; i < 60 && !done; i++) r = e.run({ maxLabMs: 100, maxMs: 300000 });
console.log(JSON.stringify({ done, stop: r, sent, response: e.r16(RESP).toString(16), nparams: e.r32(RESP + 12) }));
if (sent) {
  const raw = Buffer.from(e.rd(sent.ptr, sent.total));
  console.log('hex:', raw.toString('hex'));
  // PTP strings: a count byte, then UCS-2 characters
  let o = 4, out = [];
  for (let k = 0; k < 4 && o < raw.length; k++) {
    const n = raw[o]; out.push(raw.subarray(o + 1, o + 1 + 2 * n).toString('utf16le').replace(/\0+$/, '')); o += 1 + 2 * n;
  }
  console.log('strings:', JSON.stringify(out));
}
