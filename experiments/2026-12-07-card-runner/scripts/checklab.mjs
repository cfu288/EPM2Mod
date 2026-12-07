// checklab.mjs BIN CHECKADDR LINES.txt: boot the image in the lab, then call the runner's CHECK once per line from the
// S_SHELL task (tramp.s, linked at 0x14000) and print "code<TAB>offset<TAB>ms<TAB>line" per line. Research code.
// The trampoline's bytes come from TRAMP (hex), made by checklab.sh.
import fs from 'node:fs';
import path from 'node:path';
const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { R, PC } = await imp('src/boot/bootlab.mjs');
const [bin, , file] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const e = createE101({ rom: fw.rom, blocks: fw.blocks, flashState: null, card: null, rtc: host.rtcSeconds('2026-12-07T12:00:00'),
  fast: false, cam: false, img: false, flashWrites: true, tilt: null });
let armed = false, done = false;
e.hook(0x7E44B0DA, 'TRAMP', () => { if (armed) { armed = false; R[PC] = 0x14000; } else e.ret(0); });
const run = (ms) => { const r = e.run({ maxLabMs: ms, maxMs: 600000 }); if (r.why !== 'labtime') { console.log('STOP', JSON.stringify(r)); process.exit(2); } };
run(3000);
e.wr(0x14000, Uint8Array.from(Buffer.from(process.env.TRAMP, 'hex')));
e.hook(Number(process.env.DONE), 'DONE', () => { done = true; });
const out = [];
for (const line of fs.readFileSync(file, 'latin1').split('\n')) {
  const b = Buffer.from(line + '\0', 'latin1');
  e.wr(0x15100, Uint8Array.from(b));
  e.wr(0x15ff0, new Uint8Array([line.length & 255, line.length >> 8, 0, 0]));
  e.wr(0xbe4f7a20, new Uint8Array([0]));  // PLAYED (runner.s, ST+32): each line is checked alone, as the model does
  done = false; armed = true;
  for (let i = 0; i < 50 && !done; i++) run(20);
  if (!done) { console.log('no return for', JSON.stringify(line)); process.exit(1); }
  const c = e.r32(0x15fe0) >>> 0, ms = e.r32(0x15fe4) >>> 0, a0 = e.r32(0x15fe8) >>> 0;
  out.push(`${c}\t${a0 - 0x15100}\t${c === 0x100 ? ms : 0}\t${line}`);
}
console.log(out.join('\n'));
