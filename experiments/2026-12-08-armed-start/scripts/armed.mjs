// armed.mjs IMAGE STATE CARDDIR CASE OUTDIR: lab runs of the card runner's stored arm (NOTES.md of this folder).
// Research code. One JSON object on stdout. CARDDIR holds EPM2CMD.BIN (stamped for IMAGE) and EPM2LOOK.BIN.
// CASE: arm | unset | nofile | badstamp | menu | pull | reset | useronly | currentonly | row | usb | old0 (on runner-2) | texts:N
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { press, release } = await imp('src/boot/e101keys.mjs');
const { R, PC, D0, D1, A0, MDR } = await imp('src/boot/bootlab.mjs');
const { buildFat16, listFat } = await imp('src/boot/e101card.mjs');

const [bin, stateFile, cardDir, whichArg, outDir] = process.argv.slice(2);
const [which, whichN] = whichArg.split(':');
const fw = host.readBin(bin, 'E101');
const h = (v) => '0x' + (v >>> 0).toString(16);
const D9 = Array(9).fill('DOWN'), D6 = Array(6).fill('DOWN');
const ROW = ['MENU', 'RIGHT', 'OK', 'DOWN', 'DOWN', 'DOWN', 'RIGHT', ...D9, 'RIGHT', ...D6, 'DOWN'];   // Custom Menu J, the row
const NAMES = { 3328: 'cmd_arm', 3329: 'cmd_start', 3330: 'cmd_op', 3331: 'cmd_val', 3332: 'cmd_data', 3333: 'cmd_end', 3334: 'cmd_armrun' };
const RUN = 0x7E4FD095;
const ARM_LINES = ['app Set_CameraUserInfo 448 2', 'app Set_CameraInfo 448 2'];
fs.mkdirSync(outDir, { recursive: true });

function cardImage(keep) {
  const dir = fs.mkdtempSync(path.join(outDir, 'card-'));
  for (const f of fs.readdirSync(cardDir)) if (keep(f) && fs.statSync(path.join(cardDir, f)).isFile()) fs.copyFileSync(path.join(cardDir, f), path.join(dir, f));
  return { dir, img: () => buildFat16(host.folderTree(dir)).img };
}

function boot(flashState, card, force4018) {
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState, card,
    rtc: host.rtcSeconds('2026-12-08T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  });
  e.hook(0x7ECD1D9F, 'setd0', () => { R[D0] = 1; });   // the stand-in for start check 15
  const rx = [];                                        // the console's input (sdkrun.mjs of 2026-12-07-sdk-api)
  e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
  e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
  e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
  // the camera's info 4018 is not 0 (the selection screen shows there); the lab's is 0
  if (force4018) e.hook(0x7ECD3975, 'info4018', () => { if ((R[D0] & 0xffff) === 4018) e.ret(1); });
  const lab = { e, stop: null, all: [], gui: [], w448: [], r448: {} };
  // every read of the row's setting by prm_get (current) and by the stored getter: the callers, counted
  for (const [a, nm, key] of [[0x7E457C75, 'prm_get', 0xD7A1], [0x7E67FC52, 'Get_CameraUserInfo', 448], [0x7E67F822, 'Get_CameraInfo', 448]])
    e.hook(a, 'r448-' + nm, () => { if ((R[D0] & 0xffff) === key) { const k = `${nm} from ${h(R[MDR])}`; lab.r448[k] = (lab.r448[k] ?? 0) + 1; } });
  e.hook(0x7E9CA886, 'reset', () => { lab.reset = (lab.reset ?? 0) + 1; });   // SettingController::resetSetting
  // every write of the row's setting: the info setters (current, stored), the GUI's setSetting, prm_set of its tag
  for (const [a, nm, key] of [[0x7E67F882, 'Set_CameraInfo', 448], [0x7E67FC78, 'Set_CameraUserInfo', 448], [0x7EE01D4E, 'setSetting', 448], [0x7E457CED, 'prm_set', 0xD7A1]])
    e.hook(a, 'w448-' + nm, () => { if ((R[D0] & 0xffff) === key) lab.w448.push(`${Math.round(e.labMs())} ms ${nm}(${R[D1] | 0}) from ${h(R[MDR])} gui ${h(lab.gui.at(-1) ?? 0)}`); });
  e.hook(0x7E9C1F9F, 'link', () => { R[D0] = 0; R[PC] = R[MDR]; });   // the USB link's connect: the lab has no USB
  e.hook(0x7E4C9531, 'log_put', () => {
    const id = R[D0] & 0xffff;
    if (id === 5) lab.gui.push(R[D1] & 0xffff);
    lab.all.push([Math.round(e.labMs()), id, R[D1] >>> 0, R[A0] >>> 0]);
  });
  lab.run = (ms) => { if (lab.stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') lab.stop = { why: r.why, pc: h(r.pc ?? 0), at: Math.round(e.labMs()) }; };
  lab.key = (k, ms = 1000) => { press(e, k); lab.run(120); release(e, k); lab.run(ms); };
  lab.keys = (ks, ms) => { for (const k of ks) lab.key(k, ms); };
  lab.shot = (name) => host.writePng(path.join(outDir, `${which}-${name}.png`), compose(e));
  lab.sh = (line) => {                                  // type one shell line, return its answer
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
  lab.cmd = () => lab.all.filter((x) => NAMES[x[1]]);
  lab.report = () => {                                  // the runner's records: every one but cmd_op, cmd_val, cmd_data; those counted
    const c = lab.cmd(), n = (id) => c.filter((x) => x[1] === id).length;
    return { records: c.filter((x) => ![3330, 3331, 3332].includes(x[1])).map((x) => `${x[0]} ms ${NAMES[x[1]]} ${h(x[2])} ${h(x[3])}`),
      cmd_op: n(3330), cmd_val: n(3331), cmd_data: n(3332), gui: lab.gui.slice(0, 6).map(h), stop: lab.stop, run_byte: e.r8(RUN) };
  };
  lab.toEnd = (limit = 400000) => {                     // until cmd_end, then until the RUN byte clears (flush, end signal)
    const t0 = e.labMs(), ended = () => lab.all.some((x) => x[1] === 3333);
    while (!lab.stop && !ended() && e.labMs() - t0 < limit) lab.run(1000);
    for (let i = 0; i < 20 && !lab.stop && ended() && e.r8(RUN); i++) lab.run(1000);
    lab.run(1000);
  };
  lab.off = () => { lab.key('POWER', 2500); return e.flashStateDoc(); };
  lab.files = () => Object.fromEntries(listFat(e.card.img).filter((f) => !f.path.endsWith('/')).map((f) => [f.path, f.size]));
  return lab;
}

const state = () => host.readState(stateFile);
const out = { case: which };
const full = () => cardImage(() => true).img();

// session 1, as on the camera: start, plug the cable (the PC sub-app, GUI state 0x6xxx), write the arm over the shell
// as the host does, read it back, pull the cable (the camera switches off and saves the settings)
function armSession(card, lines = ARM_LINES) {
  const s1 = boot(state(), card);
  s1.run(4000);
  s1.sh(':');
  let g = s1.gui.length;
  s1.sh('ui key skey 1024 0'); s1.run(3000);
  out.plug_gui = s1.gui.slice(g).map(h); g = s1.gui.length;
  out.arm = Object.fromEntries(lines.map((l) => [l, s1.sh(l)]));
  out.armed_value = s1.val(448);
  s1.sh('ui key skey 1024 1'); s1.run(4000);
  out.pull_gui = s1.gui.slice(g).map(h);
  out.session1 = s1.report();
  out.session1.writes = s1.w448;
  return { doc: s1.e.flashStateDoc(), card: s1.e.card.img };
}
// a later start with nothing pressed: the records, the row's values, then off
function plainSession(doc, card, ms, key) {
  const s = boot(doc, card);
  s.run(ms);
  const r = s.report();
  r.writes = s.w448.slice();
  s.sh(':');
  r.value = s.val(448);
  out[key] = r;
  return { doc: s.off(), card: s.e.card.img };
}

if (which === 'arm' || which === 'nofile' || which === 'badstamp') {
  let c;
  if (which === 'arm') c = full();
  else if (which === 'nofile') c = cardImage((f) => f !== 'EPM2CMD.BIN').img();
  else { const k = cardImage(() => true); const p = path.join(k.dir, 'EPM2CMD.BIN'), b = fs.readFileSync(p); b[20] ^= 1; fs.writeFileSync(p, b); c = k.img(); }
  const a = armSession(c);
  const s2 = boot(a.doc, a.card);                       // the start after the arm: no key
  s2.toEnd();
  out.session2 = s2.report();
  if (which === 'arm') out.ops = s2.cmd().filter((x) => x[1] === 3330).map((x) => [x[2], x[3]]);
  s2.sh(':');
  out.session2.value = s2.val(448);
  out.session2.files = s2.files();
  const lg = listFat(s2.e.card.img).find((f) => f.path === '/EPM2LOG.BIN');
  if (lg) fs.writeFileSync(path.join(outDir, 'EPM2LOG.BIN'), lg.data());
  s2.shot('after');
  plainSession(s2.off(), s2.e.card.img, 15000, 'session3');   // the next start: nothing may run
} else if (which === 'unset') {
  const s1 = boot(state(), full());
  s1.run(4000);
  const b = plainSession(s1.off(), s1.e.card.img, 20000, 'session2');
  const s3 = boot(b.doc, b.card);
  s3.run(20000);
  out.all = s3.all.map((x) => `${x[1]} ${h(x[2])} ${h(x[3])}`);   // every Debug Log record of a start, without its time
  out.times = s3.all.map((x) => x[0]);
  out.session3 = s3.report();
  out.session3.reads = s3.r448;
} else if (which === 'reset') {
  // the arm written while a menu shows, then Setup's Reset (Shooting Menu 1, Reset/Myset, Reset, Full, Yes)
  const s = boot(state(), full());
  s.run(4000); s.key('MENU'); s.sh(':');
  out.arm = Object.fromEntries(ARM_LINES.map((l) => [l, s.sh(l)]));
  s.keys(['RIGHT', 'OK', 'RIGHT', 'DOWN', 'RIGHT', 'RIGHT']); s.shot('1');
  for (const [i, k] of ['UP', 'OK', 'OK', 'UP', 'OK'].entries()) { s.key(k, 1500); s.shot(String(i + 2)); }
  s.run(3000);
  out.reset_calls = s.reset ?? 0; out.records = s.report().records; out.gui_last = h(s.gui.at(-1)); out.stop = s.stop;
  out.value = s.val(448); out.debug_log = s.val(447);
} else if (which === 'menu') {
  // the arm written while a menu shows: it waits. The row with the value 2, its picker, 125 s in the menu, then live view
  const s = boot(state(), full());
  s.run(4000);
  s.key('MENU');
  s.sh(':');
  out.arm = Object.fromEntries(ARM_LINES.map((l) => [l, s.sh(l)]));
  s.keys(ROW.slice(1));
  s.shot('row'); s.key('RIGHT'); s.shot('picker'); s.key('LEFT'); s.shot('row-after');
  s.run(125000);
  out.in_menu = s.report(); out.in_menu.value = s.val(448); out.in_menu.gui_last = h(s.gui.at(-1));
  for (let i = 0; i < 6 && (s.gui.at(-1) >> 8) !== 0x51; i++) s.key('MENU');
  s.toEnd();
  out.after_menu = s.report(); out.after_menu.value = s.val(448);
} else if (which === 'pull') {
  // power lost during the run (the flash as it is 500 ms after cmd_armrun, no power-off save): the next start
  const a = armSession(full());
  const s2 = boot(a.doc, a.card);
  for (let i = 0; i < 300 && !s2.stop && !s2.all.some((x) => x[1] === 3334); i++) s2.run(100);
  s2.run(500);
  out.session2 = s2.report();
  out.flash_log = s2.e.flashLog.slice(-8);
  plainSession(s2.e.flashStateDoc(), s2.e.card.img, 15000, 'session3');
} else if (which === 'useronly' || which === 'currentonly') {
  // one of the two values only: which one arms (no script file on the card, so a start by the arm ends with status 3)
  const a = armSession(cardImage((f) => f !== 'EPM2CMD.BIN').img(), [ARM_LINES[which === 'useronly' ? 0 : 1]]);
  const s2 = boot(a.doc, a.card);
  s2.run(25000);
  out.session2 = s2.report(); s2.sh(':'); out.session2.value = s2.val(448);
} else if (which === 'row') {
  const s = boot(state(), full());
  s.run(4000);
  s.keys([...ROW, 'RIGHT', 'DOWN', 'OK']);
  for (let i = 0; i < 6 && (s.gui.at(-1) >> 8) !== 0x51; i++) s.key('MENU');
  s.toEnd();
  out.session = s.report();
  out.ops = s.cmd().filter((x) => x[1] === 3330).map((x) => [x[2], x[3]]);
} else if (which === 'old0') {
  // runner-2's arm of 2026-12-08 (the current value 0, written in Storage), a pull, the next start
  const a = armSession(full(), ['app Set_CameraInfo 448 0']);
  plainSession(a.doc, a.card, 15000, 'session2');
} else if (which === 'texts') {
  // the row's texts in menu language N of the Setup Menu's grid (0 English, 7 Deutsch, 28 Russian, 33 Japanese): the
  // J list with the row, the row's help, the picker, and the row with the stored arm set
  const s = boot(state(), full()), k = Number(whichN), tag = `lang${k}`;
  s.run(4000);
  s.keys(['MENU', 'RIGHT', 'OK', ...Array(5).fill('DOWN'), 'RIGHT', 'DOWN', 'RIGHT', ...Array(k % 3).fill('RIGHT'), ...Array(Math.floor(k / 3)).fill('DOWN')]);
  s.shot(`${tag}-grid`); s.key('OK'); s.keys(['LEFT', 'UP', 'UP', 'RIGHT', ...D9, 'RIGHT', ...D6]);
  s.shot(`${tag}-list`); s.key('DOWN'); s.shot(`${tag}-row`); s.run(4000); s.shot(`${tag}-row-4s`);
  s.key('INFO'); s.shot(`${tag}-row-info`); s.key('RIGHT'); s.shot(`${tag}-picker`); s.run(4000); s.shot(`${tag}-picker-4s`); s.key('LEFT');
  s.sh(':'); for (const l of ARM_LINES) s.sh(l);
  s.keys(['UP', 'DOWN']); s.shot(`${tag}-armed-row`); s.key('RIGHT'); s.shot(`${tag}-armed-picker`); s.key('OK'); s.shot(`${tag}-after-ok`);
  out.after_ok = s.val(448); out.records = s.report().records; out.stop = s.stop; out.gui_last = h(s.gui.at(-1));
} else if (which === 'usb') {
  // USB Mode (setting 82): 255 Auto, 0 Storage. A plug in live view (`ui key skey 1024 0`), with info 4018 as the lab
  // has it (0) and forced to 1 (as the camera, where the selection screen shows)
  out.plug = {};
  for (const force of [false, true]) for (const v of [255, 0]) {
    const s = boot(state(), full(), force);
    s.run(4000); s.sh(':');
    const r = { set: [s.sh(`app Set_CameraUserInfo 82 ${v}`), s.sh(`app Set_CameraInfo 82 ${v}`)], value: s.val(82) };
    const g0 = s.gui.length;
    r.plug = s.sh('ui key skey 1024 0'); s.run(3000);
    r.gui = s.gui.slice(g0).map(h); r.pc_state = s.e.r32(0x605EFE80); r.stop = s.stop;
    s.shot(`plug-${v}-${force ? 'forced' : 'lab'}`);
    out.plug[`82=${v}, info 4018 ${force ? 'forced to 1' : 'as the lab (0)'}`] = r;
  }
  const s = boot(state(), full());                      // 82 = 0 through a power cycle: the start, the value
  s.run(4000); s.sh(':'); s.sh('app Set_CameraUserInfo 82 0'); s.sh('app Set_CameraInfo 82 0');
  const s2 = boot(s.off(), s.e.card.img);
  s2.run(9000); s2.sh(':');
  out.restart = { live_view: s2.gui.some((g) => (g >> 8) === 0x51), gui: s2.gui.slice(0, 6).map(h), value: s2.val(82), stop: s2.stop };
}
console.log(JSON.stringify(out, null, 1));
