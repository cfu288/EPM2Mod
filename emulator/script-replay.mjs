// script-replay.mjs CONFIG.json: run a compiled script (EPM2CMD.BIN) by the card runner itself in the om-emu boot lab, as the
// camera runs it, and record what each operation met. Driven by `epm2mod script check` (cli/src/epm2mod/scriptlab.py); a developer tool
// for the card runner, never part of a release.
//
// CONFIG: {bin, state, card (folder: EPM2CMD.BIN, EPM2LOOK.BIN, ...), out (folder), log_put (address), ids {cmd_op,
// cmd_end, cmd_start, gui_state}, run (address of the runner's RUN byte), arm [keys] (a walk, then MENU until live
// view), limit_ms (lab time for the run), setd0 [[addr, value]] (stand-ins, as lab.sh), state_out (power off and keep
// the state), cardout (the card's files after the run)}.
// Output (stdout, one JSON object): ops [{offset, code, state, screen (frame hash), png}] at each cmd_op (the screen
// before that operation runs, so the screen a key produced is the next operation's), end {status, offset, state,
// screen}, card {before, after} (path -> sha256), banks {before, after} (Myset banks, sha256), user {changed: [[id,
// before, after]]}, stop (a fault or a stop of the lab), restart {live_view, stop} (the camera switched off after the
// run and on again: the values the script stored must not stop the start).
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
const ids = cfg.ids;
// takeFake: the lab answers TAKE_FUNC command 0x2A as it answers 0x19 (live view's start, which it fakes): a key
// function started in movie mode sends 0x2A, and with no live view running nothing else answers it, so the GUI waits
// for ever (experiments/2026-12-09-myset-movie/NOTES.md; the stock firmware waits the same way in the lab)
function lab(flashState, card) {
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState, card, takeFake: [0x19, 0x2A],
    rtc: host.rtcSeconds('2026-12-08T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  });
  for (const [a, v] of cfg.setd0 ?? []) e.hook(a, 'setd0', () => { R[D0] = v; });
  const x = { e, gui: [], stop: null, on: {} };
  e.hook(cfg.log_put, 'log_put', () => {
    const id = R[D0] & 0xffff, a = R[D1] >>> 0, b = R[A0] >>> 0;
    if (id === ids.gui_state) x.gui.push(a & 0xffff);
    if (x.on[id]) x.on[id](a, b);
  });
  x.run = (ms) => { if (x.stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') x.stop = { why: r.why, pc: (r.pc ?? 0) >>> 0, at: Math.round(e.labMs()) }; };
  x.key = (k, ms) => { if (!KEYS[k]) throw new Error('unknown key ' + k); press(e, k); x.run(120); release(e, k); x.run(ms ?? cfg.key_ms ?? 1000); };
  return x;
}
const L = lab(cfg.state ? host.readState(cfg.state) : null, buildFat16(host.folderTree(cfg.card)).img), e = L.e;
fs.mkdirSync(cfg.out, { recursive: true });
const sha = (b) => crypto.createHash('sha256').update(b).digest('hex');
const frame = () => { const f = compose(e); return { f, h: sha(f.rgb).slice(0, 16) }; };
const tagPtr = (t) => (e.r32(0x603A0E38 + 8 * (t >> 4) + 4)) >>> 0;
const words = (t, n) => { const p = tagPtr(t); return Array.from({ length: n }, (_, i) => e.r32(p + 4 * i) >>> 0); };
const cardFiles = () => Object.fromEntries(listFat(e.card.img).filter((f) => !f.path.endsWith('/')).map((f) => [f.path, sha(f.data())]));
const snap = () => ({ card: cardFiles(), banks: sha(Buffer.from(new Uint32Array(words(0x85d4, 9 * 1402)).buffer)), user: words(0x8b54, 701) });

const ops = [];
let end = null, snap0 = null, started = false;
// the state before the first operation: at cmd_start (the store is up, nothing has run)
L.on[ids.cmd_start] = () => { started = true; if (!snap0) snap0 = snap(); };
L.on[ids.cmd_op] = (a, b) => {
  const fr = frame(), png = `op-${String(ops.length + 1).padStart(3, '0')}-${a & 0xffff}.png`;
  if (cfg.shots !== false) host.writePng(path.join(cfg.out, png), fr.f);
  ops.push({ at: Math.round(e.labMs()), offset: a & 0xffff, code: (a >>> 16) & 0xff, state: b & 0xffff, screen: fr.h, png });
};
L.on[ids.cmd_end] = (a, b) => {
  const fr = frame();
  host.writePng(path.join(cfg.out, 'end.png'), fr.f);
  end = { at: Math.round(e.labMs()), status: a & 0xff, offset: a >>> 16, state: b & 0xffff, screen: fr.h };
};
let shown = null;
if (ids.cmd_shown !== undefined) L.on[ids.cmd_shown] = (a, b) => {
  const fr = frame();
  host.writePng(path.join(cfg.out, 'shown.png'), fr.f);
  shown = { at: Math.round(e.labMs()), presses: a, state: b & 0xffff, screen: fr.h };
};
L.run(4000);
// cfg.arm: the walk that arms the run (the row), then MENU one press at a time until live view. A MENU pressed after
// live view shows reaches the run, which starts at live view
if ((cfg.arm ?? []).length) {
  for (const k of cfg.arm) L.key(k);
  L.run(500);
  host.writePng(path.join(cfg.out, 'armed.png'), compose(e));
  const g0 = L.gui.length, atLv = () => started || L.gui.slice(g0).some((g) => (g >> 8) === 0x51);
  for (let i = 0; i < 6 && !atLv(); i++) L.key('MENU');
}
const t0 = e.labMs();
while (!L.stop && !end && e.labMs() - t0 < (cfg.limit_ms ?? 300000)) L.run(1000);
// after cmd_end: the flush and the end signal (three half presses, or from runner-end on the walk to the Firmware
// screen and cmd_shown); the RUN byte clears when both are done
for (let i = 0; i < 40 && !L.stop && end && e.r8(cfg.run); i++) L.run(1000);
L.run(1000);
if (!snap0) snap0 = { card: {}, banks: '', user: [] };
const s1 = snap();
host.writePng(path.join(cfg.out, 'after.png'), compose(e));
const out = {
  ops, end, shown, stop: L.stop, run_byte: e.r8(cfg.run),
  card: { before: snap0.card, after: s1.card },
  banks: { before: snap0.banks, after: s1.banks },
  user: { changed: snap0.user.map((v, i) => [i, v, s1.user[i]]).filter(([, x, y]) => x !== y) },
  errors: e.errLog.slice(-20),
};
if (cfg.cardout) {
  fs.mkdirSync(cfg.cardout, { recursive: true });
  for (const f of listFat(e.card.img)) if (!f.path.endsWith('/')) fs.writeFileSync(path.join(cfg.cardout, f.path.slice(1).replace(/\//g, '_')), f.data());
}
// power off (the settings go to flash), then a start from that state: live view must show
if (!L.stop) {
  L.key('POWER', 2500);
  const doc = e.flashStateDoc();
  if (cfg.state_out) host.writeState(cfg.state_out, doc);
  const again = lab(doc, null);
  again.run(9000);
  out.restart = { live_view: again.gui.some((g) => (g >> 8) === 0x51), gui: again.gui.slice(0, 8), stop: again.stop };
}
console.log(JSON.stringify(out));
