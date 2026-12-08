// replay.mjs CONFIG.json: run an EPM2CMD.TXT by the card runner itself in the om-emu boot lab, as the camera runs it,
// and record what each line met. Driven by gen/card-runner/script.py (check); a developer tool for the card runner,
// never part of a release.
//
// CONFIG: {bin, state, card (folder: EPM2CMD.TXT, EPM2LOOK.BIN, ...), out (folder), log_put (address), ids
// {cmd_line, cmd_done, cmd_end, cmd_start, gui_state}, last (address of the runner's last GUI state, u16), arm [keys]
// (empty: the auto start; else a walk, then MENU until live view), limit_ms (lab time for the run), setd0 [[addr,
// value]] (stand-ins, as lab.sh), state_out (power off and keep the state), cardout (the card's files after the run)}.
// Output (stdout, one JSON object): lines [{line, verdict, value, state, screen (frame hash), png}] at each cmd_line
// (the screen before that line runs, so the screen a key line produced is the next line's), gui [{state, previous}],
// end {counts, at}, card {before, after} (path -> sha256), banks {before, after} (Myset banks, sha256),
// user {changed: [[id, before, after]]}, stop (a fault or a stop of the lab), shots of the walks.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { KEYS, press, release } = await imp('src/boot/e101keys.mjs');
const { R, D0, D1, A0 } = await imp('src/boot/bootlab.mjs');
const { buildFat16, listFat } = await imp('src/boot/e101card.mjs');

const fw = host.readBin(cfg.bin, 'E101');
const e = createE101({
  rom: fw.rom, blocks: fw.blocks, flashState: cfg.state ? host.readState(cfg.state) : null,
  card: buildFat16(host.folderTree(cfg.card)).img,
  rtc: host.rtcSeconds('2026-12-08T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
});
fs.mkdirSync(cfg.out, { recursive: true });
const sha = (b) => crypto.createHash('sha256').update(b).digest('hex');
const frame = () => { const f = compose(e); return { f, h: sha(f.rgb).slice(0, 16) }; };
const tagPtr = (t) => (e.r32(0x603A0E38 + 8 * (t >> 4) + 4)) >>> 0;
const words = (t, n) => { const p = tagPtr(t); return Array.from({ length: n }, (_, i) => e.r32(p + 4 * i) >>> 0); };
const cardFiles = () => Object.fromEntries(listFat(e.card.img).filter((f) => !f.path.endsWith('/')).map((f) => [f.path, sha(f.data())]));
for (const [a, v] of cfg.setd0 ?? []) e.hook(a, 'setd0', () => { R[D0] = v; });

const ids = cfg.ids, lines = [], gui = [];
let end = null, shot = 0, snap0 = null;
const cmd = [];   // every runner record: [lab ms, id, arg0, arg1]
const snap = () => ({ card: cardFiles(), banks: sha(Buffer.from(new Uint32Array(words(0x85d4, 9 * 1402)).buffer)), user: words(0x8b54, 701) });
e.hook(cfg.log_put, 'log_put', () => {
  const id = R[D0] & 0xffff, a = R[D1] >>> 0, b = R[A0] >>> 0;
  if (id >= 3328 && id < 3344) cmd.push([Math.round(e.labMs()), id, a, b]);
  // the state before the first line: at cmd_start (the store is up, no line has run)
  if (id === ids.cmd_start && !snap0) snap0 = snap();
  if (id === ids.gui_state) gui.push({ at: Math.round(e.labMs()), state: a, previous: b, after_line: lines.length });
  if (id === ids.cmd_line) {
    const fr = frame(), png = `line-${String(++shot).padStart(2, '0')}-${a & 0xffff}.png`;
    host.writePng(path.join(cfg.out, png), fr.f);
    lines.push({ at: Math.round(e.labMs()), line: a & 0xffff, verdict: a >>> 16, value: b, state: e.r16(cfg.last), screen: fr.h, png });
  }
  if (id === ids.cmd_done && lines.length) lines[lines.length - 1].ret = b | 0;
  if (id === ids.cmd_end) {
    const fr = frame();
    host.writePng(path.join(cfg.out, 'end.png'), fr.f);
    end = { at: Math.round(e.labMs()), counts: a, log: b, state: e.r16(cfg.last), screen: fr.h };
  }
});
// GUILOG=regex: the GUI's own log names (a1 of 0x7ECE6333 / 0x7ECE631E) that match, with d0 and the lab time (stderr)
if (process.env.GUILOG) {
  const re = new RegExp(process.env.GUILOG), A1 = (await imp('src/boot/bootlab.mjs')).A1;
  for (const a of [0x7ECE6333, 0x7ECE631E]) e.hook(a, 'guilog', () => { const t = e.cstr(R[A1] >>> 0, 80); if (re.test(t)) console.error(Math.round(e.labMs()), t.trim(), R[D0] | 0); });
}
let stop = null;
const run = (ms) => { if (stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') stop = { why: r.why, pc: (r.pc ?? 0) >>> 0, at: e.labMs() }; };
const key = (k) => { if (!KEYS[k]) throw new Error('unknown key ' + k); press(e, k); run(120); release(e, k); run(cfg.key_ms ?? 1000); };
run(1500);
const walk = (name, keys) => { for (const k of keys) key(k); run(500); host.writePng(path.join(cfg.out, name + '.png'), compose(e)); };
// cfg.arm: the walk that arms the run (the row), then MENU one press at a time until live view; empty: no walk. A
// MENU pressed after live view shows reaches the run, which starts at live view
if ((cfg.arm ?? []).length) {
  run(2500);
  walk('armed', cfg.arm);
  const g0 = gui.length, atLv = () => lines.length || gui.slice(g0).some((g) => (g.state >> 8) === 0x51);
  for (let i = 0; i < 6 && !atLv(); i++) key('MENU');
}
const t0 = e.labMs();
while (!stop && !end && e.labMs() - t0 < (cfg.limit_ms ?? 300000)) run(1000);
run(4000);   // the flush after cmd_end
if (!snap0) snap0 = { card: {}, banks: '', user: [] };
const s1 = snap();
const out = {
  lines, gui, end, stop,
  cmd, card: { before: snap0.card, after: s1.card },
  banks: { before: snap0.banks, after: s1.banks },
  user: { changed: snap0.user.map((v, i) => [i, v, s1.user[i]]).filter(([, x, y]) => x !== y) },
  errors: e.errLog.slice(-20),
  api: e.apiLog.filter((x) => parseFloat(x) >= t0),
  events: e.evLog.filter(([t]) => t >= t0 - 100).map(([t, v]) => [Math.round(t), v]),
};
// cfg.state_out: power off (the settings and the menus' state go to flash) and keep the state for a later replay
if (cfg.state_out) { key('POWER'); run(2500); host.writeState(cfg.state_out, e.flashStateDoc()); }
if (cfg.cardout) {
  fs.mkdirSync(cfg.cardout, { recursive: true });
  for (const f of listFat(e.card.img)) if (!f.path.endsWith('/')) fs.writeFileSync(path.join(cfg.cardout, f.path.slice(1).replace(/\//g, '_')), f.data());
}
console.log(JSON.stringify(out));
