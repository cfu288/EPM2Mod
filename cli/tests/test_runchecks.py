"""Tests of the saved-run checks (tools/release-test/runchecks.py) on the fake target: each failure mode fails its check.

    uv run python -m unittest discover -s cli/tests -p test_runchecks.py
"""

from __future__ import annotations

import copy
import importlib.util
import json
import unittest
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "release-test"
_SPEC = importlib.util.spec_from_file_location("runchecks", TOOLS / "runchecks.py")
assert _SPEC is not None and _SPEC.loader is not None
runchecks: Any = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(runchecks)

SHA = "ab" * 32
PLANS = json.loads((TOOLS / "expected.json").read_text())["live"]


def temperature(state: str = "SAFE") -> dict[str, Any]:
    """One temperature reading."""
    return {"body": 0x200, "sensor": 0x200, "level": 0, "state": state, "warn": 0xC5, "lock": 0xB0}


def read(phase: str, at: float, **over: Any) -> dict[str, Any]:
    """One camera read with no side effect."""
    out = {
        "phase": phase,
        "at": at,
        "shutter": 1000,
        "settings": {"6": [0, 0], "47": [2263, 2263]},
        "battery": {"level": 100, "vbat16": 0x1E00},
        "temperature": temperature(),
        "card": {"EPM2LOG.BIN": 4096, "P1010001.JPG": 5000000},
        "free": 10**9,
        "label": "2027.01.23",
        "log": [{"session": 1, "event": "boot", "args": {}}],
    }
    out.update(over)
    return out


def webcam(seconds: float = 3600.0) -> dict[str, Any]:
    """A clean webcam-1h run: 30 frames a second from 10 s to the end, a sample a minute."""
    served = [10 + i / 30 for i in range(int((seconds - 10) * 30))]
    return {
        "schema": runchecks.SCHEMA,
        "kind": "webcam",
        "plan": "webcam-1h",
        "build_sha256": SHA,
        "setup": {"mac": "Mac", "port": "direct", "cable": "stock"},
        "ended": "clean",
        "reads": [read("start", 0.0), read("end", seconds)],
        "samples": [dict(temperature(), at=60.0 * m, trigger="interval") for m in range(1, int(seconds // 60) + 1)],
        "usb": [],
        "live_view_s": seconds,
        "stream": {"served": served, "width": 1920, "height": 1080},
    }


def movie() -> dict[str, Any]:
    """A clean movie run: 20 s, 50 MB, read back whole."""
    end = read("end", 30.0)
    end["card"] = dict(end["card"], **{"P1010002.MOV": 50_000_000})
    return {
        "schema": runchecks.SCHEMA,
        "kind": "movie",
        "plan": "movie",
        "build_sha256": SHA,
        "setup": {"mac": "Mac", "port": "dock", "cable": "stock"},
        "ended": "clean",
        "reads": [read("start", 0.0), end],
        "samples": [],
        "usb": [],
        "live_view_s": 30.0,
        "movie": {
            "size": 50_000_000,
            "seconds": 20.0,
            "read": 50_000_000,
            "head": (b"\0\0\0\x18ftypqt  ").hex() + "00" * 4,
            "moov": 49_000_000,
        },
    }


def failed(doc: dict[str, Any], plan: str = "webcam-1h", sealed: bool = True) -> set[str]:
    """The criteria that fail for ``doc``, sealed unless told otherwise."""
    if sealed:
        doc = runchecks.seal(doc)
    return {cid for cid, why in runchecks.check(doc, PLANS[plan], SHA) if why}


class CleanRunTests(unittest.TestCase):
    """A run with no side effect passes every check."""

    def test_webcam_passes(self) -> None:
        self.assertEqual(failed(webcam()), set())

    def test_movie_passes(self) -> None:
        self.assertEqual(failed(movie(), "movie"), set())

    def test_every_plan_has_its_values(self) -> None:
        for name, plan in PLANS.items():
            if name == "about":
                continue
            self.assertLessEqual({"shutter", "settings", "card", "log", "budget"}, set(plan), name)
            self.assertTrue("stream" in plan or "movie" in plan, name)


class FailureTests(unittest.TestCase):
    """Each failure mode fails its check, and only its own where the others cannot see it."""

    def test_seal_edited_after_the_run(self) -> None:
        doc = runchecks.seal(webcam())
        doc["stream"]["width"] = 1280
        self.assertEqual(failed(doc, sealed=False), {"SEAL"})

    def test_seal_unsealed(self) -> None:
        self.assertEqual(failed(webcam(), sealed=False), {"SEAL"})

    def test_seal_other_build(self) -> None:
        doc = webcam()
        doc["build_sha256"] = "cd" * 32
        self.assertEqual(failed(doc), {"SEAL"})

    def test_seal_no_end_read(self) -> None:
        doc = webcam()
        doc["reads"] = doc["reads"][:1]
        self.assertEqual(failed(doc), {"SEAL"})

    def test_shut_shutter_rose(self) -> None:
        doc = webcam()
        doc["reads"][1]["shutter"] += 1
        self.assertIn("SHUT", failed(doc))

    def test_sets_setting_not_declared(self) -> None:
        doc = webcam()
        doc["reads"][1]["settings"] = dict(doc["reads"][1]["settings"], **{"6": [1, 0]})
        self.assertEqual(failed(doc), {"SETS"})

    def test_card_file_deleted(self) -> None:
        doc = webcam()
        del doc["reads"][1]["card"]["P1010001.JPG"]
        self.assertEqual(failed(doc), {"CARD"})

    def test_card_file_written(self) -> None:
        doc = webcam()
        doc["reads"][1]["card"]["P1010002.MOV"] = 0
        self.assertEqual(failed(doc), {"CARD"})

    def test_card_declared_file_passes(self) -> None:
        doc = webcam()
        doc["reads"][1]["card"]["EPM2LOG.BIN"] = 8192
        self.assertEqual(failed(doc), set())

    def test_log_camera_restarted(self) -> None:
        doc = webcam()
        doc["reads"][1]["log"] = doc["reads"][0]["log"] + [{"session": 2, "event": "boot", "args": {}}]
        self.assertEqual(failed(doc), {"LOG"})

    def test_log_firmware_error(self) -> None:
        doc = webcam()
        doc["reads"][1]["log"] = doc["reads"][0]["log"] + [
            {"session": 2, "event": "fw_error", "args": {"code": "0x12345678"}}
        ]
        plan = dict(PLANS["webcam-1h"], log={"sessions": 1, "errors": []})
        why = dict(runchecks.check(runchecks.seal(doc), plan, SHA))
        self.assertIn("0x12345678", why["LOG"])

    def test_log_stock_error_passes(self) -> None:
        doc = webcam()
        doc["reads"][1]["log"] = doc["reads"][0]["log"] + [
            {"session": 2, "event": "fw_error", "args": {"code": "0x19000C02"}}
        ]
        plan = dict(PLANS["webcam-1h"], log={"sessions": 1, "errors": []})
        self.assertEqual(dict(runchecks.check(runchecks.seal(doc), plan, SHA))["LOG"], "")

    def test_wear_usb_replug(self) -> None:
        doc = webcam()
        doc["usb"] = [{"at": 100.0, "event": "detach", "id": "0x1"}, {"at": 105.0, "event": "attach", "id": "0x2"}]
        self.assertEqual(failed(doc), {"WEAR"})

    def test_wear_flash(self) -> None:
        doc = webcam()
        doc["reads"][1]["label"] = "2027.01.24"
        self.assertEqual(failed(doc), {"WEAR"})

    def test_wear_shutter_over_budget(self) -> None:
        doc = webcam()
        doc["reads"][1]["shutter"] += 2
        plan = dict(PLANS["webcam-1h"], shutter=2)
        why = dict(runchecks.check(runchecks.seal(doc), plan, SHA))
        self.assertEqual((why["SHUT"], bool(why["WEAR"])), ("", True))

    def test_heat_lock_in_a_sample(self) -> None:
        doc = webcam()
        doc["samples"][30]["state"] = "LOCK"
        self.assertEqual(failed(doc), {"HEAT"})

    def test_heat_lock_at_the_end(self) -> None:
        doc = webcam()
        doc["reads"][1]["temperature"] = temperature("LOCK")
        self.assertEqual(failed(doc), {"HEAT"})

    def test_heat_warning_passes(self) -> None:
        doc = webcam()
        doc["samples"][30]["state"] = "WARNING"
        self.assertEqual(failed(doc), set())

    def test_heat_not_ended_clean(self) -> None:
        doc = webcam()
        doc["ended"] = "the camera left USB"
        self.assertEqual(failed(doc), {"HEAT"})

    def test_heat_no_temperature(self) -> None:
        doc = webcam()
        doc["reads"][0]["temperature"] = {}
        self.assertEqual(failed(doc), {"HEAT"})

    def test_snap_snapshots_missing(self) -> None:
        doc = webcam()
        doc["samples"] = doc["samples"][:10] + doc["samples"][12:]
        self.assertEqual(failed(doc), {"SNAP"})

    def test_snap_trigger_not_declared(self) -> None:
        doc = webcam()
        doc["samples"][5]["trigger"] = "whenever"
        self.assertEqual(failed(doc), {"SNAP"})

    def test_snap_event_trigger_passes(self) -> None:
        doc = webcam()
        doc["samples"].append(dict(temperature(), at=1234.5, trigger="table_reset"))
        self.assertEqual(failed(doc), set())

    def test_snap_heavy_phase_dense_passes(self) -> None:
        doc = self.phase_run()
        self.assertEqual(failed(doc), set())

    def test_snap_heavy_phase_not_declared(self) -> None:
        doc = self.phase_run()
        doc["phases"][0]["name"] = "peaking"
        for row in doc["samples"]:
            if row.get("phase"):
                row["phase"] = "peaking"
        self.assertEqual(failed(doc), {"SNAP"})

    def test_snap_heavy_phase_untagged(self) -> None:
        doc = self.phase_run()
        del next(r for r in doc["samples"] if r.get("phase"))["phase"]
        self.assertEqual(failed(doc), {"SNAP"})

    def test_snap_heavy_phase_sparse(self) -> None:
        doc = self.phase_run()
        doc["samples"] = [r for r in doc["samples"] if not 640 < r["at"] < 720]  # 80 s without a snapshot
        self.assertEqual(failed(doc), {"SNAP"})

    @staticmethod
    def phase_run() -> dict[str, Any]:
        """A webcam run whose stream is a heavy phase from 600 s to 1200 s, with a snapshot every 30 s in it."""
        doc = webcam()
        doc["phases"] = [{"name": "stream", "from": 600.0, "to": 1200.0}]
        for row in doc["samples"]:
            if 600 <= row["at"] <= 1200:
                row["phase"] = "stream"
        doc["samples"] += [
            dict(temperature(), at=630.0 + 60 * i, trigger="interval", phase="stream") for i in range(10)
        ]
        return doc

    def test_rate_slow_stream(self) -> None:
        doc = webcam()
        doc["stream"]["served"] = doc["stream"]["served"][::2]
        self.assertIn("RATE", failed(doc))

    def test_gap_one_long_gap(self) -> None:
        doc = webcam()
        served = doc["stream"]["served"]
        doc["stream"]["served"] = served[:1000] + [t + 0.6 for t in served[1000:]]
        self.assertEqual(failed(doc), {"GAP"})

    def test_span_short_run(self) -> None:
        self.assertEqual(failed(webcam(1800.0)), {"SPAN"})

    def test_size_wrong_frames(self) -> None:
        doc = webcam()
        doc["stream"]["width"], doc["stream"]["height"] = 1280, 720
        self.assertEqual(failed(doc), {"SIZE"})

    def test_movie_each_fault(self) -> None:
        for field, value in (
            ("size", 10_000_000),
            ("read", 1_000),
            ("head", "00" * 16),
            ("moov", -1),
        ):
            doc = movie()
            doc["movie"][field] = value
            if field == "size":
                doc["movie"]["read"] = value
            with self.subTest(field=field):
                self.assertEqual(failed(doc, "movie"), {"MOVIE"})

    def test_assert_helpers(self) -> None:
        doc = runchecks.seal(webcam())
        plan = runchecks.plan_of(doc)
        runchecks.assert_run(doc, plan, SHA)
        runchecks.assert_check("HEAT", doc, plan, SHA)
        doc = webcam()
        doc["ended"] = "the camera left USB"
        doc = runchecks.seal(doc)
        with self.assertRaisesRegex(AssertionError, "HEAT: the session did not end clean"):
            runchecks.assert_check("HEAT", doc, plan, SHA)
        with self.assertRaisesRegex(AssertionError, "(?s)HEAT.*setup:"):
            runchecks.assert_run(doc, plan, SHA)
        with self.assertRaisesRegex(AssertionError, "no plan"):
            runchecks.plan_of(dict(doc, plan="nonesuch"))

    def test_summary_shows_side_effects(self) -> None:
        doc = webcam()
        doc["reads"][1]["card"]["EPM2LOG.BIN"] = 8192
        text = "\n".join(runchecks.summary(doc))
        self.assertIn("added or changed ['EPM2LOG.BIN']", text)
        self.assertIn("trend graph", text)
        self.assertIn("'connects': 0", text)


if __name__ == "__main__":
    unittest.main()
