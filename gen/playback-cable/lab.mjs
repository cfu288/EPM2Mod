// lab.mjs IMAGE STATE CARD OUTDIR [before]: the emulator test of playback-cable (PLAN.md). CARD is a folder with two
// photos. With `before` the image is webcam-17, and the checks are what the camera did with it (probes 080 and 082 of
// 2026-12-26): only a lab that repeats those can say anything about the new build.
// The camera's code decides everything; the lab makes up only what it has no hardware for:
// - the USB link: its connect (0x7E9C1F9F) answers 0; "connected" (0x3000049) takes the place of a key's event at the
//   app's queue (0x7ECD0E96); `live` calls the link callback with status 50 and writes live_on and writes_off, as usb.s;
// - playback's picture commands (queue 80), answered done: no picture is drawn, for the lab has no JPEG codec;
// - the answer of info 4018 and of start check 15, as the other labs of gen/.
// Start values: the cable is in (port 3 low) before the first instruction, and the settings come from a start before it,
// which saved them at power-off. Exit status 0: all checks pass.
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { press, release } = await imp('src/boot/e101keys.mjs');
const { R, PC, D0, D1, A0, A3, MDR } = await imp('src/boot/bootlab.mjs');
const { buildFat16 } = await imp('src/boot/e101card.mjs');

const [bin, stateFile, cardDir, outDir, before] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
fs.mkdirSync(outDir, { recursive: true });
const none = fs.mkdtempSync(path.join(outDir, 'empty-'));
const PC_STATE = 0x605EFE80, LIVE_ON = 0xBF0EB7F4, WRITES_OFF = 0xBF0EB7FC, EV = 3862;
const CONNECTED = 0x3000049;
const hex = (x) => '0x' + (x >>> 0).toString(16);

function start({ card = cardDir, state, cable = false }) {
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState: state, card: card ? buildFat16(host.folderTree(card)).img : null,
    rtc: host.rtcSeconds('2026-12-26T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
    takeFake: [0x19, 0x2A], apiFake: Array.from({ length: 64 }, (_, i) => `80:${i.toString(16)}`),
  });
  if (cable) e.ports &= ~8;      // port 3, key 0x400: the cable is in before the first instruction
  const s = { e, stop: null, gui: 0, guis: [], codes: [], posts: [], logs: [], usb: [], prints: [], inject: null, rx: [] };
  e.hook(0x7ECD1D9F, 'check15', () => { R[D0] = 1; });
  e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(s.rx.length ? 1 : 0));
  e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(s.rx.length ? s.rx.shift() : 0));
  e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (s.rx.length) R[PC] = 0x7E44E8DE; });
  e.hook(0x7ECD3975, 'info4018', () => { if ((R[D0] & 0xffff) === 4018) e.ret(1); });
  e.hook(0x7E9C1F9F, 'link', () => { R[D0] = 0; R[PC] = R[MDR]; });
  e.hook(0x7ECD0E96, 'event', () => { if (s.inject !== null) { e.w32(R[A3] >>> 0, s.inject); s.inject = null; } });
  e.hook(0x7ECDF6E4, 'gui', () => { const g = R[D0] & 0xffff; if (g !== s.gui) { s.gui = g; s.guis.push(hex(g)); } });
  e.hook(0x7ECD6574, 'subapp', () => s.codes.push(R[D0] >>> 0));       // a sub-app change that a handler asks for
  e.hook(0x7ED01004, 'usb-screen-choice', () => s.usb.push('99'));       // event 99's own work: print or USB screen
  e.hook(0x7E4C9531, 'log_put', () => {
    if ((R[D0] & 0xffff) !== EV) return;
    const w = R[D1] >>> 0;
    s.logs.push(`mode ${w & 255} photos ${(w >>> 8) & 255} webcam ${R[A0] >>> 0}`);
  });
  s.run = (ms) => { if (s.stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') s.stop = `${r.why} at ${hex(r.pc ?? 0)}`; };
  s.key = (k, after = 900) => { press(e, k); s.run(120); release(e, k); s.run(after); };
  s.event = (event, after = 1500) => { s.inject = event; s.key('UP', after); };
  s.sh = (line) => {
    const c0 = e.console.length;
    for (const ch of line + '\r') s.rx.push(ch.charCodeAt(0));
    for (let i = 0; i < 40 && !s.stop; i++) {
      s.run(100);
      const text = e.console.slice(c0), at = text.indexOf(line);
      if (at >= 0 && text.indexOf('USR> ', at) >= 0) return text.slice(at + line.length, text.indexOf('USR> ', at)).trim();
    }
    return null;
  };
  s.info = (id) => { const m = /(-?\d+)\s*$/.exec(s.sh(`app Get_CameraInfo ${id}`) ?? ''); return m ? Number(m[1]) : null; };
  s.set = (id, v) => { s.sh(`app Set_CameraUserInfo ${id} ${v}`); s.sh(`app Set_CameraInfo ${id} ${v}`); };
  s.mark = () => { const m = { codes: s.codes.length, logs: s.logs.length, usb: s.usb.length, guis: s.guis.length }; return () => ({ gui: hex(s.gui), codes: s.codes.slice(m.codes), logs: s.logs.slice(m.logs), event99: s.usb.length - m.usb, guis: s.guis.slice(m.guis), mode: s.e.r32(PC_STATE) }); };
  // `live 1`'s own way in: the link callback 0x7ECE0A5F(object, 2, 50, 1), as usb.s calls it, through a pad in low RAM
  s.live = (webcam, after = 3000) => {
    e.w32(LIVE_ON, 1); e.w32(WRITES_OFF, webcam ? 1 : 0);
    const pad = 0x00012100, le = (v) => [0, 8, 16, 24].map((n) => (v >>> n) & 255);
    e.wr(pad, [0xF8, 0xFE, 0xFC, 0x80, 2, 0x85, 50, 0x95, 1, 0xFC, 0xDC, ...le(e.r32(0x605EFEB0)), 0xDD, ...le(0x7ECE0A5F - (pad + 15)), 0xA0, 32, 0xF8, 0xFE, 4, 0xF0, 0xFC]);
    e.post(pad, 0, 0); s.run(after);
  };
  s.shot = (name) => host.writePng(path.join(outDir, name + '.png'), compose(e));
  s.run(4000); s.sh(':');
  return s;
}
// The settings of every flow; INFO's three displays that wait for a decoded picture (254-256) are off.
const SETTINGS = { 82: 4, 27: 0, 254: 0, 255: 0, 256: 0, 257: 1 };
const LIVE_VIEW = (s) => [0x51, 0x53].includes(s.gui >> 8);
const saved = new Map();      // settings and card -> the flash state after a start that wrote and saved them
function savedState(settings, card) {
  const key = JSON.stringify([settings, card]);
  if (!saved.has(key)) {
    const s = start({ state: host.readState(stateFile), card });
    for (let i = 0; i < 6 && !LIVE_VIEW(s); i++) s.key('MENU', 600);
    for (const [id, v] of Object.entries({ ...SETTINGS, ...settings })) s.set(id, v);
    s.key('POWER', 2500);
    if (s.stop) throw new Error(`the first start stopped: ${s.stop}`);
    saved.set(key, JSON.stringify(s.e.flashStateDoc()));
  }
  return JSON.parse(saved.get(key));
}
function boot({ settings = {}, cable = false, card } = {}) {
  const s = start({ state: savedState(settings, card), card, cable });
  for (let i = 0; !cable && i < 6 && !LIVE_VIEW(s); i++) s.key('MENU', 600);
  return s;
}
// the camera with the cable in, after the computer's `live 1` (or the webcam's `live 0x101`)
function tether({ webcam = false, ...rest } = {}) {
  const s = boot({ ...rest, cable: true });
  s.event(CONNECTED); s.live(webcam);
  return s;
}
// One tethered camera for the flows that start and end in live view, for a start takes long. Keep these flows together:
// the emulator runs one camera at a time.
let one;
const shared = () => (one ??= tether());
const plug = (s) => { s.sh('ui key skey 1024 0'); s.run(2500); };
const unplug = (s) => { s.sh('ui key skey 1024 1'); s.run(2500); };
const half = (s) => { s.sh('ui key skey 256 0'); s.sh('ui key skey 256 1'); s.run(2000); };

const checks = [];
const ok = (id, pass, detail) => { checks.push(!!pass); console.log(`${pass ? 'PASS' : 'FAIL'} ${id}  ${detail}`); };
const only = process.env.ONLY?.split(',');
// one flow: `f(s, step)` returns [pass, detail]; `step(action)` runs it and says what happened. A lab stop fails it.
function flow(id, start_, f) {
  if (only && !only.includes(id)) return;
  const s = start_();
  const step = (action) => { const m = s.mark(); action(s); return m(); };
  const [pass, detail] = f(s, step);
  ok(id, pass && !s.stop, detail + (s.stop ? `; the lab stopped: ${s.stop}` : ''));
}
const say = (r) => `GUI ${r.gui}, codes [${r.codes}], event 99 x${r.event99}${r.logs.length ? `, ${r.logs.join('; ')}` : ''}`;
const PLAY = (s) => s.key('PLAY', 2000), PHOTOS = 'mode 2 photos 1 webcam 0';
const displays = (s, shot) => { const seen = []; for (let i = 0; i < 6; i++) { s.key('INFO'); seen.push(s.info(27)); if (shot && i < 2) s.shot(`${shot}-${seen[i]}`); } return seen.join(); };

if (before) {   // webcam-17 on the camera, 2026-12-26
  flow('F1', tether, (s, step) => { const p = step(PLAY), i = displays(s); half(s); const h = hex(s.gui); s.shot('F1-print-screen'); const l = step((x) => x.key('LEFT', 2000)); return [p.gui === '0x3000' && p.event99 === 1 && new Set(i.split(',')).size === 1 && h === '0x3000' && l.gui === '0x600b', `PLAY ${say(p)}; INFO x6: setting 27 = ${i}; half press ${h}; LEFT ${l.gui} (camera 082, 075: 0x3000, no change, 0x600b)`]; });
  flow('F2', tether, (s, step) => { PLAY(s); const l = step((x) => x.live(false)); return [l.gui === '0x5100', `live 1 from the print screen: ${say(l)} (camera 082: 0x5100)`]; });
} else {
  const back = (name, action) => (s, step) => { const p = step(PLAY), b = step(action); return [p.gui === '0x3000' && p.event99 === 0 && b.gui === '0x5100' && s.e.r32(LIVE_ON) === 1 && s.e.r32(PC_STATE) === 2, `${name}: ${say(b)}, live_on ${s.e.r32(LIVE_ON)}, mode ${s.e.r32(PC_STATE)}`]; };
  const starts = { 'Light Box On': {}, 'Light Box Off': { 257: 0 }, 'Backlit LCD 8 s': { 161: 8 }, 'Backlit LCD Hold': { 161: 255 } };
  const without = [];          // INFO's displays without the cable; the Backlit LCD flows compare with Light Box On
  Object.entries(starts).forEach(([name, settings], i) => flow(`E1.${i + 1}`, () => tether({ settings }), (s, step) => {
    const p = step(PLAY); const seen = displays(s, `E1-${i + 1}-display`);
    if (i < 2) { const battery = boot({ settings }); battery.key('PLAY', 2000); without[i] = displays(battery); }
    return [p.gui === '0x3000' && p.event99 === 0 && p.logs.join() === PHOTOS && seen === (without[i] ?? without[0]) && seen.split(',').includes('11') === (settings[257] !== 0), `${name}: PLAY ${say(p)}; INFO x6: ${seen}, without the cable ${without[i] ?? without[0]}`];
  }));
  flow('E3', shared, (s, step) => { PLAY(s); const r = step((x) => { x.key('RIGHT'); x.shot('E3-right'); x.key('LEFT'); }); PLAY(s); return [r.gui === '0x3000' && !r.codes.length, `RIGHT, LEFT: ${say(r)}`]; });
  flow('E4', shared, back('PLAY again', PLAY));
  flow('E5', shared, back('half press', half));
  flow('E6', shared, (s, step) => { PLAY(s); const m = step((x) => x.key('MENU', 2000)); s.shot('E6-menu'); const b = step((x) => { for (let i = 0; i < 4 && !LIVE_VIEW(x); i++) x.key('MENU'); }); return [m.gui.startsWith('0x57') && b.gui === '0x5100', `MENU: ${say(m)}; MENU until live view: ${say(b)}`]; });
  flow('E7', shared, back('live 1', (s) => s.live(false)));
  flow('E14', shared, (s, step) => { PLAY(s); const r = step((x) => x.run(90000)); const b = step(PLAY); return [r.gui === '0x3000' && !r.codes.length && b.gui === '0x5100', `90 s without a key: ${say(r)}; PLAY ${say(b)}`]; });
  flow('E16', shared, (s) => { const seen = []; for (let i = 0; i < 6; i++) { PLAY(s); seen.push(hex(s.gui)); } return [seen.join() === '0x3000,0x5100,0x3000,0x5100,0x3000,0x5100', `PLAY x6: ${seen}`]; });
  flow('E8', tether, (s, step) => { PLAY(s); const r = step(unplug); return [r.codes.join() === '7' && r.gui.startsWith('0x200'), `unplug: ${say(r)}`]; });
  flow('E9', boot, (s, step) => { plug(s); s.event(CONNECTED); s.live(false); PLAY(s); const r = step((x) => x.key('POWER', 2500)); return [r.codes.join() === '7' && r.gui.startsWith('0x200'), `ON/OFF (cable plugged in after the start): ${say(r)}`]; });
  flow('E10', boot, (s, step) => { const p = step(PLAY), c = step(plug); s.shot('E10-print-screen'); const k = step((x) => x.key('OK', 2500)); return [p.logs.length === 0 && c.event99 === 1 && c.gui === '0x3000' && k.codes.join() === '24', `a cable plugged in during playback: ${say(c)}; OK (PC/Custom Print): ${say(k)}`]; });
  flow('E11', () => tether({ settings: { 82: 0 } }), (s, step) => { const p = step(PLAY); return [p.event99 === 1 && p.logs.join() === 'mode 1 photos 0 webcam 0', `Storage: PLAY ${say(p)}`]; });
  flow('E12', () => tether({ webcam: true }), (s, step) => { const p = step(PLAY), q = step(PLAY); return [p.gui === '0x3000' && p.event99 === 1 && p.logs.join() === 'mode 2 photos 0 webcam 1' && q.gui === '0x3000' && !q.codes.length, `webcam session: PLAY ${say(p)}; PLAY ${say(q)}`]; });
  flow('E13', boot, (s, step) => { s.e.w32(PC_STATE, 2); const p = step(PLAY), q = step(PLAY); return [p.gui === '0x3000' && p.event99 === 0 && !p.logs.length && q.gui === '0x5100', `no cable, the mode word 2 by hand: PLAY ${say(p)}; PLAY ${say(q)}`]; });
  flow('E15', () => tether({ card: none }), (s, step) => { const p = step(PLAY); s.shot('E15-empty'); const q = step(PLAY); return [p.event99 === 0 && q.gui === '0x5100', `empty card: PLAY ${say(p)}; PLAY ${say(q)}`]; });
}
fs.rmSync(none, { recursive: true });
console.log(`${checks.filter(Boolean).length} of ${checks.length} pass`);
process.exit(checks.length && checks.every(Boolean) ? 0 : 1);
