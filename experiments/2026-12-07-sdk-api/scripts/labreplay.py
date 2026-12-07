"""Run an epm2usb.py script against the emulator's boot lab and write the transcript the camera run would give.

    uv run python experiments/2026-12-07-sdk-api/scripts/labreplay.py SCRIPT OUT.txt [NAME=VALUE ...]

The lab has no USB: the script's lines go to the shell console in one fresh boot (sdkrun.mjs), then their answers
are replayed through epm2usb.execute with the same guard as on the camera. Each answer is cut as the camera's
capture is: no echo of the line, no CR, at most 16,383 bytes (camera-1 transcript; append routine 0x7E42639A).
NAME=VALUE fills {NAME} before the boot (the lab answers are known: release0=00000000, cls=3334 on the test card).
Env as sdkapi.py (E101_STATE, E101_CARD, E101_RTC); the console wait per line is 8 s.
"""

import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "emulator"))
import emuenv  # noqa: E402
import epm2usb  # noqa: E402

CAPTURE = 16383


def main(script, out, *pairs):
    env = dict(p.split("=", 1) for p in pairs)
    steps = epm2usb.parse(open(script).read())
    lines = [re.sub(r"\{(\w+)\}", lambda m: env[m[1]], line) for _, line in epm2usb.lines_of(steps)]
    run_env = {**os.environ, "CMDMS": "8000", "CARDLS": "1"}
    folder = os.path.splitext(out)[0] + "-lab"
    p = subprocess.run(emuenv.tool_command(os.path.join(HERE, "sdkrun.mjs"), [folder, ":", *lines]),
                       env={**emuenv.tool_env("stock"), **run_env}, capture_output=True, text=True, check=True)
    answers, card = [], {}
    for raw in p.stdout.splitlines():
        o = json.loads(raw)
        if o.get("line") and o["line"] != ":":
            if not o["prompt"]:
                sys.exit(f"the lab shell did not answer {o['line']!r}")
            text = o["console"].replace("\r", "").removesuffix("USR> ").removeprefix(o["line"] + "\n")
            answers.append((o["line"], text[:CAPTURE]))
        card = o if "card" in o else card

    def shell(line):
        want, text = answers.pop(0)
        assert want == line, (want, line)
        return text

    said = [f"# {os.path.basename(script)} in the emulator's boot lab (labreplay.py), stock v1.6, P-mode state"]
    status = epm2usb.execute(steps, epm2usb.Guard(epm2usb.load_patterns()), shell, said.append)
    said += [f"# exit {status}", f"# lab card after the run: {card.get('card')}, sectors written {card.get('cardWrites')}"]
    with open(out, "w") as f:
        f.write("\n".join(said) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
