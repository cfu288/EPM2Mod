// probes.mjs BIN STATE PROBE [OUTDIR]: the emulator probes of the script format review's unknowns, on combined-2 (the
// text runner). Research code (experiments/2026-12-08-runner-2/NOTES.md section 2). One JSON object on stdout.
// PROBE: direct | olytast | badvalue | ramword | api
import fs from 'node:fs';
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { KEYS, press, release } = await imp('src/boot/e101keys.mjs');
const { R, D0, D1, A0, MDR } = await imp('src/boot/bootlab.mjs');
const { buildFat16, listFat } = await imp('src/boot/e101card.mjs');

const [bin, stateFile, probe, outDir = '/tmp/r2probe'] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const h = (v) => '0x' + (v >>> 0).toString(16);
const D9 = Array(9).fill('DOWN'), D6 = Array(6).fill('DOWN'), D5 = Array(5).fill('DOWN');
const ARM = ['MENU', 'RIGHT', 'OK', 'DOWN', 'DOWN', 'DOWN', 'RIGHT', ...D9, 'RIGHT', ...D6, 'DOWN', 'RIGHT', 'DOWN', 'OK'];
const PST = 0x7E4FD040;
fs.mkdirSync(outDir, { recursive: true });

function boot(flashState, script) {
  const dir = fs.mkdtempSync(path.join(outDir, 'card-'));
  if (script) fs.writeFileSync(path.join(dir, 'EPM2CMD.TXT'), script);
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState, card: buildFat16(host.folderTree(dir)).img,
    rtc: host.rtcSeconds('2026-12-08T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  });
  e.hook(0x7ECD1D9F, 'setd0', () => { R[D0] = 1; });   // the stand-in for start check 15
  const lab = { e, stop: null, log: [], gui: [] };
  const chain = new Map();
  lab.hook = (addr, fn) => { if (!chain.has(addr)) { chain.set(addr, []); e.hook(addr, 'p' + addr.toString(16), () => { for (const f of chain.get(addr)) f(); }); } chain.get(addr).push(fn); };
  lab.hook(0x7E4C9531, () => { const id = R[D0] & 0xffff; if (id === 5) lab.gui.push(R[D1] & 0xffff); if (id >= 3328 && id < 3344) lab.log.push([Math.round(e.labMs()), id, R[D1] >>> 0, R[A0] >>> 0]); });
  lab.run = (ms) => { if (lab.stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') lab.stop = { why: r.why, pc: h(r.pc ?? 0), at: Math.round(e.labMs()) }; };
  lab.key = (k, ms = 600) => { press(e, k); lab.run(120); release(e, k); lab.run(ms); };
  lab.keys = (ks, ms) => { for (const k of ks) lab.key(k, ms); };
  lab.shot = (name) => host.writePng(path.join(outDir, name + '.png'), compose(e));
  lab.arm = () => { lab.run(4000); lab.keys(ARM, 1000); for (let i = 0; i < 3; i++) lab.key('MENU', 1000); };
  lab.user = (id) => e.r32(((e.r32(0x603A0E38 + 8 * (0x8b54 >> 4) + 4)) >>> 0) + 4 * id);
  lab.files = () => Object.fromEntries(listFat(e.card.img).filter((f) => !f.path.endsWith('/')).map((f) => [f.path, f.size]));
  return lab;
}
const state = () => host.readState(stateFile);
const out = { probe };

if (probe === 'direct') {
  // which function each shell line calls, with its arguments (d0, d1)
  const lab = boot(state(), 'app Set_CameraInfo 111 100\napp Set_CameraUserInfo 111 100\napp Get_CameraInfo 111\napp Get_CameraUserInfo 111\napp evstat 2000089\nwait 1\napp evstat 2010089\nwait 1\napp evstat 2000089\napp evstat 2010089\nwait 1\n');
  const calls = [];
  let inRun = false;
  lab.hook(0x7E503CB7, () => { inRun = true; calls.push('shell ' + JSON.stringify(lab.e.cstr(R[A0] >>> 0, 60))); });
  for (const [a, n] of [[0x7E67F882, 'SetInfo'], [0x7E67FC78, 'SetUser'], [0x7E67F822, 'GetInfo'], [0x7E67FC52, 'GetUser'], [0x7E880EFF, 'post'], [0x7E880F0C, 'app_event']])
    lab.hook(a, () => { if (inRun) calls.push(`  ${n}(d0 ${h(R[D0])}, d1 ${h(R[D1])}) from ${h(R[MDR])}`); });
  lab.arm();
  for (let i = 0; i < 30 && !lab.log.some((x) => x[1] === 3332); i++) lab.run(1000);
  out.calls = calls.slice(0, 13); out.end = lab.log.filter((x) => x[1] === 3332); out.user111 = lab.user(111); out.gui = lab.gui.slice(-6).map(h);
  out.stop = lab.stop;
} else if (probe === 'olytast') {
  // the race of a flush inside a run: the task USRTEST_B is started again (OlyTaSt(0x91)) while the run holds it
  const lab = boot(state(), 'app Get_CameraInfo 111\nwait 20\napp Get_CameraInfo 111\n');
  const seen = { runner: [], rtask: [], sta: [] }, at = () => Math.round(lab.e.labMs()), hooked = new Set();
  let pending = null;
  lab.hook(0x7E9BA9B6, () => { seen.runner.push(at()); });
  lab.hook(0x7E9BA971, () => { seen.rtask.push(at()); });
  lab.hook(0x7E449541, () => {
    if ((R[D0] & 0xffff) !== 0x91) return;
    pending = { at: at(), run: lab.e.r8(PST + 85) };
    const back = R[MDR] >>> 0;
    if (!hooked.has(back)) { hooked.add(back); lab.hook(back, () => { if (pending) { seen.sta.push({ ...pending, ret: R[D0] | 0 }); pending = null; } }); }
  });
  lab.arm();
  for (let i = 0; i < 10 && !lab.log.some((x) => x[1] === 3331); i++) lab.run(500);   // the first line ran: the wait began
  out.wait_began = at();
  lab.e.wr(PST, new Uint8Array([0]));   // the busy byte as a flush inside the run would leave it for a moment
  lab.key('MENU', 1500); lab.key('MENU', 1500);   // a GUI state 0x57xx: log-menu's T_GUI starts the task
  out.menu_done = at(); out.busy_after_menu = lab.e.r8(PST);
  for (let i = 0; i < 40 && !lab.log.some((x) => x[1] === 3332); i++) lab.run(1000);
  lab.run(6000);
  out.after = seen; out.records = lab.log.map((x) => x.join(' ')); out.files = lab.files(); out.stop = lab.stop;
} else if (probe === 'badvalue') {
  // ISO BKT (216) = 0 in the stored bank and the current one, then off and on
  const lab = boot(state(), 'app Set_CameraUserInfo 447 1\napp Set_CameraInfo 447 1\n');
  for (const a of [0x7E67FC78, 0x7E67F882]) lab.hook(a, () => { if ((R[D0] & 0xffff) === 447 && armed) { R[D0] = 216; R[D1] = 0; } });
  let armed = false;
  lab.run(4000); out.before = lab.user(216);
  armed = true; lab.arm();
  for (let i = 0; i < 20 && !lab.log.some((x) => x[1] === 3332); i++) lab.run(1000);
  out.written = lab.user(216); out.stop_run = lab.stop; out.records = lab.log.map((x) => x.join(" "));
  lab.key('POWER', 3000);
  const st = lab.e.flashStateDoc();
  const lab2 = boot(st, null);
  lab2.run(8000);
  out.after_start = lab2.user(216); out.gui_after_start = lab2.gui.slice(0, 6).map(h); lab2.shot('badvalue-start');
  out.stop_start = lab2.stop;
  lab2.key('MENU', 1500); lab2.shot('badvalue-menu'); out.stop_menu = lab2.stop; lab2.key('MENU', 1500);
  out.gui_end = lab2.gui.slice(-3).map(h); out.errors = lab2.e.errLog.slice(-3);
} else if (probe === 'ramword') {
  // a RAM word that names the menu page and the row: snapshots at known cursor places
  const lab = boot(state(), null);
  lab.run(4000);
  const LO = 0x60280000, HI = 0x60700000;
  out.mem = {};
  const snap = (name) => { lab.shot('ram-' + name); out.mem[name] = Buffer.from(lab.e.rd(0x602BE480, 48)).toString('hex').replace(/(.{8})/g, '$1 '); return new Uint32Array(lab.e.rd(LO, HI - LO).slice().buffer); };
  lab.keys(['MENU', 'RIGHT', 'OK', 'RIGHT']);
  const a0 = snap('s1r0'); lab.key('DOWN'); const a1 = snap('s1r1'); lab.key('DOWN'); const a2 = snap('s1r2');
  lab.keys(['UP', 'UP']); const a0b = snap('s1r0b');
  lab.keys(['LEFT', 'DOWN', 'RIGHT']); const b0 = snap('s2r0'); lab.key('DOWN'); const b1 = snap('s2r1');
  lab.keys(['LEFT', 'DOWN', 'DOWN', 'RIGHT', 'DOWN', 'RIGHT']); const c0 = snap('custom-b-r0'); lab.key('DOWN'); const c1 = snap('custom-b-r1');
  lab.key('RIGHT'); snap('custom-b-dial-function'); lab.key('DOWN'); snap('custom-b-dial-function-r1'); lab.keys(['MENU', 'MENU', 'MENU', 'MENU']); snap('live-view'); lab.keys(['MENU', 'RIGHT', 'OK']); snap('menu-again');
  const rows = [], pages = [];
  for (let i = 0; i < a0.length; i++) {
    const a = LO + 4 * i;
    for (const sh of [0, 8, 16, 24]) {
      const f = (s) => (s[i] >>> sh) & 0xff;
      if (f(a1) === f(a0) + 1 && f(a2) === f(a0) + 2 && f(a0b) === f(a0)) rows.push(`${h(a + sh / 8)}: ${f(a0)} ${f(a1)} ${f(a2)} | ${f(b0)} ${f(b1)} | ${f(c0)} ${f(c1)}`);
    }
    if (a0[i] === a1[i] && a0[i] === a2[i] && a0[i] === a0b[i] && b0[i] === b1[i] && c0[i] === c1[i] && a0[i] !== b0[i] && a0[i] !== c0[i] && b0[i] !== c0[i]) pages.push(`${h(a)}: ${h(a0[i])} ${h(b0[i])} ${h(c0[i])}`);
  }
  out.rows = rows.slice(0, 60); out.nrows = rows.length; out.pages = pages.slice(0, 80); out.npages = pages.length; out.stop = lab.stop;
} else if (probe === 'api') {
  // do the menus' Reset and Format call the API methods that the `sdk api` handlers wrap?
  const M = { 0x7E9CA886: 'SettingController::resetSetting', 0x7E9CA7B7: 'resetFactorySetting', 0x7E9CA8FE: 'saveCustom', 0x7E9C9FD2: 'clearCustom' };
  const sdk = JSON.parse(fs.readFileSync(process.env.SDK_METHODS, 'utf8'));   // {name: address} of F07, F10, G01, l10, l11
  for (const [k, v] of Object.entries(sdk)) M[parseInt(v, 16)] = k;
  out.walks = {};
  const walks = {
    reset_basic: ['MENU', 'RIGHT', 'OK', 'RIGHT', 'DOWN', 'RIGHT', 'OK', 'UP', 'OK'],
    myset1_set: ['MENU', 'RIGHT', 'OK', 'RIGHT', 'DOWN', 'RIGHT', 'DOWN', 'RIGHT', 'OK', 'UP', 'OK'],
    format: ['MENU', 'RIGHT', 'OK', 'RIGHT', 'RIGHT', 'DOWN', 'OK', 'UP', 'OK'],
    pixel_mapping: ['MENU', 'RIGHT', 'OK', 'DOWN', 'DOWN', 'DOWN', 'RIGHT', ...D9, 'RIGHT', 'RIGHT', 'OK'],
  };
  for (const [name, keys] of Object.entries(walks)) {
    const lab = boot(state(), 'app Get_CameraInfo 111\n');
    const hits = [];
    for (const a of Object.keys(M)) lab.hook(Number(a), () => { if (hits.length < 12) hits.push(`${M[a]} (d0 ${h(R[D0])}, d1 ${h(R[D1])}) from ${h(R[MDR])} after key ${lab.n}`); });
    lab.run(4000); lab.n = 0;
    const files0 = lab.files();
    for (const k of keys) { lab.n++; lab.key(k, 900); lab.shot(`api-${name}-${String(lab.n).padStart(2, '0')}-${k}`); }
    lab.run(5000); lab.shot(`api-${name}-end`);
    out.walks[name] = { hits, stop: lab.stop, files_before: files0, files_after: lab.files(), gui: lab.gui.slice(-4).map(h) };
  }
} else throw new Error('unknown probe ' + probe);
console.log(JSON.stringify(out, null, 1));
