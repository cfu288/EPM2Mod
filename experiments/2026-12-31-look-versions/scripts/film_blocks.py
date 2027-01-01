"""A hash of what the firmware writes to the color hardware for each film simulation: equal hashes for two builds mean equal inputs.

    python film_blocks.py CHECKOUT BUILD.json        run once per build and compare the lines; the synthetic jobs of emulator/filmcheck.py"""
import hashlib, json, os, sys

root, build = sys.argv[1:]; os.chdir(root); sys.path.insert(0, "emulator")
import filmcheck as F, patchblock

layout = json.load(open("build/stock-films/layout.json")); _, image, _ = patchblock.patched_block0(json.load(open(build))["specs"])
films = sorted(e["code"] for e in layout["entries"]); total = hashlib.sha256()
for (job, code), blocks in sorted(F.block_sets(F.loaded(image, layout), films).items(), key=repr): total.update(repr((job, code, sorted((k, v if isinstance(v, str) else bytes(v).hex()) for k, v in blocks.items()))).encode())
print(total.hexdigest()[:16], len(films), "film simulations,", len(F.JOBS), "jobs", os.path.basename(build))
