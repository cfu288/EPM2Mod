"""Tests of the shell inventory (data/cam/shell-commands.tsv) and the status of each command (data/cam/shell-status.tsv).

Run: uv run python -m unittest cli/tests/test_shell_inventory.py

A command of the firmware that the inventory lacks fails here: the 54 families of the dispatcher's table are read from
the stock firmware, and with the emulator each family's sub-words are found again by the strcmp oracle of
gen/shell-inventory/probe.mjs. A command of the inventory without a status fails too.
"""

import csv
import json
import os
import struct
import subprocess
import sys
import unittest

import support

ROOT = support.ROOT
sys.path.insert(0, str(ROOT / "emulator"))
import emuenv  # noqa: E402

INVENTORY = ROOT / "data" / "cam" / "shell-commands.tsv"
STATUS = ROOT / "data" / "cam" / "shell-status.tsv"
STATUSES = {"allowed", "never-send", "not-yet-tested"}
FAMILIES, COUNT = (
    0x7E7332B4,
    54,
)  # U_SHELL's {name, handler} table, read by the dispatcher 0x7E503C7E
BASE = 0x7E421020


def rows(path):
    with open(path, newline="") as fh:
        return list(
            csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE, escapechar="\\")
        )


class TestStatus(unittest.TestCase):
    def test_every_command_has_one_status(self):
        commands = [r["command"] for r in rows(INVENTORY)]
        status = rows(STATUS)
        named = [r["command"] for r in status]
        self.assertEqual(len(named), len(set(named)), "a command has two status rows")
        self.assertEqual(
            sorted(set(commands) - set(named)),
            [],
            "commands without a status in shell-status.tsv",
        )
        self.assertEqual(
            sorted(set(named) - set(commands)),
            [],
            "status rows for commands the inventory lacks",
        )
        for r in status:
            self.assertIn(r["status"], STATUSES, r["command"])
            self.assertTrue(r["reason"].strip(), f"{r['command']}: no reason")

    def test_allowed_means_the_guard_sends_it(self):
        allow = {r["command"]: r["allow"] for r in rows(INVENTORY)}
        for r in rows(STATUS):
            sends = allow[r["command"]] == "yes"
            self.assertEqual(
                r["status"] == "allowed",
                sends,
                f"{r['command']}: status {r['status']}, allow.json {allow[r['command']]}",
            )


class TestSearch(unittest.TestCase):
    def test_search_finds_the_rtc_alarm(self):
        code, out, _ = support.run_cli(
            "camera", "commands", "--search", "rtc", "setalrm_s"
        )
        self.assertEqual(code, 0)
        self.assertIn("per rtc setalrm_s", out)

    def test_no_match_exits_1(self):
        self.assertEqual(
            support.run_cli("camera", "commands", "--search", "no-such-word-zz")[0], 1
        )


STOCK = os.path.exists(emuenv.STOCK_BIN)


@support.needs(STOCK, support.STOCK_NEEDED)
class TestFirmware(unittest.TestCase):
    def test_every_family_is_listed(self):
        d = emuenv.blocks("stock")
        with open(os.path.join(d, "manifest.json")) as fh:
            man = json.load(fh)
        f = next(
            b["file"]
            for b in man["blocks"]
            if struct.unpack_from("<H", bytes.fromhex(b["header"]), 20)[0] == 0x0100
        )
        with open(os.path.join(d, f), "rb") as fh:
            blk = fh.read()
        names = []
        for i in range(COUNT):
            s = struct.unpack_from("<I", blk, FAMILIES - BASE + 8 * i)[0] - BASE
            names.append(blk[s : blk.index(b"\0", s)].decode())
        listed = {r["command"] for r in rows(INVENTORY)}
        self.assertEqual([n for n in names if n not in listed], [])

    @unittest.skipUnless(
        os.path.exists(os.path.join(emuenv.om_emu_dir(), "emu", "bin", "boot.mjs")),
        "needs the emulator (uv run epm2mod repo init)",
    )
    def test_every_sub_word_is_listed(self):
        listed = {r["command"] for r in rows(INVENTORY)}
        families = sorted(c for c in listed if " " not in c)
        tool = ROOT / "gen" / "shell-inventory" / "probe.mjs"
        # `shell qzqz` enters the memory monitor and never gives the prompt back (the crawl's report): it goes last
        lines = [f"{f} qzqz" for f in families if f != "shell"] + ["shell qzqz"]
        p = subprocess.run(
            emuenv.tool_command(str(tool), lines),
            env=emuenv.tool_env("stock"),
            capture_output=True,
            text=True,
            timeout=900,
        )
        reports = [
            json.loads(x) for x in p.stdout.split("\n") if x.startswith('{"line"')
        ]
        self.assertEqual(
            [r["line"] for r in reports],
            lines,
            "the lab stopped before the last family",
        )
        missing = []
        for r in reports:
            head = r["line"].rsplit(" ", 1)[0]
            missing += [
                f"{head} {w}"
                for w, _, _ in r["words"]
                if w.strip() and f"{head} {w}" not in listed
            ]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
