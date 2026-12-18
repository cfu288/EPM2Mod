// lab.mjs IMAGE STATE OUTDIR: the emulator's check that the frame list's RAM is left alone. It fills
// 0x7E4F7198-0x7E4F9000 (between the card runner's RAM and the log's rings; the list is 0x7E4F7200-0x7E4F7408)
// with a pattern before the start, then boots to live view and goes through the menu, playback, INFO, a half press
// and a USB plug in MTP and in Storage. Exit status 0 when no byte of the range changed. The lab records no movie,
// so F_LIST never runs here: a write in the range is another writer. The boot and plug code is gen/usb-lcd/lab.mjs.
//   OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 tools/node.sh node gen/frame-list/lab.mjs \
//     build/usb-lcd-frames-no-stabilizer.BIN build/emu/state/webcam-7-pin-hole-wb-no-stabilizer-p.json OUT
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { press, release } = await imp('src/boot/e101keys.mjs');
const { R, PC, D0, MDR } = await imp('src/boot/bootlab.mjs');
const { buildFat16 } = await imp('src/boot/e101card.mjs');

const [bin, stateFile, outDir] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
fs.mkdirSync(outDir, { recursive: true });
const empty = fs.mkdtempSync(path.join(outDir, 'card-'));
const LO = 0x7E4F7198, HI = 0x7E4F9000, FILL = 0xC3C3C3C3;

function flow(name, usb) {
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState: host.readState(stateFile), card: buildFat16(host.folderTree(empty)).img,
    rtc: host.rtcSeconds('2026-12-18T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  });
  e.hook(0x7ECD1D9F, 'setd0', () => { R[D0] = 1; });
  const rx = [];
  e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
  e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
  e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
  e.hook(0x7ECD3975, 'info4018', () => { if ((R[D0] & 0xffff) === 4018) e.ret(1); });
  e.hook(0x7E9C1F9F, 'link', () => { R[D0] = 0; R[PC] = R[MDR]; });
  for (let a = LO; a < HI; a += 4) e.w32(a, FILL);
  const alias = e.r32(0xBE4F7200) >>> 0 === FILL;   // the uncached view that F_LIST and the host use is the same RAM
  let stop = null;
  const run = (ms) => { if (stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') stop = r.why; };
  const key = (k) => { press(e, k); run(150); release(e, k); run(800); };
  const sh = (line) => { for (const ch of line + '\r') rx.push(ch.charCodeAt(0)); run(1500); };
  run(4000); sh(':');
  for (const k of ['MENU', 'MENU', 'PLAY', 'PLAY', 'INFO', 'INFO', 'S1', 'UP']) key(k);
  sh(`app Set_CameraUserInfo 82 ${usb}`); sh(`app Set_CameraInfo 82 ${usb}`);
  sh('ui key skey 1024 0');                   // the cable's plug
  run(5000);
  const changed = [];
  for (let a = LO; a < HI; a += 4) if (e.r32(a) >>> 0 !== FILL) changed.push('0x' + a.toString(16));
  return { name, stop, alias, changed: changed.length, first: changed.slice(0, 8) };
}

const flows = [flow('mtp', 4), flow('storage', 1)];
fs.writeFileSync(path.join(outDir, 'lab.json'), JSON.stringify(flows, null, 1));
let pass = true;
for (const f of flows) {
  const ok = f.stop === null && f.alias && f.changed === 0;
  pass &&= ok;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${f.name}  ${f.changed} words of 0x${LO.toString(16)}-0x${HI.toString(16)} changed ${f.first.join(' ')}; uncached view the same RAM: ${f.alias}; lab stop ${f.stop}`);
}
process.exit(pass ? 0 : 1);
