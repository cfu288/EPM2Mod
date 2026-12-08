// apiuse.mjs: which API functions behind the `sdk api` handlers does the camera's own code call, with no shell command?
// Boots the firmware in the boot lab, presses keys (live view, the menus, playback), and counts the hits of each
// address in TARGETS (a file of hex addresses: the functions the handlers reached through their vtable calls).
// Run through emulator/emu-run IMAGE apiuse.mjs TARGETS OUT.json
import fs from 'node:fs';
import { createBoot } from '../../../emulator/e101/boot.mjs';
import { press, release } from '../../../emulator/e101/keys.mjs';
import { R, PC, SP, PSW } from '../../../emulator/e101/machine.mjs';

const [file, out] = process.argv.slice(2);
const e = createBoot({ blocksDir: process.env.BLOCKS });
const hits = {};
let phase = 'boot';
for (const a of fs.readFileSync(file, 'utf8').split(/\s+/).filter(Boolean)) {
  e.hook(parseInt(a, 16), 'api', () => { (hits[a] ??= {})[phase] = ((hits[a] ?? {})[phase] ?? 0) + 1; });
}
R[PC] = 0x7E421020 | 0; R[SP] = 0x47001FFC | 0; R[PSW] = 0;
const run = (ms) => e.run({ maxLabMs: ms, maxMs: 600000 });
const key = (k) => { press(e, k); run(120); release(e, k); run(500); };
run(3000);
phase = 'liveview'; run(2000); key('INFO'); key('INFO'); key('S1');
phase = 'menu'; key('MENU'); for (const k of ['DOWN', 'DOWN', 'RIGHT', 'DOWN', 'OK', 'LEFT', 'LEFT', 'DOWN', 'DOWN', 'RIGHT', 'DOWN', 'LEFT', 'MENU', 'MENU']) key(k);
phase = 'play'; key('PLAY'); key('INFO'); key('RIGHT'); key('PLAY');
fs.writeFileSync(out, JSON.stringify(hits, null, 1));
console.log(Object.keys(hits).length, 'of the addresses were reached');
