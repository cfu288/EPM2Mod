"""``epm2mod camera restore`` against the fake camera: what is written, what is refused, and what is reported."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from fakecam import ALLOW, FakeCamera, FakeLink
from support import ROOT

from epm2mod import camconnect, camrecipes, camrestore
from epm2mod.cli import main
from epm2mod.errors import Epm2ModError, UnavailableError

TABLE = ROOT / "data" / "cam" / "restore.tsv"
ISO_IN_MYSET1 = 1402 + 6


def camera_with(**settings: list[int]) -> FakeCamera:
    """A fake camera with these settings (``s6=[stored, current]``) and no Myset saved."""
    camera = FakeCamera()
    camera.settings.update({i: [0, 0] for i in (41, *camrestore.FLAGS)})
    camera.settings.update({int(k[1:]): v for k, v in settings.items()})
    return camera


def restore(link: FakeLink, saved: dict[str, Any], mode: str = "mtp") -> camrestore.Result:
    cam = camrecipes.Cam(link, say=lambda _: None, wait=lambda _: None)
    return camrestore.restore(cam, saved, mode, camrestore.state_ids(TABLE))


def writes(link: FakeLink) -> list[str]:
    """The lines sent that write something."""
    lines = [str(x[1]) for x in link.log if x[0] == "shell"]
    return [x for x in lines if " Set_" in x or "setval" in x or "psave" in x]


def test_every_setting_has_a_class_and_evidence() -> None:
    """The data file covers each of the 736 settings once; the Myset flags are never plain settings."""
    with open(TABLE, newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    ids = json.loads((ROOT / "data" / "cam" / "allow.json").read_text())["info_ids"]
    assert [int(r["id"]) for r in rows] == ids
    assert {r["class"] for r in rows} == {"restorable", "myset", "state"}
    assert [int(r["id"]) for r in rows if r["class"] == "myset"] == list(camrestore.FLAGS)
    assert all(r["evidence"] in ("V lab", "V camera", "I", "U") for r in rows)
    assert all(r["why"] for r in rows if r["class"] != "restorable")


def test_every_column_goes_back_and_is_saved() -> None:
    """A setting outside the allow-list goes back in all four columns, then the camera saves; nothing else is sent."""
    camera = camera_with(s13=[1, 2], s99=[3, 3])
    camera.banks[13] = (1, 7)
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.settings[13], camera.banks[13] = [5, 6], (5, 5)
    result = restore(link, saved)
    assert (camera.settings[13], camera.banks[13], camera.flash[13]) == ([1, 2], (1, 7), 1)
    assert result.lines() == ["back: setting 13: 6 -> 2"]
    assert {x.split()[2] for x in writes(link)} == {"13", "8"}
    assert writes(link)[-1] == "prm psave 8"


def test_a_copy_for_another_mode_is_no_change_of_the_setting() -> None:
    """The line read as if the image quality had changed from 5 to 1 (camera, 2026-12-26)."""
    camera = camera_with(s10=[5, 5])
    camera.banks[10] = (1, 1)
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.banks[10] = (5, 5)
    (line,) = restore(link, saved).lines()
    assert line.endswith("(setting 10): 5 -> 1 in the camera's copy for another shooting mode")
    assert camera.settings[10] == [5, 5]


def test_nothing_changed_writes_nothing() -> None:
    link = camera_with(s13=[1, 1]).link()
    assert restore(link, camrestore.take(link, "mtp")).lines() == []
    assert writes(link) == []


def test_the_wider_guard_ends_with_the_restore() -> None:
    """The lines that a restore sends are refused before it and after it, and after a link that failed in it."""
    camera = camera_with(s13=[1, 1])
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.settings[13] = [5, 5]
    lines = [c.line for c in camrestore.changes(saved, camrestore.read(link, "mtp"), {})]
    camera.stuck.add(13)
    with mock.patch.object(FakeLink, "shell", side_effect=UnavailableError("gone")), pytest.raises(UnavailableError):
        restore(link, saved)
    assert restore(link, saved).left == ["setting 13: 5, was 1. The camera did not keep the value"]
    fresh = camera.link()
    assert lines and all(fresh.guard.check(x) for x in lines if "Bank" in x)
    assert not link.guard.granted


def test_another_camera_or_firmware_gets_nothing() -> None:
    camera = camera_with(s13=[1, 1])
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.settings[13] = [5, 5]
    other = {**saved, "settings": {**saved["settings"], "14": [0, 0, 0, 0, 0]}}
    for bad, why in (
        ({**saved, "serial": "ABC000002"}, "is of the camera ABC000002"),
        ({k: v for k, v in saved.items() if k != "serial"}, "does not name its camera"),
        ({**saved, "serial": ""}, "does not name its camera"),
        (other, "other settings"),
    ):
        with pytest.raises(Epm2ModError, match=why):
            restore(link, bad)
    assert writes(link) == []


def test_a_myset_goes_back_with_its_settings() -> None:
    """The values go before the flag, so a restore that stops halfway leaves no empty Myset that looks saved."""
    camera = camera_with(s1000=[0, 1], s1004=[0, 1])
    camera.mysets[ISO_IN_MYSET1] = 1536
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.settings[1000] = camera.settings[1004] = [0, 0]
    camera.mysets[ISO_IN_MYSET1] = 0
    result = restore(link, saved)
    assert camera.mysets[ISO_IN_MYSET1] == 1536 and camera.settings[1000][1] == 1
    assert not result.left and "Myset1's settings" in result.back[0]
    sent = writes(link)
    assert sent.index("prm setval 058085d4 600") < sent.index("app Set_CameraInfo 1000 1")


def test_a_myset_without_its_settings_is_reported() -> None:
    """USB mode Storage reads no Myset settings: the flag is not written, and the restore says what is missing."""
    camera = camera_with(s1000=[0, 1], s1004=[0, 1])
    link = camera.link()
    saved = camrestore.take(link, "storage")
    assert saved["mysets"] is None and camrestore.saved_mysets(saved) == [1]
    camera.settings[1000] = camera.settings[1004] = [0, 0]
    result = restore(link, saved, "storage")
    assert camera.settings[1000] == [0, 0]
    assert any("save this Myset again" in x for x in result.left)
    assert any(x.startswith("Myset1: the settings inside were not compared") for x in result.left)


def test_a_myset_of_a_test_is_taken_away() -> None:
    """A Myset that was not saved before is not saved after; the values left in it belong to nobody."""
    camera = camera_with()
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.settings[1003] = camera.settings[1007] = [0, 1]
    camera.mysets[ISO_IN_MYSET1] = 1
    assert not restore(link, saved).left
    assert camera.settings[1003] == [0, 0] and not any("setval" in x for x in writes(link))


def test_what_the_camera_sets_itself_does_not_fail() -> None:
    """The lens's focal length (57) may read otherwise after the restore: it is named, and nothing is left."""
    camera = camera_with(s57=[34, 34])
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.settings[57] = [90, 90]
    camera.stuck.add(57)
    result = restore(link, saved)
    assert not result.left and result.moved[0].startswith("setting 57: 90, was 34")


def test_a_lost_clock_is_left() -> None:
    camera = camera_with()
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.clock = "0000/00/00 00:00:00"
    assert restore(link, saved).left == ["the clock is not set: set the date and time on the camera"]


def test_the_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Save, compare, dry run, restore; exit status 1 when a setting is left, 7 for another camera's file."""
    camera = camera_with(s6=[0, 0], s13=[1, 1])
    file, after = str(tmp_path / "before.json"), str(tmp_path / "after.json")
    with mock.patch.object(camconnect, "open_link", lambda *_: ("mtp", camera.link())):
        assert main(["camera", "snapshot", file]) == 0
        camera.settings[6], camera.settings[13] = [1536, 1536], [5, 5]
        assert main(["camera", "snapshot", after]) == 0
        assert main(["camera", "diff", file, after]) == 1
        capsys.readouterr()
        assert main(["camera", "restore", file, "--dry-run"]) == 0
        assert "ISO (setting 6): would send 'app Set_CameraInfo 6 0' (now 1536)" in capsys.readouterr().out
        assert camera.settings[6] == [1536, 1536]
        assert main(["camera", "restore", file]) == 0
        out = capsys.readouterr().out
        assert "back: ISO (setting 6): 1536 -> 0" in out and "2 restored, 0 not back" in out
        camera.settings[13] = [5, 5]
        camera.stuck.add(13)
        assert main(["camera", "restore", file]) == 1
        assert "NOT back: setting 13" in capsys.readouterr().out
        camera.serial = "ABC000002"
        assert main(["camera", "restore", file]) == 7


MLN1 = int.from_bytes(b"MLN1", "little")


def test_the_links_to_lenses_go_back_and_are_saved() -> None:
    """The links of the snapshot come back and go to flash; a link of a test is taken away. The last lens alone is no
    difference, because the camera writes it."""
    camera = camera_with(s37=[1, 1])
    link = camera.link()
    none = camrestore.take(link, "mtp")
    camera.links = [0x210, 0x110011, 0, 0, 0, 0, 0, 0, 0x210, 16, MLN1]
    one = camrestore.take(link, "mtp")
    camera.links[8] = 0x710
    assert camrestore.changes(one, camrestore.read(link, "mtp"), {}) == []
    camera.links[0] = 0  # Unlink Lens leaves the focal lengths
    assert camrestore.changes(none, camrestore.read(link, "mtp"), {}) == []
    camera.links[0] = 0x210
    assert restore(link, none).lines() == ["back: the lenses linked to the Mysets"]
    assert camera.links == camera.links_in_flash == [0] * 11
    assert not restore(link, one).left
    assert camera.links == camera.links_in_flash == [0x210, 0x110011, 0, 0, 0, 0, 0, 0, 0x210, 16, MLN1]
    assert writes(link)[-2:] == ["prm psave 4", "prm psave 8"] and not link.guard.granted
    assert link.guard.check("prm psave 4")
    assert any("not compared" in x for x in restore(link, one, "storage").left)


def test_a_snapshot_without_the_links_says_so(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """In USB mode Storage, with Mysets by Lens On, snapshot and restore say that the links are not in the file; with Off
    they do not, and in MTP the links are in it."""
    file = str(tmp_path / "links.json")
    for mode, row, said in (("storage", 1, True), ("storage", 0, False), ("mtp", 1, False)):
        camera = camera_with(s37=[row, row])
        with mock.patch.object(camconnect, "open_link", lambda *_: (mode, camera.link())):
            for command in (["snapshot", file], ["restore", file]):
                assert main(["camera", *command]) == 0
                assert (camrestore.LINKS_LEFT_OUT in capsys.readouterr().err) is said


def test_the_ordinary_restore_holds_the_other_lines() -> None:
    """``ordinary`` sends only the lines that ran on a camera before; a bank copy is named with its line, not as left."""
    camera = camera_with(s13=[1, 2])
    camera.banks[13] = (1, 7)
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.settings[13], camera.banks[13] = [5, 6], (5, 5)
    cam = camrecipes.Cam(link, say=lambda _: None, wait=lambda _: None)
    result = camrestore.restore(cam, saved, "mtp", {}, ordinary=True)
    assert camera.settings[13] == [1, 2] and not result.left
    assert result.held == ["setting 13: mcon Set_CameraBankInfo 13 1 7", "setting 13: mcon Set_CameraBankInfo 13 0 1"]
    assert all(x.startswith(("app Set_Camera", "prm psave 8")) for x in writes(link))


def test_a_mode_that_the_keys_do_not_reach_is_left() -> None:
    """The fake has no mode screen: the values still go back, and the report names the mode."""
    camera = camera_with(s13=[1, 1])
    camera.gui, camera.dial = 0x5100, 3
    link = camera.link()
    saved = camrestore.take(link, "mtp")
    camera.dial, camera.settings[13] = 1, [5, 5]
    said: list[str] = []
    cam = camrecipes.Cam(link, say=said.append, wait=lambda _: None)
    result = camrestore.restore(cam, saved, "mtp", {}, ordinary=True)
    assert camera.settings[13] == [1, 1]
    assert result.left == ["the shooting mode (mode dial): 1, was 3. The camera did not keep the value"]
    assert "choose the shooting mode on the camera" in said[0]


def test_the_aperture_of_another_mode_is_known() -> None:
    """From S, the aperture of A and M is in bank 1 alone: it goes back in A. From A the stored value holds it."""
    row = lambda bank: {"settings": {"3": [1280, 1280, 1280, bank, 0], "4": [1792, 1792, 2048, 1792, 0]}}
    assert camrestore.other_modes(row(768), row(1280), 3) == {3: (2, 768)}
    assert camrestore.other_modes(row(768), row(1280), 2) == {}
    assert camrestore.other_modes(row(768), row(768), 3) == {}


def test_an_older_snapshot_says_the_mode_by_its_settings() -> None:
    """A file from before the mode dial was in it: S from the settings, nothing for ART (109 = 1) or with a Myset on."""
    table = {"26": [5], "109": [0], "41": [0]}
    assert camrestore.dial_of({"settings": table}) == 3
    assert camrestore.dial_of({"settings": {**table, "109": [1]}}) is None
    assert camrestore.dial_of({"settings": {**table, "41": [1]}}) is None
    assert camrestore.dial_of({"settings": table, "dial": 51}) == 51


def test_the_guard_never_learns_more() -> None:
    """A granted line is one exact line: the same write with another value stays refused."""
    guard = FakeCamera().link().guard
    guard.granted = frozenset({"prm setval 9954 3"})
    assert guard.check("prm setval 9954 3") is None
    assert guard.check("prm setval 9954 2") and guard.check("prm setval 9955 3")
    assert ALLOW is guard.allow
