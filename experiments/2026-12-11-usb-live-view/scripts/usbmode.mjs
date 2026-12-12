// usbmode.mjs IMAGE STATE: USB Mode (setting 82) = 4 in the lab, as experiments/2026-12-08-armed-start did for 0 and
// 255 (its armed.mjs `usb` case, whose boot this copies). One JSON object on stdout. Research code. Run with
//   OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 tools/node.sh node THIS IMAGE STATE.json
// For 82 = 4, 0 and 255: set it in both stores and read it back; plug the cable in live view (`ui key skey 1024 0`)
// with info 4018 as the lab has it (0) and forced to 1 (as the camera, where Auto shows the selection screen); record
// the GUI state word, the PC state word 0x605EFE80, the connection type TPC_ON 0x7F089339 gets (byte at a0) and which
// op-list builder runs (A 0x7F089754 Storage, B 0x7F08993C MTP, C 0x7F089AB3, D 0x7F089BFA). Then 82 = 4 through a
// power cycle: the start, the value, and a plug again.
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { press, release } = await imp('src/boot/e101keys.mjs');
const { R, PC, MDR, D0, A0 } = await imp('src/boot/bootlab.mjs');

const [bin, stateFile] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const h = (v) => '0x' + (v >>> 0).toString(16);
const BUILDERS = { 0x7F089754: 'A (Storage)', 0x7F08993C: 'B (MTP)', 0x7F089AB3: 'C', 0x7F089BFA: 'D' };

function boot(flashState, force4018) {
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState, card: null,
    rtc: host.rtcSeconds('2026-12-12T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  });
  const rx = [];
  e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
  e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
  e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
  if (force4018) e.hook(0x7ECD3975, 'info4018', () => { if ((R[D0] & 0xffff) === 4018) e.ret(1); });
  const lab = { e, stop: null, gui: [], tpc: [], built: [] };
  e.hook(0x7E9C1F9F, 'link', () => { R[D0] = 0; R[PC] = R[MDR]; });   // the USB link's connect: the lab has no USB (as armed.mjs)
  e.hook(0x7F089339, 'TPC_ON', () => lab.tpc.push(e.r8(R[A0] >>> 0)));
  for (const [a, nm] of Object.entries(BUILDERS)) e.hook(Number(a), 'B-' + nm, () => lab.built.push(nm));
  // the GUI state (u16 0xBE4FD096, as camh264.GUI_STATE), sampled every 100 ms of lab time; a change is kept
  const gui = () => { const g = e.r16(0xBE4FD096); if (lab.gui.at(-1) !== g) lab.gui.push(g); };
  lab.run = (ms) => { for (let t = 0; t < ms && !lab.stop; t += 100) { const r = e.run({ maxLabMs: Math.min(100, ms - t), maxMs: 1200000 }); if (r.why !== 'labtime') lab.stop = { why: r.why, pc: h(r.pc ?? 0) }; gui(); } };
  lab.key = (k, ms = 1000) => { press(e, k); lab.run(120); release(e, k); lab.run(ms); };
  lab.sh = (line) => {
    const c0 = e.console.length, t0 = e.labMs();
    for (const ch of line + '\r') rx.push(ch.charCodeAt(0));
    while (!lab.stop && e.labMs() - t0 < 4000) {
      lab.run(100);
      const text = e.console.slice(c0), echo = text.indexOf(line);
      if (echo >= 0 && text.indexOf('USR> ', echo) >= 0) { lab.run(300); return text.slice(echo + line.length, text.indexOf('USR> ', echo)).trim(); }
    }
    return null;
  };
  lab.val = (id) => ({ current: lab.sh(`app Get_CameraInfo ${id}`), stored: lab.sh(`app Get_CameraUserInfo ${id}`) });
  lab.plug = () => {
    const g0 = lab.gui.length, t0 = lab.tpc.length, b0 = lab.built.length;
    const answer = lab.sh('ui key skey 1024 0'); lab.run(3000);
    return { answer, gui: lab.gui.slice(g0).map(h), pc_state: e.r32(0x605EFE80), tpc_on_type: lab.tpc.slice(t0), builders: lab.built.slice(b0), stop: lab.stop };
  };
  lab.off = () => { lab.key('POWER', 2500); return e.flashStateDoc(); };
  return lab;
}

const state = () => host.readState(stateFile);
const out = { plug: {} };
for (const force of [false, true]) for (const v of [4, 0, 255]) {
  const s = boot(state(), force);
  s.run(4000); s.sh(':');
  const r = { set: [s.sh(`app Set_CameraUserInfo 82 ${v}`), s.sh(`app Set_CameraInfo 82 ${v}`)], value: s.val(82) };
  Object.assign(r, s.plug());
  out.plug[`82=${v}, info 4018 ${force ? 'forced to 1' : 'as the lab (0)'}`] = r;
}
const s = boot(state(), true);
s.run(4000); s.sh(':'); s.sh('app Set_CameraUserInfo 82 4'); s.sh('app Set_CameraInfo 82 4');
const s2 = boot(s.off(), true);
s2.run(9000); s2.sh(':');
out.restart = { live_view: s2.gui.some((g) => (g >> 8) === 0x51), gui: s2.gui.slice(0, 6).map(h), value: s2.val(82), stop: s2.stop };
out.restart.plug = s2.plug();
console.log(JSON.stringify(out, null, 1));
