"""stage.py NAME OUT [--looks EPM2LOOK.BIN]: stage every camera run of the release test for the build NAME (Disable
IBIS variant) into OUT. Research code.

For each script of RUNS it writes OUT/STEM/EPM2CMD.BIN (by `epm2mod script stage` of a copy whose `build` line names
NAME, so each one passes its emulator check first), OUT/lab/RUN (the card files of that check's lab run, which release_check.py compares with the camera's),
and OUT/host/ARM.txt: the committed host/ARM.txt with the build's label rows and the staged script's size. It runs each
arm file through the camera shell's guard (`epm2mod camera run --dry-run`), copies the other host/*.txt files and
writes OUT/SHA256SUMS. The committed files keep the bytes that ran on the camera (tools/camera_evidence.py), and a
new release build needs no edit of them.

    uv run python tools/release-test/stage.py myset-panel-14 build/release-test --looks EPM2LOOK.BIN
    uv run python tools/release-test/stage.py --selftest

After each run: `tools/release-test/check-run.sh NAME CAMERA OUT RUN`. Exit status: 0 staged, 1 a step failed,
2 wrong arguments.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
# (script, its arm file, the folder of its lab run under OUT/lab: release_check.py reads run1/ to run3/)
RUNS = (
    ("release-1", "arm-1", "run1"),
    ("release-2", "arm-2", "run2"),
    ("release-3", "arm-3", "run3"),
    ("regression-shipped", "arm-regression", "regression"),
    ("regression-lss", "arm-lss", "lss"),
    ("guide-shots", "arm-shots", "shots"),
)
LABEL_START = "expect 0000 \\| 45 00 50 00 4d 00 32 00  4d 00 6f 00 64 00"  # "EPM2Mod" in UTF-16LE
SIZE_LINE = re.compile(r"^expect  \d+ \[\^\\n\]\*EPM2CMD\\\.BIN$", re.M)
LABEL_ROW = re.compile(r"^expect 00[1-9a-f]0 \\\| ")


def label_lines(label):
    """Return the `expect` lines of the rawread rows after row 0000 for the label `label`.

    The memdump holds "EPM2Mod " then the label in UTF-16LE and a 0 character; row 0000 (EPM2Mod) is fixed, and its
    last two bytes (the space) are not compared.
    """
    data = label.encode("utf-16-le") + b"\0\0"
    lines = []
    for at in range(0, len(data), 16):
        row = ["%02x" % b for b in data[at : at + 16]]
        text = " ".join(row[:8]) + ("  " + " ".join(row[8:]) if len(row) > 8 else "")
        lines.append("expect %04x \\| %s" % (at + 16, text))
    return "\n".join(lines)


def arm(text, size, label):
    """Return an arm file with the label rows of `label` and the script size `size`; raise ValueError on a file
    without the size line or the label rows."""
    if len(SIZE_LINE.findall(text)) != 1:
        raise ValueError("no single `expect  SIZE [^\\n]*EPM2CMD\\.BIN` line")
    out = SIZE_LINE.sub("expect  %d [^\\\\n]*EPM2CMD\\\\.BIN" % size, text)
    lines = out.split("\n")
    if LABEL_START not in lines:
        raise ValueError("no label row 0000")
    at = lines.index(LABEL_START) + 1
    end = at
    while end < len(lines) and LABEL_ROW.match(lines[end]):
        end += 1
    if end == at:
        raise ValueError("no label rows after row 0000")
    return "\n".join(lines[:at] + [label_lines(label)] + lines[end:])


def for_build(text, name):
    """Return a script source with its `build` line naming the build `name` (the line does not change the bytes)."""
    lines = [x for x in text.split("\n") if not x.startswith("build ")]
    at = next(i for i, x in enumerate(lines) if x.startswith("test "))
    return "\n".join(lines[: at + 1] + ["build    " + name] + lines[at + 1 :])


def lab_folder(output):
    """Return the kept folder of the lab run that `epm2mod script stage` printed, or None."""
    m = re.search(r"^lab run: .* in (\S+)$", output, re.M)
    return m[1] if m else None


def selftest():
    """Check the label rows of myset-panel-14 and the rewrite of every committed arm file."""
    assert label_lines("2027.01.23") == (
        "expect 0010 \\| 32 00 30 00 32 00 37 00  2e 00 30 00 31 00 2e 00\n"
        "expect 0020 \\| 32 00 33 00 00 00"
    ), label_lines("2027.01.23")
    for _, name, _ in RUNS:
        with open(os.path.join(HERE, "host", name + ".txt")) as fh:
            text = fh.read()
        out = arm(text, 1070, "2027.01.10")
        assert "expect  1070 [^\\n]*EPM2CMD\\.BIN\n" in out, name
        assert "expect 0020 \\| 31 00 30 00 00 00\n" in out, name
        assert out.count("\n") == text.count("\n"), name
    src = "# a\ntest     t\nbuild    myset-panel-13\nstep x\n"
    assert for_build(src, "b-2") == "# a\ntest     t\nbuild    b-2\nstep x\n", for_build(src, "b-2")
    assert lab_folder("history run: 1 in /x\nlab run: 378 records, end 0, in /a/b c\n") is None
    assert lab_folder("lab run: 378 records of operations, end 0, 128 distinct screens, in /a/b\n") == "/a/b"
    print("stage selftest: ok")


def main(argv):
    """Stage every run; return the exit status."""
    if argv == ["--selftest"]:
        selftest()
        return 0
    looks = None
    if len(argv) == 4 and argv[2] == "--looks":
        looks, argv = os.path.abspath(argv[3]), argv[:2]
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    name, out = argv[0], os.path.abspath(argv[1])
    with open(os.path.join(ROOT, "data", "builds", name + ".json")) as fh:
        label = json.load(fh)["label"]
    os.makedirs(os.path.join(out, "host"), exist_ok=True)
    os.makedirs(os.path.join(out, "src"), exist_ok=True)
    for stem, arm_name, lab_name in RUNS:
        card = os.path.join(out, stem)
        source = os.path.join(out, "src", stem + ".src")  # the copy that names NAME, for `script read` too
        with open(os.path.join(HERE, stem + ".src")) as fh:
            text = for_build(fh.read(), name)
        with open(source, "w") as fh:
            fh.write(text)
        command = ["uv", "run", "epm2mod", "script", "stage", source, card,
                   "--build", name, "--disable-ibis"] + (["--looks", looks] if looks else [])
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        print(done.stdout, end="")
        kept = lab_folder(done.stdout)
        if done.returncode != 0 or kept is None:
            print(done.stderr + "stage.py: %s did not stage" % stem, file=sys.stderr)
            return 1
        lab = os.path.join(out, "lab", lab_name)
        shutil.rmtree(lab, ignore_errors=True)
        shutil.copytree(os.path.join(kept, "cardout"), lab)
        with open(os.path.join(HERE, "host", arm_name + ".txt")) as fh:
            text = arm(fh.read(), os.path.getsize(os.path.join(card, "EPM2CMD.BIN")), label)
        armed = os.path.join(out, "host", arm_name + ".txt")
        with open(armed, "w") as fh:
            fh.write(text)
        dry = subprocess.run(["uv", "run", "epm2mod", "camera", "run", armed, "--dry-run"], cwd=ROOT,
                             capture_output=True, text=True)
        if dry.returncode != 0:  # the camera shell's guard refuses a line
            print(dry.stdout + dry.stderr + "stage.py: %s.txt does not pass the guard" % arm_name, file=sys.stderr)
            return 1
    armed = {a + ".txt" for _, a, _ in RUNS}
    for f in sorted(os.listdir(os.path.join(HERE, "host"))):
        if f.endswith(".txt") and f not in armed:
            shutil.copy(os.path.join(HERE, "host", f), os.path.join(out, "host", f))
    sums = []
    for folder, _, files in sorted(os.walk(out)):
        if os.path.relpath(folder, out).split(os.sep)[0] == "lab":
            continue
        for f in sorted(files):
            if f != "SHA256SUMS" and not f.endswith(".log"):
                path = os.path.join(folder, f)
                with open(path, "rb") as fh:
                    sums.append("%s  %s" % (hashlib.sha256(fh.read()).hexdigest(), os.path.relpath(path, out)))
    with open(os.path.join(out, "SHA256SUMS"), "w") as fh:
        fh.write("\n".join(sums) + "\n")
    print("stage.py: staged %s (label %s) in %s" % (name, label, out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
