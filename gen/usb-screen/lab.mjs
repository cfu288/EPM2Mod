// lab.mjs IMAGE STATE OUTDIR: the emulator lab test of usb-screen (gen/usb-screen/mkspec.py). It boots the image to
// live view, sets Backlit LCD (setting 161) and the USB mode (setting 82), plugs the cable, and checks each call of
// CameraCommon::ctrlLcdBacklight (0x7E99DBA9: 0 off, 1 on) and each usb_screen record against the table of
// gen/usb-screen/scrn.s. A webcam session needs a USB host, which the lab has not: the flows set usb-tools' live_on
// and the GUI state copy in RAM, which is what SCRN reads. Exit status 0 when every check passes.
// The boot and plug code is experiments/2026-12-18-usb-backlight/scripts/backlight.mjs. The lab has no USB host
// (the link's connect is stubbed), so a plug stops at GUI 0x6003 with PC state 2 (MTP) or 1 (Storage).
//   OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 tools/node.sh node gen/usb-screen/lab.mjs \
//     build/webcam-10-no-stabilizer.BIN build/emu/state/webcam-7-pin-hole-wb-no-stabilizer-p.json build/emu/out/usb-screen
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
const EV_SCREEN = 3861, MODE = 0x605A5C70, LEVEL = 0x605A5C74, PC_STATE = 0x605EFE80;
const LIVE_ON = 0xBF0EB7F4, GUI_COPY = 0xBE4FD096, BACKLIGHT = 0x7E99DBA9, TCB_ENTRY = 0x60758B74;
const FLASH = 0xBE4FD040 + 125, WAKE = 0xBE4FD040 + 126, HOLD = 0xBE4FD040 + 127;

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
    if ((R[D0] & 0xffff) !== EV_SCREEN) return;
    const a = R[D1] >>> 0;
    lab.lcd.push({ ms: t(), gui: a & 0xffff, action: (a >>> 16) & 0xff, live_on: a >>> 24, result: R[A0] >>> 0 });
  });
  // busy: the first OlyTaSt of our task is refused: the id becomes one the kernel refuses (its own error path)
  lab.busy = 0;
  lab.camera = true;
  // The kernel reads its task control blocks through the uncached view (their list nodes are 0xA0758xxx), and the
  // data cache is write-back: a store to the entry copy through the cached view (0x60758xxx) stays in the cache, so
  // the start reads the stock entry from memory, and the store reaches memory only later (webcam-10, -11 and -12 on
  // the camera, 2026-12-20/21: the stock loop ran, and a later peek read our entry). The emulator has no cache, so
  // the lab models it: when our code stores the entry word through the cached view, the start runs the stock entry.
  const STOCK = { 0x92: [0x60758AFC, 0x7E501E1D], 0x93: [0x60758B74, 0x7E501E63] };
  const cachedStore = (at) => {
    const pat = Buffer.alloc(4); pat.writeUInt32LE(at >>> 0);
    for (const [lo, hi] of [[0x7E9B939A, 0x7E9B9564], [0x7E9B8C98, 0x7E9B8E20]]) {
      const code = Buffer.from(e.rd(lo, hi - lo));
      for (let i = code.indexOf(pat); i >= 2; i = code.indexOf(pat, i + 1)) if (code[i - 2] === 0xFC && code[i - 1] === 0x81) return true;
    }
    return false;
  };
  lab.started = {};
  e.hook(0x7E449541, 'OlyTaSt', () => {
    const id = R[D0] >>> 0;
    if (lab.camera && STOCK[id] && !lab.started[id] && cachedStore(STOCK[id][0])) {
      const [at, stock] = STOCK[id], ours = e.r32(at) >>> 0, back = R[MDR] >>> 0;
      lab.started[id] = true;
      lab.stale = (lab.stale || 0) + 1;
      e.w32(at, stock);
      e.hook(back, 'evict-' + id, () => { if (e.r32(at) >>> 0 === stock) e.w32(at, ours); });
      return;
    }
    if (id === 0x93 && lab.busy > 0) { lab.busy--; lab.refused = (lab.refused || 0) + 1; R[D0] = 0x7FF; }
  });
  e.hook(BACKLIGHT, 'backlight', () => { const from = R[MDR] >>> 0; lab.modes.push({ ms: t(), on: R[D0] | 0, ours: (from >= 0x7E9B939A && from < 0x7E9B9564) || (from >= 0x7E9B8C98 && from < 0x7E9B8E20) }); });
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

// One flow: boot, Backlit LCD `lcd` s (255 = Hold), USB mode `usb` (4 MTP, 1 Storage), plug; `then(s)` runs the rest.
function flow(name, lcd, usb, then, before = () => {}) {
  const s = boot();
  s.run(4000); s.sh(':');
  before(s);
  for (const [id, v] of [[161, lcd], [82, usb]]) { s.sh(`app Set_CameraUserInfo ${id} ${v}`); s.sh(`app Set_CameraInfo ${id} ${v}`); }
  s.key('UP'); s.run(500);
  s.lcd.length = 0; s.modes.length = 0;
  s.sh('ui key skey 1024 0');                 // the cable's plug
  s.run(3000);
  const r = { name, lcd, usb, pc_state: s.e.r32(PC_STATE) };
  then(s, r);
  r.events = s.lcd; r.calls = s.modes; r.stop = s.stop;
  return r;
}
const ms = (s) => Math.round(s.e.labMs());
// the first backlight call with `on` after `from` ms, and its record's action
const call = (r, on, from) => r.calls.find((c) => c.ours && c.on === on && c.ms >= from);
const ours = (r) => r.calls.filter((c) => c.ours).length;
const act = (r, action, from) => r.events.find((x) => x.action === action && x.ms >= from);

const checks = [];
const ok = (id, pass, detail) => checks.push({ id, pass: !!pass, detail });

const mtp = flow('mtp-8s', 8, 4, (s, r) => {
  r.t0 = ms(s);
  r.dim_ms = s.until(1, 20000);               // the stock timer runs out: the level reads 1
  s.run(1500);
  r.after_dim = ms(s);
  s.key('UP');                                // the stock wake: the level reads 0
  r.key_ms = ms(s);
  s.run(1500);
  r.level_after_key = s.level();
});
const off1 = call(mtp, 0, mtp.t0), act1 = act(mtp, 1, mtp.t0);
ok('O1', mtp.pc_state === 2 && mtp.dim_ms !== null && off1 && act1, `timer ran out after ${mtp.dim_ms} ms: backlight off at ${off1?.ms} ms, usb_screen action 1`);
const on2 = call(mtp, 1, mtp.key_ms - 200), act2 = act(mtp, 2, mtp.key_ms - 200);
ok('O2', on2 && act2 && on2.ms - mtp.key_ms < 1200, `a key: backlight on ${on2 ? on2.ms - mtp.key_ms : null} ms after it, usb_screen action 2`);

const live = flow('session', 8, 4, (s, r) => {
  s.run(1000);
  r.t0 = ms(s);
  s.e.w32(LIVE_ON, 1); s.e.w16(GUI_COPY, 0x5302);   // our session streams (live_on 1, a shooting state)
  s.run(6500);
  r.t1 = ms(s);
  s.e.w32(LIVE_ON, 0); s.e.w16(GUI_COPY, 0x5100);   // it ends: live 0x200, live view
  s.run(1500);
});
const offs = live.calls.filter((c) => c.ours && c.on === 0 && c.ms >= live.t0 && c.ms < live.t1);
ok('S1', offs.length >= 2 && act(live, 3, live.t0), `session: ${offs.length} backlight offs in 6.5 s (again every 5 s), one usb_screen action 3`);
ok('S2', call(live, 1, live.t1) && act(live, 4, live.t1), 'session end: backlight on, usb_screen action 4');

const late = flow('session-after-timeout', 8, 4, (s, r) => {
  s.until(1, 20000); s.run(1500);              // the timer had the screen off (action 1) before the session
  r.t0 = ms(s);
  s.e.w32(LIVE_ON, 1); s.e.w16(GUI_COPY, 0x5302);
  s.run(6500);
});
ok('S3', act(late, 1, 0) && act(late, 3, late.t0) && call(late, 0, late.t0),
  `a session that starts with the screen already off: its off is recorded (action 3) and sent (camera, webcam-13, 2026-12-21: no record)`);

const leave = flow('leave-mtp', 8, 4, (s, r) => {
  s.until(1, 20000); s.run(1500);
  r.t0 = ms(s);
  s.e.w32(PC_STATE, 0);                       // the camera leaves MTP
  s.run(1500);
  r.run_after = s.e.r8(0xBE4FD040 + 120);
});
ok('L1', call(leave, 1, leave.t0) && act(leave, 6, leave.t0) && leave.run_after === 0, `left MTP while off: backlight on, action 6, the task ended (RUN ${leave.run_after})`);

const other = flow('update-screen', 8, 4, (s, r) => {
  s.until(1, 20000); s.run(1500);
  r.t0 = ms(s);
  s.e.w16(GUI_COPY, 0x9123);                  // the update's screen (0x9123) while the screen is off
  s.run(1500);
});
ok('U1', call(other, 1, other.t0) && act(other, 5, other.t0), 'another screen (0x9123, the update) while off: backlight on, usb_screen action 5');

const refused = flow('refused', 8, 4, (s, r) => {
  s.run(3000);
}, (s) => s.e.w32(TCB_ENTRY, 0x7E501E1D));    // the control block holds another entry before the plug
const a7 = refused.events.find((x) => x.action === 7);
ok('R1', a7 && a7.result === 0x7E501E1D && ours(refused) === 0, `the task's entry word was not stock: usb_screen action 7 (result ${a7 ? a7.result.toString(16) : null}), no backlight call`);

const fl = flow('flash-waits', 8, 4, (s, r) => {
  s.until(1, 20000); s.run(1500);              // dark after the timer
  r.t0 = ms(s);
  s.e.w8(FLASH, 1);                            // what F_MODE does at 0x911C (F_MODE and W_OP: gen/usb-flash-screen/lab.mjs)
  s.run(30000);                                // the owner's question: the timer would have run out three times
  r.t1 = ms(s);
  s.e.w16(GUI_COPY, 0x9123);                   // the update starts
  s.run(1500);
  s.e.w32(PC_STATE, 0);                        // and the camera leaves USB to write its flash
  s.run(1500);
});
const flOffs = fl.calls.filter((c) => c.ours && c.on === 0 && c.ms >= fl.t0);
ok('FL1', call(fl, 1, fl.t0) && act(fl, 8, fl.t0) && flOffs.length === 0,
  `a flash from its first op to the end of the update (30 s of waiting, the update, leaving USB): backlight on, action 8, ${flOffs.length} backlight offs`);

const wk = flow('wake-request', 8, 4, (s, r) => {
  s.until(1, 20000); s.run(1500);
  r.t0 = ms(s);
  s.e.w8(WAKE, 1);                             // what W_OP does at 0x948C, the menu bar app's Turn Camera Screen On
  s.run(1500);
  r.level = s.level();
  r.t1 = ms(s);
  s.run(15000);                                // the stock timer runs again
});
const on9 = call(wk, 1, wk.t0), again = act(wk, 1, wk.t1);
ok('W1', on9 && act(wk, 9, wk.t0) && wk.level === 0 && again,
  `the wake request when dark: backlight on, action 9, level ${wk.level}, off again (action 1) ${again ? again.ms - wk.t1 : null} ms later`);

const wks = flow('wake-in-session', 8, 4, (s, r) => {
  s.run(1000);
  s.e.w32(LIVE_ON, 1); s.e.w16(GUI_COPY, 0x5302);
  s.run(2000);
  r.t0 = ms(s);
  s.e.w8(WAKE, 1);
  s.run(6000);
  r.hold = s.e.r8(HOLD);
  r.t1 = ms(s);
  s.run(6000);
});
const heldOffs = wks.calls.filter((c) => c.ours && c.on === 0 && c.ms >= wks.t0 && c.ms < wks.t1);
ok('W2', call(wks, 1, wks.t0) && act(wks, 9, wks.t0) && heldOffs.length === 0 && call(wks, 0, wks.t1),
  `the wake request in our session: on (action 9), no off for 6 s (hold ${wks.hold} ticks left), off again after the Backlit LCD time`);

const busy = flow('task-busy-at-plug', 8, 4, (s, r) => {
  s.key('UP'); s.run(1000);                   // a GUI event after the refusal: S_GUI tries again
  r.t0 = ms(s);
  r.dim_ms = s.until(1, 20000);
  s.run(1500);
  r.refused = s.refused || 0;
}, (s) => { s.busy = 1; });
const a10 = busy.events.find((x) => x.action === 10);
ok('T1', busy.refused === 1 && a10 && call(busy, 0, busy.t0) && act(busy, 1, busy.t0),
  `the first task start refused (${busy.refused}, action 10 ${a10 ? 'logged' : 'missing'}): started at the next GUI event, then off after the timer`);

const sto = flow('storage-8s', 8, 1, (s) => { s.run(20000); });
ok('N1', sto.pc_state === 1 && ours(sto) === 0 && sto.events.length === 0, `Storage: ${ours(sto)} backlight calls from our code (${sto.calls.length} in all), ${sto.events.length} usb_screen records`);
const hold = flow('mtp-hold', 255, 4, (s) => { s.run(20000); });
ok('N2', ours(hold) === 0 && hold.events.length === 0, `Hold: ${ours(hold)} backlight calls from our code in 20 s (${hold.calls.length} in all)`);

const flows = [mtp, live, late, leave, other, refused, fl, wk, wks, busy, sto, hold];
ok('F1', flows.every((f) => f.stop === null), 'no lab stop (fault, freeze or limit) in any flow');

fs.writeFileSync(path.join(outDir, 'lab.json'), JSON.stringify({ checks, flows }, null, 1));
for (const c of checks) console.log(`${c.pass ? 'PASS' : 'FAIL'} ${c.id}  ${c.detail}`);
process.exit(checks.every((c) => c.pass) ? 0 : 1);
