// fwcheck.mjs IMAGE.BIN: the USB firmware check without USB. Boots the firmware in the boot lab, then calls the PTP
// handlers a host reaches in USB mode Storage, in the host's order, from the S_SHELL task (as getversions.mjs does):
// 0x911C, 0x9125 (data: magic, type 0xB001, size), 0x9119 per 0xF800-byte chunk of IMAGE.BIN, 0x9121, three 0x9122 polls,
// then 0x9120. The update ops 0x9123 and 0x9117 are never called (op() refuses them). The USB data helpers are stood in for:
// 0x7F08EAA5 (buffer), 0x7F08EBB8 (data-phase header: returns the payload length) and 0x7F08EC2E (copies the payload).
// It reports what each op answers, every flash write or erase meanwhile, what the check posts to FIRMUP_SRV, and the
// RAM outside the upload buffer that changed between before 0x911C and a fixed lab time after it. CONTROL=1 sends no op
// and runs the same lab time: the pages that change then are the running system's own.
// Run: emulator/emu-run IMAGE.BIN $PWD/experiments/2026-12-14-usb-flash-check/fwcheck.mjs IMAGE.BIN
import fs from 'node:fs';
import { createHash } from 'node:crypto';
import { createBoot } from '../../emulator/e101/boot.mjs';
import { R, PC, SP, PSW, A0, A1, D0, D1, MDR } from '../../emulator/e101/machine.mjs';

const H = { 0x9120: 0x7F09210B, 0x911C: 0x7F09205A, 0x9125: 0x7F0924FB, 0x9119: 0x7F092274, 0x9121: 0x7F092322, 0x9122: 0x7F09207E };
const WRITES = new Set([0x9123, 0x9117]);  // UpdateInitiate: never called (the guard below refuses them)
const PAD = 0x14000, REQ = 0x15000, RESP = 0x15100, BUF = 0x16000;
const UPBUF = 0x608F3200;  // 0xA08F3200, the buffer 0x9125 sets, as its cached address (uncached = cached + 0x40000000)
const CHUNK = 0xF800;
const hex = (v) => '0x' + (v >>> 0).toString(16);
const img = fs.readFileSync(process.argv[2]);
const sha = createHash('sha256').update(img).digest('hex');

const e = createBoot({ blocksDir: process.env.BLOCKS });
let armed = null, done = false, back = null, data = null, dataOff = 0;
e.hook(0x7E44B0DA, 'GO', () => {
  if (!armed) { e.ret(0); return; }
  back = { mdr: R[MDR] >>> 0, sp: R[SP] >>> 0, top: e.r32(R[SP] >>> 0) };  // `calls` overwrites (sp)
  R[A0] = REQ; R[A1] = RESP; R[PC] = PAD; armed = null;
});
e.hook(PAD + 6, 'DONE', () => {  // back to S_SHELL's caller of 0x7E44B0DA, as its own return would
  done = true; R[SP] = back.sp; e.w32(back.sp, back.top); R[MDR] = back.mdr; R[PC] = 0x7E44B0DA; e.ret(0); e.stopReason = 'done';
});
e.hook(0x7F08EAA5, 'BUF-GET', () => e.ret(undefined, BUF));
e.hook(0x7F08EBB8, 'RX-HEAD', () => { dataOff = 0; e.ret(data ? data.length : 0); });
e.hook(0x7F08EC2E, 'RX-DATA', () => {
  const dst = R[A0] >>> 0, n = Math.min(R[D0] >>> 0, data.length - dataOff);
  e.wr(dst, data.subarray(dataOff, dataOff + n)); dataOff += n; e.ret(1);
});
e.hook(0x7E44E8D5, 'S-RXFAST', () => {});
const posts = [];
e.hook(0x7E4492B9, 'OlyQeWr', () => {  // observer: messages to the FIRMUP_SRV queue (id 134)
  if ((R[D0] & 0xFFFF) === 134) posts.push(Buffer.from(e.rd(R[A0] >>> 0, 32)).toString('hex'));
});
const replies = [];
e.hook(0x7E543D09, 'CHECK-RESULT', () => {  // observer: FIRMUP_SRV type 3, right after the package worker (mode 2) returns
  replies.push({ ms: +e.labMs().toFixed(1), worker: hex(R[D0] & 0xFFFF) });
});
e.hook(0x7F091F5F, 'TPC-REPLY', () => {  // observer: the TPC task's handler of FIRMUP_SRV's answer (d0 = result)
  replies.push({ ms: +e.labMs().toFixed(1), tpc: hex(R[D0] & 0xFFFF), state: e.r32(0xA06E0300) });
});
const hiWrites = [];
e.hook(0x7E44F197, 'FLASH-WRITE', () => { hiWrites.push({ ms: +e.labMs().toFixed(1), dst: hex(R[A0]), size: hex(R[D0]), from: hex(R[MDR]) }); });

const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
let r = run(3000);
console.log('image', process.argv[2], 'sha256', sha, 'size', img.length);
console.log('boot', JSON.stringify(r));

function op(code, params = [], payload = null) {
  if (code === 0x9123 && process.env.LABWRITE) H[code] = 0x7F092453;  // lab only: the update op, into the lab's flash view
  else if (WRITES.has(code) || !(code in H)) throw new Error(`refused: op 0x${code.toString(16)} is not a read-only check op`);
  const disp = (H[code] - PAD) | 0;
  e.wr(PAD, Uint8Array.from([0xFC, 0xFF, disp & 255, (disp >> 8) & 255, (disp >> 16) & 255, (disp >>> 24) & 255, 0xCB]));
  for (let a = REQ; a < REQ + 0x200; a += 4) e.w32(a, 0);
  params.forEach((p, i) => e.w32(REQ + 16 + 4 * i, p));
  data = payload; done = false; armed = code;
  for (let i = 0; i < 200 && !done; i++) run(20);
  if (!done) throw new Error(`op 0x${code.toString(16)} did not return`);
  const n = e.r32(RESP + 12);
  return { code: e.r16(RESP), params: [...Array(Math.min(n, 5)).keys()].map((i) => e.r32(RESP + 16 + 4 * i) | 0) };
}
const show = (name, a) => console.log(name, hex(a.code), JSON.stringify(a.params.map(hex)));

// RAM snapshot: 0x60000000..0x80000000 (512 MiB), compared in 64 KiB pages, upload buffer excluded
const PAGE = 0x10000, LO = 0x60000000, HI = 0x80000000, SPAN = 180000;  // SPAN: lab ms from the first op to the snapshot
const upEnd = UPBUF + img.length, control = !!process.env.CONTROL;
const snap = () => { const m = new Map(); for (let a = LO; a < HI; a += PAGE) { try { m.set(a, createHash('md5').update(e.rd(a, PAGE)).digest('hex')); } catch { /* unmapped */ } } return m; };
let nz = 0;
for (let a = UPBUF; a < upEnd; a += PAGE) { const b = e.rd(a, Math.min(PAGE, upEnd - a)); for (const x of b) if (x) { nz++; break; } }
console.log(`upload buffer ${hex(UPBUF)}-${hex(upEnd)}: ${nz} of ${Math.ceil(img.length / PAGE)} pages non-zero after boot`);
const before = snap();
const flashBefore = e.flashLog.length, t0 = e.labMs();
let same = false;
if (!control) {
  show('0x911C', op(0x911C));
  const info = Buffer.alloc(12); info.writeUInt32LE(0x80000001, 0); info.writeUInt16LE(0xB001, 4); info.writeUInt32LE(img.length, 8);
  show('0x9125', op(0x9125, [0x80000001], info));
  let bad = 0, chunks = 0;
  for (let off = 0; off < img.length; off += CHUNK) {
    const part = img.subarray(off, off + CHUNK), a = op(0x9119, [off, part.length], part);
    chunks++; if (a.code !== 0x2001) { bad++; if (bad < 4) show(`0x9119 @${hex(off)}`, a); }
  }
  console.log(`0x9119 x${chunks}: ${chunks - bad} answered 0x2001; complete flag 0xA06E02EC = ${e.r16(0xA06E02EC)}`);
  same = Buffer.compare(Buffer.from(e.rd(UPBUF, img.length)), img) === 0;
  console.log('buffer equals IMAGE before the check:', same);
  show('0x9121', op(0x9121));
  for (let i = 0; i < 3; i++) { show(`0x9122 poll ${i + 1}`, op(0x9122)); run(1000); }
  console.log('state 0xA06E0300 =', e.r32(0xA06E0300), ' ready flag 0xA06E02EE =', e.r16(0xA06E02EE), ' 0xA06E02F0 =', hex(e.r16(0xA06E02F0)));
  console.log('check results:', JSON.stringify(replies));
  console.log('FIRMUP_SRV posts:', JSON.stringify(posts));
  show('0x9120 after the check', op(0x9120));
  if (process.env.LABWRITE) { show('0x9123 (lab)', op(0x9123)); for (let i = 0; i < 20; i++) { run(5000); const st = op(0x9122); console.log(`lab ${(e.labMs() - t0).toFixed(0)} ms: 0x9122 ${hex(st.params[0])} state ${e.r32(0xA06E0300)} flash ops ${e.flashLog.length - flashBefore}`); } }
}
r = run(Math.max(0, t0 + SPAN - e.labMs()));
console.log('run after the sequence:', JSON.stringify(r), 'lab ms', (e.labMs() - t0).toFixed(0));
const fl = e.flashLog.slice(flashBefore), hw = hiWrites.filter((w) => w.ms >= t0);
console.log(`flash writes/erases (S-FLASHWRITE/S-FLASHERASE) after the first op: ${fl.length}; 0x7E44F197 calls: ${hw.length} (before: ${JSON.stringify(hiWrites.filter((w) => w.ms < t0))})`);
for (const l of fl) console.log('  ', l);
const after = snap();
const changed = [...before].filter(([a, h]) => (a + PAGE <= UPBUF || a >= upEnd) && after.get(a) !== h).map(([a]) => a);
console.log(`RAM pages changed outside the upload buffer (${control ? 'control' : 'check'}): ${changed.length}`);
console.log('PAGES', changed.map(hex).join(' '));
console.log('console after the first op:\n' + e.console.slice(e.console.indexOf('[TPCFirmup]')).slice(0, 3000));
const ok = control || (same && replies.some((x) => x.worker === '0x0') && replies.some((x) => x.tpc === '0x0') && e.r16(0xA06E02EE) === 1);
process.exit(ok && r.why === 'labtime' && fl.length === 0 && hw.length === 0 ? 0 : 1);
