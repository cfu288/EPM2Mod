// play.mjs OUTDIR STEP...: boot, then the scripted steps and screenshots: the om-emu fork's `bin/e101boot.mjs play`
// (emulator/om-emu/emu/bin/e101boot.mjs has the steps; forkcli.mjs the environment it takes from the earlier driver)
import { runFork } from './forkcli.mjs';
runFork('play', process.argv.slice(2));
