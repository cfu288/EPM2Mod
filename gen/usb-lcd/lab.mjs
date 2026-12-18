// lab.mjs IMAGE STATE OUTDIR: the emulator lab test of usb-lcd (gen/usb-lcd/mkspec.py). It boots the image to live
// view, sets Backlit LCD (setting 161) and the USB mode (setting 82), plugs the cable, and checks the screen's save
// level (0x605A5C74: 0 bright, 1 dimmed) against the Backlit LCD time. Exit status 0 when every check passes.
// The boot and plug code is experiments/2026-12-18-usb-backlight/scripts/backlight.mjs. The lab has no USB host
// (the link's connect is stubbed), so a plug stops at GUI 0x6003 with PC state 2 (MTP) or 1 (Storage).
//   OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 tools/node.sh node gen/usb-lcd/lab.mjs \
//     build/usb-lcd-no-stabilizer.BIN build/emu/state/webcam-7-pin-hole-wb-no-stabilizer-p.json build/emu/out/usb-lcd
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { press, release } = await imp('src/boot/e101keys.mjs');
const { R, PC, D0, D1, A0, MDR } = await imp('src/boot/bootlab.mjs');
const { buildFat16 } = await imp('src/boot/e101card.mjs');

const [bin, stateFile, outDir] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
fs.mkdirSync(outDir, { recursive: true });
const empty = fs.mkdtempSync(path.join(outDir, 'card-'));
const EV_LCD = 3848, MODE = 0x605A5C70, LEVEL = 0x605A5C74, PC_STATE = 0x605EFE80;

function boot() {
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState: host.readState(stateFile), card: buildFat16(host.folderTree(empty)).img,
    rtc: host.rtcSeconds('2026-12-18T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  });
  e.hook(0x7ECD1D9F, 'setd0', () => { R[D0] = 1; });   // the stand-in for start check 15 (armed.mjs)
  const rx = [];
  e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
  e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
  e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
  e.hook(0x7ECD3975, 'info4018', () => { if ((R[D0] & 0xffff) === 4018) e.ret(1); });
  e.hook(0x7E9C1F9F, 'link', () => { R[D0] = 0; R[PC] = R[MDR]; });   // the USB link's connect: the lab has no USB
  const lab = { e, stop: null, lcd: [], modes: [] };
  const t = () => Math.round(e.labMs());
  e.hook(0x7E4C9531, 'log_put', () => {
    if ((R[D0] & 0xffff) !== EV_LCD) return;
    const a = R[D1] >>> 0, b = R[A0] >>> 0;
    lab.lcd.push({ ms: t(), gui: a & 0xffff, action: (a >>> 16) & 0xff, pc: a >>> 24,
      backlit_lcd: b & 0xff, mode: (b >>> 8) & 0xff, level: (b >>> 16) & 0xff, live_on: b >>> 24 });
  });
  e.hook(0x7E68D7E2, 'save-mode', () => lab.modes.push({ ms: t(), mode: R[D0] | 0, from: '0x' + (R[MDR] >>> 0).toString(16) }));
  lab.run = (ms) => { if (lab.stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') lab.stop = { why: r.why, pc: (r.pc ?? 0).toString(16) }; };
  lab.key = (k) => { press(e, k); lab.run(120); release(e, k); };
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
  lab.level = () => e.r32(LEVEL);
  lab.mode = () => e.r32(MODE);
  // run until the level reads `want` or `limit` ms pass; return the lab time it took, or null
  lab.until = (want, limit) => { const t0 = e.labMs(); while (!lab.stop && e.labMs() - t0 < limit) { if (lab.level() === want) return Math.round(e.labMs() - t0); lab.run(100); } return lab.level() === want ? Math.round(e.labMs() - t0) : null; };
  return lab;
}

// One flow: boot, Backlit LCD `lcd` s (255 = Hold), USB mode `usb` (4 MTP, 1 Storage), plug, then watch the level.
function flow(name, lcd, usb) {
  const s = boot();
  s.run(4000); s.sh(':');
  for (const [id, v] of [[161, lcd], [82, usb]]) { s.sh(`app Set_CameraUserInfo ${id} ${v}`); s.sh(`app Set_CameraInfo ${id} ${v}`); }
  s.key('UP'); s.run(500);
  s.lcd.length = 0; s.modes.length = 0;
  s.sh('ui key skey 1024 0');                 // the cable's plug
  s.run(3000);
  const r = { name, lcd, usb, pc_state: s.e.r32(PC_STATE), gui: s.lcd.map((x) => x.gui.toString(16)), mode_after_plug: s.mode(),
    level_after_plug: s.level() };
  const armed = s.modes.filter((m) => m.mode === 1).at(-1);
  r.armed_at = armed ? armed.ms : null;
  r.dim_ms = s.until(1, 20000);               // from 3 s after the plug
  if (r.dim_ms !== null && armed) r.dim_after_arm_ms = Math.round(s.e.labMs()) - armed.ms;
  host.writePng(path.join(outDir, `${name}-dimmed.png`), compose(s.e));
  if (r.dim_ms !== null) {
    s.key('UP');
    r.level_after_key = s.level();
    r.redim_ms = s.until(1, 12000);           // from the key's release
  }
  r.mode_end = s.mode();
  r.setting161_end = s.sh('app Get_CameraUserInfo 161');
  r.events = s.lcd;
  r.mode_calls = s.modes;
  r.stop = s.stop;
  return r;
}

const checks = [];
const ok = (id, pass, detail) => checks.push({ id, pass: !!pass, detail });
const near = (v, want, tol) => v !== null && v !== undefined && Math.abs(v - want) <= tol;

const mtp = flow('mtp-8s', 8, 4);
ok('L1', mtp.pc_state === 2 && mtp.events.some((x) => x.action === 1 && x.pc === 2 && x.backlit_lcd === 8 && x.mode === 1),
  'MTP plug: usb_lcd action 1 (started), pc 2, backlit_lcd 8, mode 1');
ok('L2', near(mtp.dim_after_arm_ms, 8000, 600), `the level reads 1 (dimmed) 8 s after the start: ${mtp.dim_after_arm_ms} ms`);
ok('L3', mtp.level_after_key === 0, `UP wakes the screen: level ${mtp.level_after_key} after the key`);
ok('L4', near(mtp.redim_ms, 8000, 600), `dims again 8 s after the key: ${mtp.redim_ms} ms`);
ok('L5', mtp.mode_end === 1 && /\b8\b/.test(mtp.setting161_end ?? ''), `mode ${mtp.mode_end} at the end; setting 161 still 8: ${mtp.setting161_end}`);

const sto = flow('storage-8s', 8, 1);
ok('S1', sto.pc_state === 1 && sto.dim_ms === null && sto.mode_end === 0 && !sto.mode_calls.some((m) => m.mode === 1),
  `Storage: no start, mode ${sto.mode_end}, never dimmed in 23 s`);
ok('S2', sto.events.length > 0 && sto.events.every((x) => x.action === 3), 'Storage: usb_lcd action 3 (not MTP) only');

const hold = flow('mtp-hold', 255, 4);
ok('H1', hold.dim_ms === null && hold.events.some((x) => x.action === 1 && x.backlit_lcd === 255),
  `Hold in MTP: started with backlit_lcd 255, never dimmed in 23 s (level ${hold.level_after_plug})`);

const flows = [mtp, sto, hold];
ok('F1', flows.every((f) => f.stop === null), 'no lab stop (fault, freeze or limit) in any flow');

const out = { checks, flows };
fs.writeFileSync(path.join(outDir, 'lab.json'), JSON.stringify(out, null, 1));
for (const c of checks) console.log(`${c.pass ? 'PASS' : 'FAIL'} ${c.id}  ${c.detail}`);
process.exit(checks.every((c) => c.pass) ? 0 : 1);
