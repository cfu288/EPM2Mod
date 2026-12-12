// pwrlab.mjs IMAGE STATE CASE: a clean power-off over the shell, in the boot lab (POWEROFF.md). One JSON object on
// stdout. Research code. Run with
//   OM_EMU_DIR=$PWD/emulator/om-emu OM_EMU_MODEL=E101 tools/node.sh node THIS IMAGE STATE.json CASE
// CASE: sh:L1;L2 (shell lines; cable-sh:... with the cable in) | button (the lab's ON/OFF button) | evstat:W1,W2 (`app evstat W1`, 0.12 s, `app evstat W2`: the button's two event words) | skey (`ui key skey 12 0`, 0.3 s, `ui key skey 12 1`) | pwroff (`pwr off`)
//       | cable (skey with the cable in: `ui key skey 1024 0` first) | cable-evstat:W1,W2 (evstat with the cable in)
// Each case: boot, set setting 22 to 1 in both stores, read its getmodeinfo row, do the power-off, run 6 s, count
// the column copy 0x7E706B75 and the flash writes, then boot again from the flash state and read row 22 again.
import path from 'node:path';

const OM = process.env.OM_EMU_DIR;
const imp = (p) => import(path.join(OM, 'emu', p));
const host = await imp('host/boot.mjs');
const { createE101 } = await imp('src/boot/e101.mjs');
const { press, release } = await imp('src/boot/e101keys.mjs');
const { R, PC, MDR, D0, D1 } = await imp('src/boot/bootlab.mjs');

const [bin, stateFile, which] = process.argv.slice(2);
const fw = host.readBin(bin, 'E101');
const h = (v) => '0x' + (v >>> 0).toString(16);

function boot(flashState) {
  const e = createE101({
    rom: fw.rom, blocks: fw.blocks, flashState, card: null,
    rtc: host.rtcSeconds('2026-12-12T12:00:00'), fast: false, cam: false, img: false, flashWrites: true, tilt: null,
  });
  const rx = [];
  e.hook(0x7E44B0DA, 'S-RXSTAT', () => e.ret(rx.length ? 1 : 0));
  e.hook(0x7E44B0BA, 'S-RXDATA', () => e.ret(rx.length ? rx.shift() : 0));
  e.hook(0x7E44E8D5, 'S-RXFAST', () => { if (rx.length) R[PC] = 0x7E44E8DE; });
  e.hook(0x7E9C1F9F, 'link', () => { R[D0] = 0; R[PC] = R[MDR]; });   // the USB link's connect: the lab has no USB
  const lab = { e, stop: null, hits: {} };
  const count = (a, n) => e.hook(a, n, () => { lab.hits[n] = lab.hits[n] ?? []; lab.hits[n].push(Math.round(e.labMs())); });
  count(0x7E706B75, 'column copy 0x7E706B75');
  count(0x7E451B69, 'flash write 0x7E451B69');
  lab.events = [];
  e.hook(0x7E880F0C, 'app-event', () => lab.events.push(`${Math.round(e.labMs())} ms ${h(R[D0])} ${h(R[D1])}`));
  lab.run = (ms) => { if (lab.stop) return; const r = e.run({ maxLabMs: ms, maxMs: 1200000 }); if (r.why !== 'labtime') lab.stop = { why: r.why, pc: h(r.pc ?? 0), at: Math.round(e.labMs()) }; };
  lab.sh = (line, ms = 4000) => {
    const c0 = e.console.length, t0 = e.labMs();
    for (const ch of line + '\r') rx.push(ch.charCodeAt(0));
    while (!lab.stop && e.labMs() - t0 < ms) {
      lab.run(100);
      const text = e.console.slice(c0), echo = text.indexOf(line);
      if (echo >= 0 && text.indexOf('USR> ', echo) >= 0) { lab.run(300); return text.slice(echo + line.length, text.indexOf('USR> ', echo)).trim(); }
    }
    return null;
  };
  lab.row = (id) => { const t = lab.sh('app tool getmodeinfo', 20000) ?? ''; const m = t.match(new RegExp(`@D${id},([-\\d,]+)`)); return m ? m[1] : null; };
  lab.gui = () => h(e.r16(0xBE4FD096));
  return lab;
}

const out = { case: which };
const s = boot(host.readState(stateFile));
s.run(4000); s.sh(':');
out.set = [s.sh('app Set_CameraUserInfo 22 1'), s.sh('app Set_CameraInfo 22 1')];
out.row22_before = s.row(22);
if (which.startsWith('cable')) { out.plug = s.sh('ui key skey 1024 0'); s.run(3000); out.gui_plugged = s.gui(); }
const t0 = Math.round(s.e.labMs()), f0 = s.e.flashWrites.length;
if (which === 'button') { press(s.e, 'POWER'); s.run(120); release(s.e, 'POWER'); }
else if (which === 'pwroff') out.answer = s.sh('pwr off', 3000);
else if (which.includes('sh:')) out.answer = which.split('sh:')[1].split(';').map((l) => { const a = s.sh(l, 5000); s.run(120); return a; });
else if (which.startsWith('evstat:') || which.startsWith('cable-evstat:')) out.answer = which.split(':')[1].split(',').map((w) => { const a = s.sh(`app evstat ${w}`); s.run(120); return a; });
else { out.press = s.sh('ui key skey 12 0'); s.run(300); out.release = s.sh('ui key skey 12 1'); }
s.run(6000);
out.after = { events: s.events.filter((x) => Number(x.split(' ')[0]) >= t0).slice(0, 30), hits: s.hits, flash_writes: s.e.flashWrites.length - f0, gui: s.gui(), stop: s.stop, from_ms: t0,
  shell: s.sh('pwr level', 2000) };
const s2 = boot(s.e.flashStateDoc());
s2.run(9000); s2.sh(':');
out.restart = { row22: s2.row(22), gui: s2.gui(), stop: s2.stop };
console.log(JSON.stringify(out, null, 1));
