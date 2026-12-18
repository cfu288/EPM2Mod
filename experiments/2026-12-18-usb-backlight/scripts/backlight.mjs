// backlight.mjs IMAGE STATE OUTDIR WHICH: the Backlit LCD timer (setting 161, timer 31) in the boot lab, in live view
// and after a cable plug. WHICH: base, base30, control (no plug), mtp (82 = 4), storage (82 = 1), or
// pc:sh=sdk_api_A09_8 (plug with 82 = 4, then arm the save mode from the shell). Research code (NOTES.md of this
// folder); the boot and plug code is experiments/2026-12-16-saved-mtp/scripts/plug.mjs. One JSON object on stdout.
// The lab has no USB host (link connect stubbed), so a plug stops at GUI 0x6003 ("One Moment"), PC state 2.
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { press, release } = await imp('src/boot/e101keys.mjs');
const { R, PC, D0, D1, D2, A0, MDR, SP } = await imp('src/boot/bootlab.mjs');
const { buildFat16 } = await imp('src/boot/e101card.mjs');

const [bin, stateFile, outDir] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const h = (v) => '0x' + (v >>> 0).toString(16);
fs.mkdirSync(outDir, { recursive: true });
const empty = fs.mkdtempSync(path.join(outDir, 'card-'));

function boot() {
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState: host.readState(stateFile), card: buildFat16(host.folderTree(empty)).img,
    rtc: host.rtcSeconds('2026-12-16T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  });
  e.hook(0x7ECD1D9F, 'setd0', () => { R[D0] = 1; });   // the stand-in for start check 15 (armed.mjs)
  const rx = [];
  e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
  e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
  e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
  // the camera's info 4018 is not 0 (its selection screen shows); the lab's is 0 (armed-start NOTES section 5)
  e.hook(0x7ECD3975, 'info4018', () => { if ((R[D0] & 0xffff) === 4018) e.ret(1); });
  const lab = { e, stop: null, gui: [], ev: [], connect: [], log: [] };
  e.hook(0x7ECE08B1, 'pc-event', () => lab.ev.push(`${Math.round(e.labMs())} ms ${h(R[D2])}`));   // the PC sub-app's event (V code)
  e.hook(0x7ECE09FC, 'connect', () => lab.connect.push(`${Math.round(e.labMs())} ms mode-arg ${R[D0] | 0}`));
  e.hook(0x7E9C1F9F, 'link', () => { R[D0] = 0; R[PC] = R[MDR]; });   // the USB link's connect: the lab has no USB
  e.hook(0x7E4C9531, 'log_put', () => {
    const id = R[D0] & 0xffff;
    if (id === 5) lab.gui.push(R[D1] & 0xffff); else lab.log.push(`${Math.round(e.labMs())} ms id ${id} ${h(R[D1])} ${h(R[A0])}`);
  });
  lab.run = (ms) => { if (lab.stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') lab.stop = { why: r.why, pc: h(r.pc ?? 0) }; };
  lab.key = (k, ms = 1000) => { press(e, k); lab.run(120); release(e, k); lab.run(ms); };
  lab.shot = (name) => host.writePng(path.join(outDir, `${name}.png`), compose(e));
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
  return lab;
}


function trace(s) {
  s.bl = [];
  const t = () => Math.round(s.e.labMs());
  s.e.hook(0x7E68D7E2, 'save-mode', () => s.bl.push(`${t()} ms Set_Save_Brightness_Mode ${R[D0] | 0} from ${h(R[MDR])}`));
  s.e.hook(0x7E68E678, 'timer', () => { if ((R[D0] & 0xff) === 31) s.bl.push(`${t()} ms timer31 ${R[D1] | 0} ms from ${h(R[MDR])}`); });
  s.e.hook(0x7E96EE8F, 'endSaveLcd', () => s.bl.push(`${t()} ms api endSaveLcd from ${h(R[MDR])} sp+0 ${h(s.e.r32(R[SP]))}`));
  s.e.hook(0x7E96F9FB, 'startSaveLcd', () => s.bl.push(`${t()} ms api startSaveLcd ${R[D0] | 0} from ${h(R[MDR])} stack ${[0,4,8,12,16,20,24,28,32,36,40,44,48,52,56,60].map((o) => h(s.e.r32(R[SP] + o))).join(' ')}`));
  s.e.hook(0x7E99D819, 'cc-start', () => s.bl.push(`${t()} ms CameraCommon::startSaveLcd ${R[D0] | 0} ${R[D1] | 0} from ${h(R[MDR])}`));
  s.e.hook(0x7E99D8E3, 'cc-end', () => s.bl.push(`${t()} ms CameraCommon::endSaveLcd ${R[D0] | 0} from ${h(R[MDR])}`));
  s.e.hook(0x7E99D885, 'cc-c4', () => s.bl.push(`${t()} ms CameraCommon::vt+8 ${R[D0] | 0} from ${h(R[MDR])}`));
  s.e.hook(0x7E68D92D, 'apply', () => s.bl.push(`${t()} ms apply ${R[D0] | 0} from ${h(R[MDR])}`));
}

function run(v, lcd) {
  const s = boot(); trace(s);
  s.run(4000); s.sh(':');
  const r = { usb: v, lcd_before: s.sh('app Get_CameraUserInfo 161') };
  if (lcd !== null) { s.sh(`app Set_CameraUserInfo 161 ${lcd}`); s.sh(`app Set_CameraInfo 161 ${lcd}`); }
  r.lcd = s.sh('app Get_CameraUserInfo 161');
  s.key('UP', 500);                       // a key press re-arms the timer with the new value
  const mark = (name) => { r[name] = { bl: s.bl.splice(0), gui: s.gui.splice(0).map(h) }; };
  mark('setup');
  s.run(30000); mark('idle_30s'); s.shot(`idle-${v}`);
  s.key('UP', 1000); mark('key_up');
  if (v !== null) {
    s.sh(`app Set_CameraUserInfo 82 ${v}`); s.sh(`app Set_CameraInfo 82 ${v}`);
    mark('before_plug');
    if (v !== 0) s.sh('ui key skey 1024 0'); s.run(3000); mark('plug'); r.pc_state = s.e.r32(0x605EFE80);
    s.run(30000); mark('plugged_idle_30s'); s.shot(`plugged-${v}`);
    s.key('UP', 1000); mark('plugged_key_up');
  }
  r.stop = s.stop;
  return r;
}
function pclive(evs) {
  const s = boot(); trace(s);
  const gs = () => h(s.e.r16 ? s.e.r16(0xBE4FD096) : (s.e.r32(0xBE4FD094) >>> 16));
  s.run(4000); s.sh(':');
  s.sh('app Set_CameraUserInfo 161 8'); s.sh('app Set_CameraInfo 161 8');
  s.sh('app Set_CameraUserInfo 82 4'); s.sh('app Set_CameraInfo 82 4');
  const r = { gui0: gs() };
  const mark = (name) => { r[name] = { gui: gs(), pc: s.e.r32(0x605EFE80), mode: s.e.r32(0x605A5C70), level: s.e.r32(0x605A5C74), bl: s.bl.splice(0) }; };
  mark('setup');
  s.sh('ui key skey 1024 0'); s.run(3000); mark('plug');
  for (const ev of evs) {
    if (ev.startsWith('sh=')) { r['sh_' + ev] = s.sh(ev.slice(3).replace(/_/g, ' ')); s.run(1000); mark('after_' + ev); continue; }
    r['ev_' + ev] = s.sh(`app evstat ${ev}`); s.run(4000); mark('after_' + ev);
  }
  s.shot('pclive');
  s.run(30000); mark('idle_30s');
  s.key('UP', 1000); mark('key_up');
  s.run(30000); mark('idle2_30s');
  s.key('OK', 1000); mark('key_ok');
  s.run(20000); mark('idle3_20s');
  r.save_mode = s.e.r32(0x605A5C70); r.armed_ms = s.e.r32(0x605A65E8); r.setting161 = s.sh('app Get_CameraUserInfo 161');
  r.stop = s.stop;
  return r;
}
let out_pc;
const which = process.argv[5] ?? 'all';
if (which.startsWith('pc:')) out_pc = pclive(which.slice(3).split(',').filter(Boolean));
const out = {};
if (typeof out_pc !== 'undefined') out.pc = out_pc;
if (which === 'all' || which === 'base') out.base = run(null, 8);
if (which === 'control') out.control = run(0, 8);
if (which === 'base30') out.base30 = run(null, 30);
if (which === 'all' || which === 'mtp') out.mtp = run(4, 8);
if (which === 'all' || which === 'storage') out.storage = run(1, 8);
console.log(JSON.stringify(out, null, 1));
