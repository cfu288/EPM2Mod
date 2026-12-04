// ssplay.mjs BIN STATE OUTDIR STEP...: the boot lab's play with one stand-in for the exposure task's shutter range.
// Research code, after experiments/2026-11-28-snap-focus/scripts/fnprobe.mjs.
//   OM_EMU_DIR=/path/to/om-emu OM_EMU_MODEL=E101 node ssplay.mjs build/ss-8000.BIN state.json out/ range:0d00:fa00 key:UP ...
// The emulator has no live view, so the exposure task never runs exp_cal_still and the shutter range that
// api_rec_Get_ShutterRange (0x7E688708 -> 0x7E587158) reads from RAM 0x60515E04 (fastest) and 0x60515E06 (slowest)
// stays 0: the arrow pad then does not move the shutter speed. Two stand-ins for the exposure task, with the values
// that exp_cal_still gives in the function harness (results/expcal.txt):
//   1. the step range:FAST:SLOW writes the two range words: 0d00:fa00 for ss-8000, 0c00:fa00 for stock and the
//      pinned build;
//   2. the step tv:HEX writes the shutter speed setting and the result Tv (see the step). The arrow pad does not
//      change the shutter speed in the emulator: in the state ShootingModeDirect the UP and DOWN events are not
//      taken (GUILOG: CheckEvent:FALSE), and the mode controller's step functions of setting 4 (0x7E7012D3,
//      0x7E701359) are never called.
// Steps: w:MS, key:NAME[:MS], shot:NAME, range:FASTHEX:SLOWHEX, tv:HEX, tag16:TAGHEX (print a
// 16-bit settings value), r16:ADDRHEX (print a RAM halfword).
// STATE is read at the start and written at the end.
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { KEYS, press, release } = await imp('src/boot/e101keys.mjs');
const { R } = await imp('src/boot/bootlab.mjs');

const [bin, stateFile, out, ...steps] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const e = createE101({
  rom: fw.rom, blocks: fw.blocks, flashState: host.readState(stateFile), card: null,
  rtc: host.rtcSeconds('2026-12-04T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
});
const tagPtr = (tag) => e.r32(0x603A0E38 + 8 * (tag >> 4) + 4) >>> 0;
// TRACE=addr,addr,...: print each address when it runs
for (const a of (process.env.TRACE ?? '').split(',').filter(Boolean)) e.hook(parseInt(a, 16), 'trace', () => console.log(`at ${a} d0 ${(R[0] >>> 0).toString(16)} lab ms ${e.labMs().toFixed(0)}`));
const run = (ms) => { const r = e.run({ maxLabMs: ms, maxMs: 600000 }); if (r.why !== 'labtime') { console.log('STOP', JSON.stringify(r)); process.exit(2); } };
fs.mkdirSync(out, { recursive: true });
run(1500);
for (const step of steps) {
  const f = step.split(':');
  if (f[0] === 'w') run(Number(f[1]));
  else if (f[0] === 'key') {
    if (!KEYS[f[1]]) { console.log('unknown key', f[1]); process.exit(2); }
    press(e, f[1]); run(Number(f[2] || 120)); release(e, f[1]); run(400);
  } else if (f[0] === 'shot') host.writePng(path.join(out, f[1] + '.png'), compose(e));
  else if (f[0] === 'range') { e.w16(0x60515E04, parseInt(f[1], 16)); e.w16(0x60515E06, parseInt(f[2], 16)); }
  else if (f[0] === 'tv') {
    // stand-in for one arrow-pad step and the exposure result that follows it: the shutter speed setting (info 4,
    // settings tag 0x80DA, MODE bank) and the result Tv (info 3000, tag 0xA02A) get the value
    const v = parseInt(f[1], 16); e.w16(tagPtr(0x80DA), v); e.w16(tagPtr(0xA02A), v);
  } else if (f[0] === 'tag16') console.log(`[${step}] 0x${e.r16(tagPtr(parseInt(f[1], 16))).toString(16)}`);
  else if (f[0] === 'r16') console.log(`[${step}] 0x${e.r16(parseInt(f[1], 16)).toString(16)}`);
  else { console.log('unknown step', step); process.exit(2); }
}
host.writeState(stateFile, e.flashStateDoc());
console.log('done at lab ms', e.labMs().toFixed(0), '| firmware errors', e.errLog.length);
