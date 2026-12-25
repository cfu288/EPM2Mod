// lab.mjs IMAGE STATE OUTDIR: the emulator lab test of usb-screen (gen/usb-screen/mkspec.py). It boots the image to
// live view, sets Backlit LCD (setting 161) and the USB mode (setting 82), plugs the cable, and checks each call of
// CameraCommon::ctrlLcdBacklight (0x7E99DBA9: 0 off, 1 on) and each usb_screen record against the table of
// gen/usb-screen/scrn.s. A session needs a USB host, which the lab has not: the flows set usb-tools' live_on and
// writes_off (live 0x101, the webcam: both 1; live 1, tethered shooting: live_on only) and the GUI state copy in RAM,
// which is what L_GUI and SCRN read. Exit status 0 when every check passes.
// The boot and plug code is experiments/2026-12-18-usb-backlight/scripts/backlight.mjs. The lab has no USB host
// (the link's connect is stubbed), so a plug stops at GUI 0x6003 with PC state 2 (MTP) or 1 (Storage).
//   OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 tools/node.sh node gen/usb-screen/lab.mjs \
//     build/webcam-10-no-stabilizer.BIN build/emu/state/webcam-7-pin-hole-wb-no-stabilizer-p.json build/emu/out/usb-screen
import fs from 'node:fs';
import path from 'node:path';

process.env.OM_EMU_DCACHE ??= '1';                  // the camera's write-back data cache (om-emu mem.mjs)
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
const LIVE_ON = 0xBF0EB7F4, WRITES_OFF = 0xBF0EB7FC, GUI_COPY = 0xBE4FD096, BACKLIGHT = 0x7E99DBA9, TCB_ENTRY = 0x60758B74;
// the backlight's state in the table of the power control task PER_PCONT (camscreen.POWER_TABLE), read as memory
// holds it: byte 1 of row 0 (PWM channel 2) and of row 6 (port 181)
const PWM_ON = 0xA0417339, PORT_ON = 0xA04173E1;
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
  // The camera's write-back data cache is the emulator's own model (om-emu mem.mjs, A-DCACHE; on at the top of this
  // file): no part of this lab knows how our code writes.
  e.hook(0x7E449541, 'OlyTaSt', () => {
    const id = R[D0] >>> 0;
    if (id === 0x93 && lab.busy > 0) { lab.busy--; lab.refused = (lab.refused || 0) + 1; R[D0] = 0x7FF; }
  });
  e.hook(BACKLIGHT, 'backlight', () => { const from = R[MDR] >>> 0; lab.modes.push({ ms: t(), on: R[D0] | 0, ours: (from >= 0x7E9B939A && from < 0x7E9B9564) || (from >= 0x7E9B8C98 && from < 0x7E9B8E20) }); });
  // L_GUI's GUI state (d0): the made-up one of a session, which the lab cannot reach by itself; R_GUI copies it on
  lab.gui = 0;
  e.hook(0x7EE3CC98, 'L_GUI', () => { if (lab.gui) R[D0] = lab.gui; });
  // While a movie records (0x5302), a stock event once a second wakes the level as a key does, so with the timer running
  // it never stays 1 (camera, webcam-16, 2026-12-25: 78 s bright with Backlit LCD 8 s).
  let second = 0;
  lab.run = (ms) => {
    for (let left = ms; left > 0 && !lab.stop; left -= 100) {
      lab.go(Math.min(left, 100));
      if (lab.gui === 0x5302 && e.labMs() - second >= 1000) { second = e.labMs(); if (e.r32(MODE) === 1) e.w32(LEVEL, 0); }
    }
  };
  lab.go = (ms) => { if (lab.stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') lab.stop = { why: r.why, pc: (r.pc ?? 0).toString(16) }; };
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
  // the emulator answers this message itself (S-PWM); here the firmware's own task takes it, as on the camera
  e.hook(0x7E466435, 'power message', () => {});
  lab.light = () => `${e.r8(PWM_ON)}${e.r8(PORT_ON)}`;
  lab.pwm = [];                               // each start (1) and stop (0) of PWM channel 2, the backlight's
  e.hook(0x7E46690E, 'pwm-start', () => { if ((R[D0] & 0xff) === 2) lab.pwm.push(1); });
  e.hook(0x7E46693B, 'pwm-stop', () => { if ((R[D0] & 0xff) === 2) lab.pwm.push(0); });
  lab.words = [];                             // each event word that reaches the app's event entry, and its caller
  e.hook(0x7E880F0C, 'app-event', () => lab.words.push(`${(R[D0] >>> 0).toString(16)}<${(R[MDR] >>> 0).toString(16)}`));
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
// what live does: the webcam's 0x101 (as the camera's words are while it streams: 1 + the movie writes skipped), 1, 0x200
const gui = (s, v) => { s.gui = v; s.e.w16(GUI_COPY, v); };
const webcamOn = (s) => { s.e.w32(WRITES_OFF, 40); s.e.w32(LIVE_ON, 1); gui(s, 0x5302); };
const tetherOn = (s) => { s.e.w32(WRITES_OFF, 0); s.e.w32(LIVE_ON, 1); gui(s, 0x5100); };
const sessionEnd = (s) => { s.e.w32(WRITES_OFF, 0); s.e.w32(LIVE_ON, 0); gui(s, 0x5100); };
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

// The camera test presses over the cable (`ui key skey`): the same event word from the same caller as a hand press, and
// the same screen; and the backlight's state follows the light both ways.
const cable = flow('cable-key', 8, 4, (s, r) => {
  s.until(1, 20000); s.run(1500);
  const press = (how) => { s.words.length = 0; s.pwm.length = 0; const t0 = ms(s); how(); s.run(1500); const lit = s.light(); s.until(1, 20000); s.run(1500); return { t0, lit, dark: s.light(), words: s.words.join(), pwm: s.pwm.join(), acts: s.lcd.filter((x) => x.ms >= t0).map((x) => x.action).join() }; };
  r.hand = press(() => s.key('UP'));
  r.cable = press(() => { s.sh('ui key skey 5 0'); s.sh('ui key skey 5 1'); });
  r.half = press(() => { s.sh('ui key skey 256 0'); s.sh('ui key skey 256 1'); });
});
const same = (a, b) => a.acts === '2,1' && a.acts === b.acts && a.pwm === b.pwm;
ok('KC1', cable.hand.words !== '' && cable.hand.words === cable.cable.words && same(cable.hand, cable.cable),
  `a key over the cable is a hand press: events ${cable.cable.words}, records ${cable.cable.acts}`);
ok('KC2', same(cable.hand, cable.half), `the shutter button halfway over the cable: events ${cable.half.words}, records ${cable.half.acts}`);
ok('B1', [cable.hand, cable.cable, cable.half].every((x) => x.lit === '11' && x.dark === '00' && x.pwm === '1,0'),
  `the backlight's state reads 11 while the PWM channel runs and 00 after it stops: ${[cable.hand, cable.cable, cable.half].map((x) => `${x.lit}/${x.dark}`).join(' ')}`);

const live = flow('session', 8, 4, (s, r) => {
  s.run(1000);
  r.t0 = ms(s);
  webcamOn(s);   // a webcam session streams
  s.run(6500);
  r.t1 = ms(s);
  sessionEnd(s);   // it ends: live 0x200, live view
  s.run(1500);
});
const offs = live.calls.filter((c) => c.ours && c.on === 0 && c.ms >= live.t0 && c.ms < live.t1);
ok('S1', offs.length >= 2 && act(live, 3, live.t0), `session: ${offs.length} backlight offs in 6.5 s (again every 5 s), one usb_screen action 3`);
ok('S2', call(live, 1, live.t1) && act(live, 4, live.t1), 'session end: backlight on, usb_screen action 4');

const late = flow('session-after-timeout', 8, 4, (s, r) => {
  s.until(1, 20000); s.run(1500);              // the timer had the screen off (action 1) before the session
  r.t0 = ms(s);
  webcamOn(s);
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
  gui(s, 0x9123);                  // the update's screen (0x9123) while the screen is off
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
  gui(s, 0x9123);                   // the update starts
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
  s.e.w8(WAKE, 1);                             // what W_OP does at 0x948C, the computer's wake request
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
  webcamOn(s);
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

// Tethered shooting (live 1): the stock timer and its wake, as with no session. `s.key` is a press on the camera.
const tether = flow('tether', 8, 4, (s, r) => {
  s.run(1000);
  r.t0 = ms(s);
  tetherOn(s);
  s.key('UP');                                 // the timer starts again here
  s.run(6000);
  r.t1 = ms(s);
  r.dim_ms = s.until(1, 20000);
  s.run(1500);
  r.t2 = ms(s);
  s.key('UP');
  s.run(1500);
  r.t3 = ms(s);
  s.run(12000);
  r.t4 = ms(s);
  sessionEnd(s);
  s.run(1500);
});
const early = tether.calls.filter((c) => c.ours && c.on === 0 && c.ms >= tether.t0 && c.ms < tether.t1);
ok('TE1', early.length === 0 && !act(tether, 3, 0), `tethering starts: ${early.length} backlight offs in 6 s, no usb_screen action 3`);
ok('TE2', tether.dim_ms !== null && call(tether, 0, tether.t1) && act(tether, 1, tether.t1)?.live_on === 1,
  `tethering: off after the timer (${tether.dim_ms} ms), usb_screen action 1 with live_on 1`);
const teOn = call(tether, 1, tether.t2 - 200);
ok('TE3', teOn && teOn.ms - tether.t2 < 1200 && act(tether, 2, tether.t2 - 200)?.live_on === 1,
  `tethering: a key lights it ${teOn ? teOn.ms - tether.t2 : null} ms after, usb_screen action 2 with live_on 1`);
ok('TE4', act(tether, 1, tether.t3)?.live_on === 1 && !act(tether, 3, 0),
  'tethering: off again after the timer (action 1), never action 3');

const teDark = flow('tether-wake', 8, 4, (s, r) => {
  s.until(1, 20000); s.run(1500);              // the USB screen had gone dark
  tetherOn(s); s.run(1000);
  r.t0 = ms(s);
  s.e.w8(WAKE, 1);                             // the computer's one wake request at the start (camtether)
  s.run(1500);
  r.level = s.level(); r.hold = s.e.r8(HOLD);
  r.t1 = ms(s);
  s.run(12000);
});
ok('TE5', call(teDark, 1, teDark.t0) && act(teDark, 9, teDark.t0) && teDark.level === 0 && teDark.hold === 0 && act(teDark, 1, teDark.t1),
  `tethering that starts with the screen dark: the wake request lights it (action 9, level ${teDark.level}), the stock timer runs again`);

const swap = flow('webcam-after-tether', 8, 4, (s, r) => {
  s.run(1000); tetherOn(s); s.run(2000); sessionEnd(s); s.run(1500);
  r.t0 = ms(s);
  webcamOn(s); s.run(2000);
  r.t1 = ms(s);
  tetherOn(s); s.run(1500);                    // live 1 in the same connection
});
ok('TE6', act(swap, 3, swap.t0) && call(swap, 0, swap.t0) && act(swap, 4, swap.t1) && call(swap, 1, swap.t1),
  'a webcam session after tethering is dark (action 3), and live 1 after it lights the screen (action 4)');

// The webcam's recording, and keys on the camera while it streams: each lights the screen for the Backlit LCD time.
const wkey = flow('webcam-key', 8, 4, (s, r) => {
  const movie = () => { s.sh('ui key skey 4617 0'); s.sh('ui key skey 4617 1'); };
  s.run(1000);
  webcamOn(s); gui(s, 0x5100);
  s.run(1500);
  r.t0 = ms(s);
  movie();                                     // the computer's movie key starts the recording
  gui(s, 0x5302);
  r.t1 = ms(s);
  s.run(14000);                                // no key: dark
  movie();                                     // the computer's movie key while it records
  s.run(2000);
  r.t2 = ms(s);
  s.key('UP');
  s.run(6000);
  r.t3 = ms(s);
  s.key('UP');                                 // a second key while it is lit
  s.run(6000);
  r.t4 = ms(s);
  s.run(8000);
  r.t5 = ms(s);
  s.sh('ui key skey 256 0'); s.sh('ui key skey 256 1');   // the shutter button halfway, after the dark
  s.run(12000);
  r.t6 = ms(s);
  s.key('OK'); s.run(1500);
  r.t7 = ms(s);
  sessionEnd(s); s.run(1500);
  r.level_end = s.level();
});
const offIn = (r, a, b) => r.calls.filter((c) => c.ours && c.on === 0 && c.ms >= a && c.ms < b).length;
const recs = (r, a, b) => r.events.filter((x) => x.ms >= a && x.ms < b).map((x) => x.action).join();
ok('K1', recs(wkey, wkey.t0, wkey.t2) === '' && offIn(wkey, wkey.t1, wkey.t2) >= 2,
  `webcam, the computer's movie key twice and 16 s of recording: dark, records [${recs(wkey, wkey.t0, wkey.t2)}]`);
const k2 = act(wkey, 11, wkey.t2);
ok('K2', k2 && k2.ms - wkey.t2 < 1200 && k2.live_on === 1 && offIn(wkey, k2.ms, wkey.t3) === 0,
  `a key in the stream: on ${k2 ? k2.ms - wkey.t2 : null} ms after (action 11), no off for 6 s`);
ok('K3', recs(wkey, wkey.t3, wkey.t5) === '11,3' && offIn(wkey, wkey.t3, wkey.t4) === 0,
  `a second key while lit starts the time again, then dark: records [${recs(wkey, wkey.t3, wkey.t5)}]`);
const k4 = act(wkey, 11, wkey.t5), k4off = act(wkey, 3, wkey.t5);
ok('K4', recs(wkey, wkey.t5, wkey.t6) === '11,3' && k4off.ms - k4.ms >= 7500 && k4off.ms - k4.ms <= 10000,
  `the shutter button halfway after the dark: on, off ${k4 && k4off ? k4off.ms - k4.ms : null} ms later: [${recs(wkey, wkey.t5, wkey.t6)}]`);
ok('K5', recs(wkey, wkey.t6, Infinity) === '11,4' && wkey.level_end === 0,
  `a key, then the session's end: [${recs(wkey, wkey.t6, Infinity)}], level ${wkey.level_end}`);

const wlong = flow('webcam-key-hold', 255, 4, (s, r) => {
  s.run(1000); webcamOn(s); s.run(7000);
  r.t0 = ms(s);
  s.key('UP'); s.run(1500);
  r.hold = s.e.r8(HOLD);
  s.e.w8(HOLD, 2);                             // its last ticks
  s.run(2500);
});
ok('K6', recs(wlong, wlong.t0, Infinity) === '11,3' && wlong.hold > 110 && wlong.hold <= 120,
  `Backlit LCD at Hold: a key lights it for 60 s (${wlong.hold} ticks left after 1.5 s), then dark: [${recs(wlong, wlong.t0, Infinity)}]`);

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

const flows = [mtp, cable, live, late, leave, other, refused, fl, wk, wks, tether, teDark, swap, wkey, wlong, busy, sto, hold];
ok('F1', flows.every((f) => f.stop === null), 'no lab stop (fault, freeze or limit) in any flow');

fs.writeFileSync(path.join(outDir, 'lab.json'), JSON.stringify({ checks, flows }, null, 1));
for (const c of checks) console.log(`${c.pass ? 'PASS' : 'FAIL'} ${c.id}  ${c.detail}`);
process.exit(checks.every((c) => c.pass) ? 0 : 1);
