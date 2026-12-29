// lab.mjs IMAGE STATE: the emulator lab test of usb-onoff (gen/usb-onoff/onoff.s). It boots the image, plugs the cable
// in, opens live view over USB and presses ON/OFF. Exit status 0 when every check passes.
// The cable is port 3 of the system controller (om-emu e101dev.mjs): low with the cable in. `ui key skey 1024` sends only
// the key event, and then the next press of ON/OFF makes the firmware see an unplug. The lab has no USB host, so the
// link's state and "start live view" are calls of the link's callback, with the values that the driver gives it.
//   OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 tools/node.sh node gen/usb-onoff/lab.mjs \
//     build/webcam-19.BIN build/emu/state/webcam-7-pin-hole-wb-no-stabilizer-p.json
import path from 'node:path';

process.env.OM_EMU_DCACHE ??= '1';                  // the camera's write-back data cache (om-emu mem.mjs)
const imp = (p) => import(path.join(process.env.OM_EMU_DIR, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { press, release } = await imp('src/boot/e101keys.mjs');
const { buildFat16 } = await imp('src/boot/e101card.mjs');
const { R, PC, D0, D1, A0, A1, SP, MDR } = await imp('src/boot/bootlab.mjs');

const [bin, stateFile] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const EV_ONOFF = 3877, CABLE = 8;
const NOPHOTO = 0x602B0D10;                         // 1: the camera takes no photo
const PC_STATE = 0x605EFE80, GUI = 0xBE4FD096, LIVE_ON = 0xBF0EB7F4;
const LINK_CALLBACK = 0x7ECE0A5A, LINK_OWNER = 0x605EFEB0, BACK = 0x7E45D5BB;
const CONNECTED = [7, 0xF0000002], START_LIVE = [50, 1];

function boot() {
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState: host.readState(stateFile), card: buildFat16(null).img,
    rtc: host.rtcSeconds('2026-12-29T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  });
  const s = { e, stop: null, records: [] }, rx = [];
  let call = null, saved = null;
  e.hook(0x7ECD1D9F, 'setd0', () => { R[D0] = 1; });   // the stand-in for start check 15 (armed.mjs)
  // the shell's task makes the callback's call: its registers are kept and put back
  e.hook(BACK, 'back', () => { if (saved) { saved.forEach((v, k) => { R[k] = v; }); saved = null; } });
  e.hook(0x7E44B0DA, 'S-RXSTAT', () => {
    if (!call) { e.ret(rx.length ? 1 : 0); return; }
    saved = R.slice();
    R[SP] = (R[SP] - 128) >>> 0; e.w32(R[SP], BACK); R[MDR] = BACK | 0;
    [R[D0], R[D1], R[A0], R[A1]] = [2, call[0], e.r32(LINK_OWNER) | 0, call[1] | 0];
    R[PC] = LINK_CALLBACK | 0; call = null;
  });
  e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
  e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
  e.hook(0x7ECD3975, 'info4018', () => { if ((R[D0] & 0xffff) === 4018) e.ret(1); });
  e.hook(0x7E9C1F9F, 'link', () => { R[D0] = 0; R[PC] = R[MDR]; });   // the USB link's connect: the lab has no USB
  e.hook(0x7E4C9531, 'log_put', () => { if ((R[D0] & 0xffff) === EV_ONOFF) s.records.push(R[D1] & 0xffff); });
  s.run = (ms) => {
    if (s.stop) return;
    const { why, pc } = e.run({ maxLabMs: ms, maxMs: 600000 });
    if (why !== 'labtime') s.stop = `${why} at 0x${pc.toString(16)}`;
  };
  s.sh = (line) => { for (const c of `${line}\r`) rx.push(c.charCodeAt(0)); s.run(700); };
  s.link = (status) => { call = status; s.run(200); s.sh(':'); s.run(2500); };
  s.onoff = () => { press(e, 'POWER'); s.run(60); release(e, 'POWER'); s.run(1500); };
  s.gui = () => e.r16(GUI);
  s.nophoto = () => e.r32(NOPHOTO);
  s.run(4000); s.sh(':');
  return s;
}

const checks = [];
const ok = (id, pass, detail) => checks.push([id, pass, detail]);
const hex = (v) => `0x${v.toString(16)}`;

const usb = boot();
for (const [id, v] of [[161, 255], [82, 4]]) { usb.sh(`app Set_CameraUserInfo ${id} ${v}`); usb.sh(`app Set_CameraInfo ${id} ${v}`); }
usb.e.setPorts(usb.e.ports & ~CABLE);
usb.run(3000);
usb.link(CONNECTED); usb.e.w32(LIVE_ON, 1); usb.link(START_LIVE);
ok('P0', usb.e.r32(PC_STATE) === 2 && usb.gui() === 0x5100 && usb.nophoto() === 0,
  `live view over USB: PC state ${usb.e.r32(PC_STATE)}, GUI ${hex(usb.gui())}, no-photo word ${usb.nophoto()}`);
const words = [];
for (let n = 0; n < 2; n++) { usb.onoff(); words.push(usb.nophoto()); }
ok('P1', words.every((w) => w === 0) && usb.gui() === 0x5100, `ON/OFF twice: no-photo word ${words}, GUI ${hex(usb.gui())}`);
ok('P2', usb.records.length === 2 && usb.records.every((g) => g === 0x5100), `usb_onoff records: ${usb.records.map(hex)}`);
usb.e.setPorts(usb.e.ports | CABLE);
usb.run(3000);
ok('P3', usb.gui() === 0x2001, `the cable out: GUI ${hex(usb.gui())}`);

const alone = boot();
alone.onoff(); alone.run(1500);
ok('P4', alone.gui() === 0x2001 && alone.records.length === 0, `ON/OFF with no cable: GUI ${hex(alone.gui())}, ${alone.records.length} usb_onoff records`);
ok('F1', !usb.stop && !alone.stop, `no lab stop: ${JSON.stringify([usb.stop, alone.stop])}`);

for (const [id, pass, detail] of checks) console.log(`${pass ? 'PASS' : 'FAIL'} ${id}  ${detail}`);
process.exit(checks.every(([, pass]) => pass) ? 0 : 1);
