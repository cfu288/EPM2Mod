// lab.mjs IMAGE.BIN: the boot-lab check of usb-flash-screen (gen/usb-flash-screen/screen.s). Run from the repository root:
//   emulator/emu-run IMAGE.BIN $PWD/gen/usb-flash-screen/lab.mjs IMAGE.BIN
// It drives the update ops over the MTP op list as gen/usb-flash-mtp's lab does (experiments/2026-12-18-usb-flash-mtp/
// lab/fwmtplab.mjs: builder B through a pad, then each op through fwop with stand-ins for the USB data helpers), and
// watches three stock functions in the order they run: CameraCommon::ctrlLcdBacklight 0x7E99DBA9, the TFT control
// 0x7E67B6D2 it ends in, and UpdateInitiate 0x7F092453. Checks:
//   1. 0x9123 refused (no check yet): no backlight call and no UpdateInitiate.
//   2. 0x9123 after a passed check of IMAGE.BIN: ctrlLcdBacklight(1), then the TFT control (16, 1) (the backlight on),
//      then UpdateInitiate; the answer is 0x2001 and usb_fw_screen is written with the op and result 0.
//   3. No flash write or erase in the lab.
//   With USB_SCREEN=1 (a build with usb-screen): 0x911C sets the flash mark, and builder B registers 0x948C, which sets
//   the wake mark; each answers OK.
// Exit 0 when all checks pass.
import fs from 'node:fs';
import { createBoot } from '../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, A2, D0, D1, MDR } from '../../emulator/e101/machine.mjs';

const PAD = 0x14000, RESP = 0x15000, REQ = 0x15100, BUF = 0x16000;
const LOG_PUT = 0x7E4C9531, UPBUF = 0x608F3200, CHUNK = 0xF800, EV_SCREEN = 3860;
const hex = (v) => '0x' + (v >>> 0).toString(16);
const img = fs.readFileSync(process.argv[2]);
const e = createBoot({ blocksDir: process.env.BLOCKS });
const CALLPAD = PAD + 0x800;
e.wr(CALLPAD, Uint8Array.from([0xF0, 0xF2, 0xCB, 0xCB, 0xCA, 0xFE]));   // calls (a2); nop; nop; bra .
let mode = 'shell', saved = null, stage = '', fails = 0, pad = PAD, entry = 0, records = [];
const ok = (cond, what) => { console.log(`${cond ? 'PASS' : 'FAIL'} ${what}`); if (!cond) fails++; };
e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
  if (mode === 'pad') { mode = 'busy'; saved = { sp: R[SP], mdr: R[MDR], regs: Array.from(R) }; R[A0] = REQ; R[A1] = RESP; R[A2] = entry; R[PC] = pad; return; }
  e.ret(0);
});
e.hook(LOG_PUT, 'LOG', () => { records.push([R[D0] >>> 0, R[D1] >>> 0, R[A0] >>> 0]); e.ret(0); });
let data = null, dataOff = 0;
e.hook(0x7F08EAA5, 'BUF-GET', () => e.ret(undefined, BUF));
e.hook(0x7F08EBB8, 'RX-HEAD', () => { dataOff = 0; e.ret(data ? data.length : 0); });
e.hook(0x7F08EC2E, 'RX-DATA', () => {
  const dst = R[A0] >>> 0, n = Math.min(R[D0] >>> 0, data.length - dataOff);
  e.wr(dst, data.subarray(dataOff, dataOff + n)); dataOff += n; e.ret(1);
});
e.hook(0x7E44E8D5, 'S-RXFAST', () => {});
let order = [];                                                          // observers: what ran, in order
e.hook(0x7E99DBA9, 'CTRL-BACKLIGHT', () => { order.push(['backlight', R[D0] >>> 0]); });
e.hook(0x7E67B6D2, 'TFT-CONTROL', () => { order.push(['tft', R[D0] >>> 0, R[D1] >>> 0]); });
e.hook(0x7F092453, 'UPDATE-INITIATE', () => { order.push(['initiate']); });
const hiWrites = [];
e.hook(0x7E44F197, 'FLASH-WRITE', () => { hiWrites.push(e.labMs()); });

R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
run(3000);

// builder B through a pad: `call 0x7F08993C,[],4; nop; bra .`
const d = (0x7F08993C - PAD) | 0;
e.wr(PAD, Uint8Array.from([0xDD, d & 255, (d >> 8) & 255, (d >> 16) & 255, (d >>> 24) & 255, 0x00, 0x04, 0xCB, 0xCA, 0xFE]));
e.hook(PAD + 7, 'DONE', () => { stage = 'done'; mode = 'shell'; R[SP] = saved.sp; R[MDR] = saved.mdr; e.ret(0); });
stage = 'builder'; mode = 'pad';
for (let i = 0; i < 50 && stage !== 'done'; i++) run(100);
const nodes = new Map();
const root = e.r32(0xA06DFC74) >>> 0;
for (let n = e.r32(root + 12) >>> 0, k = 0; n && k < 300; n = e.r32(n + 12) >>> 0, k++)
  nodes.set(e.r16(n), { handler: e.r32(n + 8) >>> 0 });
const fwop = nodes.get(0x911C)?.handler ?? 0;
ok(stage === 'done' && fwop && nodes.get(0x9123)?.handler === fwop && nodes.get(0x9117)?.handler === fwop,
  `builder B registered 0x9123 and 0x9117 to fwop (${hex(fwop)})`);
if (!fwop) { console.log(`FAIL: ${fails} checks`); process.exit(1); }

e.hook(CALLPAD + 2, 'DONE-CALL', () => { stage = 'done'; e.stopReason = 'done'; });
// a call through the pad right after a plain run() may not reach the handler (the response stays 0xEEEE): sent again
const op = (code, params = [], payload = null, handler = fwop) => {
  for (let k = 0; k < 3; k++) { const r = call(code, params, payload, handler); if (r.code !== 0xEEEE) return r; }
  return { done: false, code: 0xEEEE, records: [] };
};
const call = (code, params, payload, handler = fwop) => {
  for (let a = RESP; a < RESP + 64; a += 4) e.w32(a, 0xEEEEEEEE);
  for (let a = REQ; a < REQ + 64; a += 4) e.w32(a, 0);
  e.w16(REQ, code); params.forEach((p, i) => e.w32(REQ + 16 + 4 * i, p));
  data = payload; records = []; stage = 'call'; pad = CALLPAD; entry = handler; mode = 'pad';
  for (let i = 0; i < 200 && stage !== 'done'; i++) run(20);
  const out = { done: stage === 'done', code: e.r16(RESP), records };
  if (stage === 'done') for (let k = 0; k < saved.regs.length; k++) R[k] = saved.regs[k];
  mode = 'shell';
  return out;
};
const flashBefore = e.flashLog.length;

// usb-screen (when the build has it): fwop's 0x911C row runs F_MODE, which marks the flash (FLASH, PST+125) before the
// stock handler, and builder B registers 0x948C to W_OP, which marks the wake request (WAKE, PST+126)
const FLASH = 0xBE4FD040 + 125, WAKE = 0xBE4FD040 + 126;
if (process.env.USB_SCREEN) {
  e.w8(FLASH, 0); e.w8(WAKE, 0);
  const wake = nodes.get(0x948C)?.handler ?? 0;
  const m = op(0x911C), w = wake ? op(0x948C, [], null, wake) : { code: 0 };
  ok(m.code === 0x2001 && e.r8(FLASH) === 1, `0x911C: answer ${hex(m.code)}, the flash mark ${e.r8(FLASH)} (F_MODE, then the stock handler)`);
  ok(wake && w.code === 0x2001 && e.r8(WAKE) === 1, `0x948C registered to ${hex(wake)}: answer ${hex(w.code)}, the wake mark ${e.r8(WAKE)} (W_OP)`);
}

// 1. a refused start lights nothing and starts nothing
order = [];
let r = op(0x9123);
ok(r.done && r.code === 0x2002 && order.length === 0,
  `the write before a check (0x9123): answer ${hex(r.code)}, no backlight call and no UpdateInitiate (${JSON.stringify(order)})`);

// upload IMAGE.BIN and check it
const info = Buffer.alloc(12); info.writeUInt32LE(0x80000001, 0); info.writeUInt16LE(0xB001, 4); info.writeUInt32LE(img.length, 8);
op(0x9125, [0x80000001], info);
let bad = 0;
for (let off = 0; off < img.length; off += CHUNK) {
  const part = img.subarray(off, off + CHUNK);
  if (op(0x9119, [off, part.length], part).code !== 0x2001) bad++;
}
const same = Buffer.compare(Buffer.from(e.rd(UPBUF, img.length)), img) === 0;
op(0x9121);
for (let i = 0; i < 3; i++) { op(0x9122); run(1000); }
ok(bad === 0 && same && e.r16(0xA06E02EE) === 1, `upload and check: ${bad} refused chunks, buffer equals the image ${same}, check passed`);

// 2. the start: the backlight on first, then UpdateInitiate
order = [];
r = op(0x9123);
const at = (k) => order.findIndex((x) => x[0] === k);
const on = order.findIndex((x) => x[0] === 'backlight' && x[1] === 1);
const tft = order.findIndex((x) => x[0] === 'tft' && x[1] === 16 && x[2] === 1);
const init = at('initiate');
ok(on >= 0 && tft > on && init > tft && order.filter((x) => x[0] === 'initiate').length === 1,
  `the write after a passed check (0x9123): ctrlLcdBacklight(1) at ${on}, TFT control (16, 1) at ${tft}, UpdateInitiate at ${init}: ${JSON.stringify(order)}`);
ok(!order.some((x) => x[0] === 'backlight' && x[1] !== 1) && !order.some((x) => x[0] === 'tft' && x[1] === 15),
  'no backlight-off call on the way');
ok(r.done && r.code === 0x2001 && r.records.some((x) => x[0] === EV_SCREEN && x[1] === 0x9123 && x[2] === 1),
  `answer ${hex(r.code)}, usb_fw_screen op 0x9123 result 0 on 1: ${JSON.stringify(r.records)}`);

// 3. nothing written to flash in the lab
run(5000);
ok(e.flashLog.length === flashBefore && hiWrites.filter((t) => t > 3000).length === 0, 'no flash write or erase in the lab');
console.log(fails ? `FAIL: ${fails} checks` : 'all checks passed');
process.exit(fails ? 1 : 0);
