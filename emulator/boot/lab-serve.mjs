// lab-serve.mjs: the boot lab as a JSON-lines server, for a check that decides its next key from what the camera shows
// (cli/tests/featurelab.py drives it). One request {op, ...} on stdin gives one answer {ok} or {error} on stdout; `ops`
// below lists the requests.
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';

const imp = (p) => import(path.join(process.env.OM_EMU_DIR, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { compose } = await imp('src/boot/e101screen.mjs');
const { press, release } = await imp('src/boot/e101keys.mjs');
const { R, PC, SP, PSW, MDR, D0, D1, A0, A1, A3 } = await imp('src/boot/bootlab.mjs');
const { buildFat16, listFat } = await imp('src/boot/e101card.mjs');

// Stock addresses (experiments/2026-11-08-feature-map/sections/07-gui-menus-settings.md and 14e-gui-methods.md).
const TAGS = 0x603A0E38;       // the settings store's index: {u16 tag, u16 count, u32 data} by tag >> 4
const IDS = 0x7E7C95B4, IDS2 = 0x7E7CA0A8;   // {u16 tag, u16 index} of the info ids 0-700 and 1000-1034
const STORED = 0x8B54, WORK = 0x8B64, MYSETS = 0x85D4, DIAL = 0x9954, PLANE = 701;   // tags; ids in one plane
const GUI_STATE = 0x7ECDF6E4, MODEL = 0x602B5EB8, MODEL_SET = 0x7ECEF667, TEXTS = 0xBFF3D000;
const SLEEP = 0x7E449605;     // OlyTaDl(d0 = ms), which a task calls to sleep
// the USB cable: the link's connect, the app queue's next event, the event "connected", the PC sub-app and its callback, and
// the words by which gen/usb-tools/usb.s knows a session (gen/playback-cable/lab.mjs has the same)
const USB_LINK = 0x7E9C1F9F, APP_EVENT = 0x7ECD0E96, CONNECTED = 0x3000049, PC_APP = 0x605EFEB0, LINK_CB = 0x7ECE0A5F;
const LIVE_ON = 0xBF0EB7F4, WRITES_OFF = 0xBF0EB7FC, PAD = 0x00012100;
const TOUCH_PANEL = 0x602B5EB4, UP_SLOT = 0x7EDB2AC0, TOUCH_SLOT = 0x7EDB3239;
// the data-model blocks that hold what a menu page shows: 15 a tab's or Custom Menu page's rows, 36 a list of rows,
// 57 the values that open beside a row, 38 the picker with one value at a time
const PAGES = new Set([15, 36, 38, 57]);

let e = null, events = [], page = 0, gui = 0, armed = null, typed = [], replies = [], shellOpen = false, drawn = 0, took = 0;
const opened = new Map();  // page block -> when the GUI last filled it (ms)
// the last firmware file of this process, read: most starts are of the same file
let firmware = { key: '' };
function readFirmware(bin) {
  const { mtimeMs, size } = fs.statSync(bin), key = `${bin} ${mtimeMs} ${size}`;
  if (firmware.key !== key) firmware = { key, fw: host.readBin(bin, 'E101') };
  return firmware.fw;
}
const u16 = (a) => { const b = e.rd(a, 2); return b[0] | (b[1] << 8); };
const le = (v, n) => Array.from({ length: n }, (_, i) => (v >>> (8 * i)) & 255);
const data = (tag) => e.r32(TAGS + 8 * (tag >> 4) + 4) >>> 0;
const size = (tag) => (tag & 4 ? 4 : tag & 2 ? 2 : 1);
function place(id) {
  const at = id <= 700 ? IDS + 4 * id : id >= 1000 && id <= 1034 ? IDS2 + 4 * (id - 1000) : 0;
  const tag = at && u16(at);
  if (!tag || u16(TAGS + 8 * (tag >> 4)) !== tag || !data(tag)) return null;
  return { at: data(tag) + u16(at + 2) * size(tag), size: size(tag), signed: !!(tag & 8) };
}
function read({ at, size: n, signed }) {
  const v = [...e.rd(at, n)].reduceRight((t, b) => t * 256 + b, 0);
  return signed && v >= 2 ** (8 * n - 1) ? v - 2 ** (8 * n) : v;
}
const ALL = [...Array(PLANE).keys(), ...Array.from({ length: 35 }, (_, i) => 1000 + i)];
const planes = (id) => (id < PLANE ? [data(STORED) + 4 * id, data(WORK) + 4 * id, data(WORK) + 4 * (PLANE + id)] : []);
const runFor = (ms) => {
  const r = e.run({ maxLabMs: ms, maxMs: 1200000 });
  if (r.why !== 'labtime') throw new Error(`the lab stopped: ${r.why} at 0x${((r.pc ?? 0) >>> 0).toString(16)}, ${Math.round(e.labMs())} ms`);
};

// run, and give each reply of a slow lens at its time, from an interrupt
const run = (ms) => {
  const end = e.labMs() + ms;
  for (; replies.length && replies[0].at < end; replies.shift()) {
    runFor(Math.max(0, replies[0].at - e.labMs()));
    e.post(...replies[0].call);
  }
  runFor(Math.max(0, end - e.labMs()));
};

// run until the GUI is up and has done nothing for `quiet` ms, at most `ms`: no event taken by its loop (e.evLog), no
// change of its state or of a page. `opens`: page blocks of which the GUI must also have filled one since the call
const settle = (ms, quiet, opens = [], since = e.labMs()) => {
  const from = e.labMs();
  const last = () => Math.max(from, drawn, e.evLog.length ? e.evLog.at(-1)[0] : 0);
  const open = () => !opens.length || opens.some((b) => opened.get(b) >= since);
  while (e.labMs() - from < ms && !(gui && open() && e.labMs() - last() >= quiet)) run(10);
  if (e.evLog.length >= 20000) throw new Error('the log of the GUI events is full, so a wait for the GUI sees none');
};

// a hook at `at`: each task that gets there first sleeps `ms`, as if the code there called OlyTaDl. The task's registers
// and the word at its stack pointer, which the call overwrites, go back before it goes on. A second call changes only the
// time: a task that sleeps then still gets its registers back
const slow = new Map();   // an address -> its time
function slowed(at, ms) {
  const first = !slow.has(at);
  slow.set(at, ms);
  if (!first) return;
  const asleep = new Map();   // a task's stack pointer -> its registers and the word there
  e.hook(at, 'slowed', () => {
    const sp = R[SP] >>> 0, was = asleep.get(sp), ms = slow.get(at);
    if (!was) {
      if (!ms) return;
      asleep.set(sp, { regs: R.slice(), word: e.r32(sp) });
      e.wr(sp, le(at, 4)); e.wr(sp - 4, le(R[2], 4));
      R[SP] = sp - 8; R[MDR] = at | 0; R[D0] = ms; R[PC] = SLEEP | 0;
      return;
    }
    R.set(was.regs); e.wr(sp, le(was.word, 4)); asleep.delete(sp);
  });
}

const ops = {
  // forget what the last camera of this process left: the next `boot` is then as the first one of a new process, because
  // om-emu's createMachine() replaces the whole machine (src/core/mem.mjs)
  fresh() { events = []; page = 0; gui = 0; armed = null; },
  // start: bin; state (a file, or null for an empty settings store); card (a folder, or null for no card); rtc (null: the
  // clock is not set); noPictures: playback's picture commands are answered done and draw nothing, because the lab has no
  // JPEG codec (experiments/2026-11-19-light-box/scripts/lbprobe.mjs); tilt: the accelerometer reading [x, y, z], 16384 = 1 g
  boot({ bin, state = null, card = null, rtc = '2026-12-08T12:00:00', noPictures = false, tilt = null }) {
    const fw = readFirmware(bin);
    e = createE101({
      rom: fw.rom, blocks: fw.blocks, flashState: state ? host.readState(state) : null,
      card: card ? buildFat16(host.folderTree(card)).img : null, takeFake: [0x19, 0x2A],
      apiFake: noPictures ? Array.from({ length: 64 }, (_, i) => `80:${i.toString(16)}`) : ['80:5', '80:1'],
      rtc: rtc ? host.rtcSeconds(rtc) : null, fast: false, cam: false, img: false, flashWrites: true, tilt,
    });
    // an old error word in a card command's record would show the card warning 0x3002, which a card that answers has not
    const command = e.sdCmd;
    if (command) e.sdCmd = (c) => { if (e.r16(c + 14) === 3) e.w32(c + 48, 0); return command(c); };
    // start check 15 of a button's function wants a switch the lab does not have (experiments/2026-12-04-myset-latch)
    e.hook(0x7ECD1D9F, 'check15', () => { R[D0] = 1; });
    // the debug console's input comes from `typed` (experiments/2026-12-07-sdk-api/scripts/sdkrun.mjs)
    typed = []; replies = []; shellOpen = false; gui = 0; drawn = 0; opened.clear(); slow.clear();
    e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(typed.length ? 1 : 0));
    e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(typed.length ? typed.shift() : 0));
    e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (typed.length) R[PC] = 0x7E44E8DE; });
    e.hook(GUI_STATE, 'gui', () => { gui = R[D0] & 0xffff; drawn = e.labMs(); });
    e.hook(MODEL_SET, 'model', () => { const b = R[D0] & 0xffff; if (PAGES.has(b)) page = b; drawn = e.labMs(); opened.set(b, drawn); });
    e.hook(UP_SLOT, 'touch', () => { if (armed !== null) { R[A1] = armed; R[PC] = TOUCH_SLOT; armed = null; } });
  },
  run({ ms }) { run(ms); },
  settle({ ms, quiet }) { settle(ms, quiet); },
  key({ name, hold = 120, after = 400, quiet = 0, opens = [] }) {
    const from = e.labMs();
    press(e, name); run(hold); release(e, name);
    if (quiet) settle(after, quiet, opens, from); else run(after);
  },
  down({ name }) { press(e, name); }, up({ name }) { release(e, name); },
  // a press on the mode screen at x, y of the place with this code (touch-probe.mjs)
  touch({ code, x, y }) {
    const p = e.r32(TOUCH_PANEL) >>> 0;
    if (!p) throw new Error('the touch panel object is not made');
    e.wr(p + 26, [...le(x, 2), ...le(y, 2)]); armed = code;
    ops.key({ name: 'UP' });
    if (armed !== null) throw new Error('the press did not reach the mode screen');
  },
  // every setting as `app tool getmodeinfo` prints it: {id: [current, stored, bank 0, bank 1]}; 1000 and up: [current]
  table() { return Object.fromEntries(ALL.filter(place).map((id) => [id, [read(place(id)), ...planes(id).map((a) => e.r32(a) | 0)]])); },
  // write such a table and the mode dial's state; `state` then keeps it for the next start. A saved Myset (1000-1003)
  // gets the table's own settings: no table holds a Myset's
  load({ table, dial = null }) {
    for (const [key, row] of Object.entries(table)) {
      const p = place(Number(key));
      if (!p) continue;
      e.wr(p.at, le(row[0], p.size));
      planes(Number(key)).forEach((a, i) => { if (i + 1 < row.length) e.wr(a, le(row[i + 1], 4)); });
    }
    const n = 4 * 2 * PLANE, work = e.rd(data(WORK), n).slice();
    for (let i = 0; i < 8; i++) if (read(place(1000 + i))) e.wr(data(MYSETS) + n * (i + 1), work);
    if (dial !== null) e.wr(data(DIAL), le(dial, size(DIAL)));
  },
  // save Myset n as Reset/Myset does, without its menu: the settings now with `values` over them, and its two flags
  myset({ n, values }) {
    const size = 4 * 2 * PLANE, work = e.rd(data(WORK), size).slice(), view = new DataView(work.buffer, work.byteOffset, size);
    for (const [key, v] of Object.entries(values)) view.setInt32(4 * Number(key), v, true);
    // what the menu's save leaves at 0: 57 in both copies, 109 in the second (compared word by word with a menu save, 2026-12-25)
    view.setInt32(4 * 57, 0, true);
    for (const bank of [n, n + 4]) { if (bank > 4) view.setInt32(4 * 109, 0, true); e.wr(data(MYSETS) + size * bank, work); e.wr(place(999 + bank).at, [1]); }
  },
  // write settings as a cable `set` does: the current and the stored value
  put({ values }) {
    for (const [key, v] of Object.entries(values)) { const p = place(Number(key)); e.wr(p.at, le(v, p.size)); planes(Number(key)).slice(0, 1).forEach((a) => e.wr(a, le(v, 4))); }
  },
  // send one line to the shell and answer its text, as the cable does
  shell({ line, most = 8000 }) {
    if (!shellOpen) { typed.push(58, 13); run(500); shellOpen = true; }
    const from = e.console.length, start = e.labMs();
    for (const c of line + '\r') typed.push(c.charCodeAt(0));
    while (e.labMs() - start < most) {
      run(20);
      const text = e.console.slice(from), at = text.indexOf(line), end = at < 0 ? -1 : text.indexOf('USR> ', at + line.length);
      if (end >= 0) return text.slice(at + line.length, end).replace(/\r/g, '').replace(/^\n/, '');
    }
    throw new Error(`no prompt after ${line}`);
  },
  // plug the USB cable in, with a computer that opens live view in MTP (USB Mode, setting 82, is 4)
  cable() {
    let inject = null;
    e.hook(USB_LINK, 'link', () => { R[D0] = 0; R[PC] = R[MDR]; });
    e.hook(APP_EVENT, 'connected', () => { if (inject !== null) { e.w32(R[A3] >>> 0, inject); inject = null; } });
    ops.shell({ line: 'ui key skey 1024 0' }); run(2500);
    inject = CONNECTED;
    ops.key({ name: 'UP', after: 1500 });
    e.w32(LIVE_ON, 1); e.w32(WRITES_OFF, 0);
    const at = PAD, w = (v) => le(v, 4);
    e.wr(at, [0xF8, 0xFE, 0xFC, 0x80, 2, 0x85, 50, 0x95, 1, 0xFC, 0xDC, ...w(e.r32(PC_APP)), 0xDD, ...w(LINK_CB - (at + 15)), 0xA0, 32, 0xF8, 0xFE, 4, 0xF0, 0xFC]);
    e.post(at, 0, 0); run(3000);
  },
  // the start state of a battery pull now: what the flash holds, without the power-off save (`off`) of the RAM's settings
  flash({ file }) { host.writeState(file, { ...e.flashStateDoc(), ram: null }); },
  state({ file }) { host.writeState(file, e.flashStateDoc()); },
  off({ file }) { ops.key({ name: 'POWER', after: 2500, quiet: 500 }); ops.state({ file }); },
  get({ id }) { return read(place(id)); },
  dial() { return read({ at: data(DIAL), size: size(DIAL), signed: false }); },
  tag({ tag }) { return read({ at: data(tag), size: size(tag), signed: false }); },
  // run a piece of firmware code from `at` to `to` on the stopped camera, interrupts off, with these registers (0-3 d0-d3,
  // 4-7 a0-a3) and the words of `stack` (offset -> value) on a scratch stack; answers the eight registers at `to`. The
  // camera's own registers come back; what the code writes to RAM stays. `stubs` (address -> [d0, a0]) answers calls that
  // need a lens or the light meter; `insns` then tells how many instructions it took, and `most` limits them
  piece({ at, to, regs = {}, stack = {}, stubs = {}, most = 2000000 }) {
    const kept = R.slice(), sp = 0x00018000;
    R[PC] = at; R[SP] = sp; R[PSW] &= ~0x0800;
    for (const [r, v] of Object.entries(regs)) R[Number(r)] = v;
    e.wr(sp - 256, new Uint8Array(512));
    for (const [o, v] of Object.entries(stack)) e.wr(sp + Number(o), le(v, 4));
    for (const [a, [d0, a0]] of Object.entries(stubs)) e.hook(Number(a), 'stub', () => e.ret(d0, a0));
    e.hook(to, 'piece-end', () => 'stop');
    const t0 = e.labMs(), r = e.run({ maxInsns: most }), out = [...R.slice(0, 8)].map((v) => v >>> 0);
    for (const a of [to, ...Object.keys(stubs)]) e.unhook(Number(a));
    R.set(kept);
    took = Math.round((e.labMs() - t0) * 1e6 / e.nsPerInsn);   // the lab's time comes from the instructions
    if (r.why !== 'hook:piece-end') throw new Error(`the piece at 0x${at.toString(16)} did not end: ${r.why}`);
    return out;
  },
  insns() { return took; },
  // stand-ins for the image engine, so that playback opens a RAW and RAW Data Edit saves JPEGs, with empty pictures
  // (emulator/boot/artbkt.mjs)
  engine() {
    for (let b = 0x99000000; b < 0x9B000000; b += 0x100000) { try { e.block(b, 'plain'); } catch { /* a device block */ } }
    e.hook(0x7E947D61, 'cic', () => { R[D0] = 0; R[PC] = 0x7E947D68 | 0; });
    e.hook(0x7E575651, 'statistics', () => e.ret(0));
  },
  // a lens that goes where Preset MF sends it: the lens state, the focal length (mm) and the focus distance reached; ask:
  // each place that has just asked the firmware for the lens; late: how long the lens moves before its reply (ms).
  // Without a lens the firmware calls `reply` inside the request; a late reply is that call, made later
  lens({ ask, reply, focal, late = 0 }) {
    e.wr(0x604F67DC, le(focal, 2));
    for (const at of [ask].flat()) e.hook(at, 'lens', () => { R[A0] = 0x604F657C; e.wr(0x604F67DC, le(focal, 2)); });
    const asked = new Set();   // requests whose reply is still to come
    e.hook(reply, 'reply', () => {
      const request = R[A0];
      if (late && !asked.delete(request)) {
        asked.add(request);
        replies.push({ at: e.labMs() + late, call: [reply, request, R[D0] & 0xffff] });
        e.ret(0);
      } else e.wr(0x604F6588, e.rd(0xBE4FD0B0, 4).slice());
    });
  },
  // the firmware is slower: the task that gets to `at` sleeps `ms` there, and the other tasks go on
  slow({ at, ms }) { slowed(at, ms); },
  peek({ at, n }) { return [...e.rd(at, n)]; },
  poke({ at, bytes }) { e.wr(at, bytes); },
  gui() { return gui; },
  // the page the menu shows: [block, its bytes]; block 99 is the mode screen's place
  page() { return [page, ops.block({ n: page })]; },
  block({ n }) { const t = e.r32((e.r32(MODEL) >>> 0) + 8) >>> 0; return n ? [...e.rd(e.r32(t + 16 * n + 8) >>> 0, e.r32(t + 16 * n + 12))] : []; },
  // the loaded language's texts by id
  texts() {
    const table = e.r32(TEXTS) >>> 0, out = [];
    for (let id = 0; id < 1970; id++) {
      const at = e.r32(table + 4 * id) >>> 0; let t = '';
      for (let i = 0; i < 200; i++) { const c = u16(at + 2 * i); if (!c) break; t += String.fromCharCode(c); }
      out.push(t);
    }
    return out;
  },
  // report each time the firmware reaches an address: [name, d0, d1, a0, a1]; set {register index: value} there
  // each time, and write {address: bytes} the first time. A second watch at the address replaces the first
  watch({ at, name, set = null, write = null }) {
    e.hook(at, name, () => { events.push([name, R[D0] >>> 0, R[D1] >>> 0, R[A0] >>> 0, R[A1] >>> 0]); for (const [r, v] of Object.entries(set ?? {})) R[Number(r)] = v; for (const [to, bytes] of Object.entries(write ?? {})) e.wr(Number(to), bytes); write = null; });
  },
  events() { const x = events; events = []; return x; },
  shot({ file }) { host.writePng(file, compose(e)); },
  files() { return listFat(e.card.img).filter((f) => !f.path.endsWith('/')).map((f) => f.path); },
  file({ path: p }) { return Buffer.from(listFat(e.card.img).find((f) => f.path === p).data().subarray(0, 65536)).toString('base64'); },
};
for await (const line of readline.createInterface({ input: process.stdin })) {
  const { op, ...args } = JSON.parse(line);
  let out;
  try { out = { ok: ops[op](args) ?? null }; } catch (error) { out = { error: String(error.message ?? error) }; }
  process.stdout.write(JSON.stringify(out) + '\n');
}
