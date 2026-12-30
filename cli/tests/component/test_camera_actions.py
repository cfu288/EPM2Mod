"""The actions of ``epm2mod.camera.Camera`` on the made-up camera: keys, photos, files, another program, the webcam."""

from __future__ import annotations

import contextlib
import threading
from pathlib import Path
from typing import Any, cast

import pytest
from fakecam import FakeCamera

from epm2mod import camdevelop, camlink, cammovie, camprim, camrecipes, camscreen, camwebcam, cli
from epm2mod.camera import Camera, File, Lens
from epm2mod.errors import NotFoundError, UnavailableError, UsageError
from epm2mod.paths import RepoPaths

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def body() -> FakeCamera:
    return FakeCamera({"P1010001.JPG": b"old", "EPM2CMD.BIN": b"root"})


@pytest.fixture
def camera(body: FakeCamera) -> Camera:
    """An open camera that shows live view to nobody yet; its clock goes only with its waits."""
    now = [0.0]

    def wait(seconds: float) -> None:
        now[0] += seconds

    return Camera(camrecipes.Cam(body.link(), lambda _: None, wait, lambda: now[0]))


def sent(camera: Camera, kind: str) -> list[Any]:
    return [entry[1] for entry in cast(Any, camera.link).log if entry[0] == kind]


def test_a_photo_and_its_files(camera: Camera, body: FakeCamera) -> None:
    """One press, both files; reading and removing them leaves the owner's."""
    body.settings.update({10: [1, 1], 22: [1, 1]})
    before = camera.files()
    made = camera.photo()
    assert sorted(f.name for f in made) == ["P1010101.JPG", "P1010101.ORF"]
    assert camera.shutter_count() == 1 and sent(camera, "live") == [1]
    for file in made:
        assert camera.read_file(file) == body.card[file.name]
        camera.remove_file(file)
    assert camera.files() == before and [f.name for f in before] == ["P1010001.JPG"]


def test_a_file_that_stays_is_an_error(camera: Camera, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("epm2mod.camprim.delete_object", lambda *_: 0x200F)
    with pytest.raises(UnavailableError, match="P1.JPG: it is still on the card"):
        camera.remove_file(File(1, "P1.JPG", 3))


def test_the_files_of_the_root(camera: Camera, body: FakeCamera) -> None:
    assert camera.root_files(whole=True) == ["EPM2CMD.BIN"]
    with pytest.raises(NotFoundError):
        camera.read_file("EPM2LOOK.BIN")
    camera.remove_file("EPM2CMD.BIN")
    assert "EPM2CMD.BIN" not in body.card


def test_another_program_gets_the_camera(camera: Camera, body: FakeCamera) -> None:
    """Our session ends before the block, and the new link has live view after it, also when the block fails."""
    camera.live_view()
    first = camera.link
    with contextlib.suppress(ZeroDivisionError), camera.released(lambda _: body.link()):
        assert cast(Any, first).closed and cast(Any, first).log[-1] == ("end",)
        raise ZeroDivisionError
    assert camera.link is not first and sent(camera, "live") == [1]


def test_the_webcam_saves_its_report_when_it_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The photos' part ends with the stream, and the report is on disk."""
    ran: dict[str, Any] = {}

    def run(*_: Any, session: Any, **more: Any) -> None:
        ran.update(more, session=session)
        raise camlink.StartError("no stream")

    monkeypatch.setattr(camwebcam, "run", run)
    monkeypatch.setattr(cammovie, "open_recorder", None)
    data, out = RepoPaths(ROOT), tmp_path / "report.json"
    said: list[str] = []
    start = (data, cast(Any, None), camwebcam.Report(), threading.Event(), 0)
    with pytest.raises(UsageError, match="--tether"):
        Camera.webcam(*start, shots=1, say=said.append)
    with pytest.raises(camlink.StartError):
        Camera.webcam(*start, seconds=5, folder=tmp_path, save=out, say=said.append)
    assert ran["seconds"] == 5 and ran["session"] is not None and out.is_file()
    assert said[0].startswith("webcam: OBS Media Source")


def test_restored_puts_the_settings_back_and_names_the_files(camera: Camera, body: FakeCamera) -> None:
    """After an error too. A new file and a missing one stay as they are."""
    body.settings[6] = [1536, 1536]
    with pytest.raises(ValueError, match="mine"), camera.restored() as left:
        assert left == []
        camera.set({6: 0})
        assert body.settings[6] == [0, 0]
        body.card["P1010002.JPG"] = b"new"
        camera.remove_file(camera.files()[0])
        raise ValueError("mine")
    assert body.settings[6] == [1536, 1536]
    assert left == ["new on the card: P1010002.JPG", "gone from the card: P1010001.JPG"]


def test_restored_names_what_does_not_go_back(camera: Camera, body: FakeCamera) -> None:
    body.settings[6] = [1536, 1536]
    with camera.restored() as left:
        body.settings[6] = [0, 0]
        body.stuck.add(6)
    assert len(left) == 1 and "setting 6" in left[0]
    with camera.restored() as left:
        pass
    assert left == []


def test_health(camera: Camera, monkeypatch: pytest.MonkeyPatch) -> None:
    """One answer; a temperature that cannot be read is None. Nothing reads the battery over the shell."""
    monkeypatch.setattr(camscreen, "read_light", lambda _: (0, 1))
    found = camera.health()
    assert found.lit and found.battery.level == 100 and "middle_set" in found.memory
    assert found.temperature is not None and found.temperature.sensor == 0x200
    assert not [line for line in sent(camera, "shell") if line.startswith("pwr")]

    def unread(_: Any) -> Any:
        raise camprim.ReplyError("no field")

    monkeypatch.setattr(camrecipes, "read_temperature", unread)
    assert camera.health().temperature is None


#: The lens driver's memory from its id on: id, name, more bytes, the focal lengths, and then the lens's serial number.
SERIAL = b"SN0123456789"
DRIVER = bytes.fromhex("000002100000") + b"OLYMPUS M.17mm F1.8".ljust(38, b"\0") + bytes((17, 0, 17, 0)) + SERIAL


def attach(body: FakeCamera, data: bytes = DRIVER) -> None:
    """Put a lens on the made-up camera."""
    body.memory[0xA04F651E], body.memory[0xA04F67B0] = b"\1\0", data


def test_the_lens(camera: Camera, body: FakeCamera) -> None:
    assert camera.lens() is None
    attach(body)
    lens = camera.lens()
    assert lens == Lens("Olympus", bytes((0, 0, 2, 16)), "OLYMPUS M.17mm F1.8", (17, 17))
    body.memory[0xA04F67B0] = b"\x09" + DRIVER[1:]
    found = camera.lens()
    assert found is not None and found.maker == "unknown (9)"


def test_a_lens_that_goes_meanwhile_is_none(camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch) -> None:
    attach(body)
    real = camprim.peek

    def peek(link: Any, at: int, n: int) -> bytes:
        got = real(link, at, n)
        if at == 0xA04F67DC:
            body.memory[0xA04F651E] = b"\0\0"
        return got

    monkeypatch.setattr(camprim, "peek", peek)
    assert camera.lens() is None


def test_the_lens_serial_number_never_leaves_the_camera(
    camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No read touches its bytes, and no answer, error, log or output of the command holds it. A name without an end
    does not run on into it."""
    attach(body, DRIVER[:6] + b"X" * 38 + DRIVER[44:])
    reads: list[tuple[int, int]] = []
    link = cast(Any, camera.link)
    real, start = link.peek, 0xA04F67B0 + DRIVER.index(SERIAL)
    monkeypatch.setattr(link, "peek", lambda at, n: reads.append((at, at + n)) or real(at, n))
    seen = repr(camera.lens())
    monkeypatch.setattr(Camera, "connect", lambda *_, **__: contextlib.nullcontext(camera))
    assert cli.main(["--project", str(ROOT), "camera", "lens"]) == 0
    link.gone = True
    with pytest.raises(UnavailableError) as error:
        camera.lens()
    out = capsys.readouterr()
    assert "Olympus" in out.out and "17 mm" in out.out
    assert reads and all(end <= start or at >= start + len(SERIAL) for at, end in reads)
    for text in (seen, out.out, out.err, str(error.value), repr(link.log)):
        assert SERIAL.decode() not in text and SERIAL.hex() not in text


@pytest.mark.parametrize(
    ("raw", "card", "why"),
    [
        ("P1010001.JPG", {}, "is not a RAW file"),
        ("P1010002.ORF", {"P1010002.ORF": b"r", "P1010003.JPG": b"j"}, "P1010003.JPG is"),
    ],
)
def test_develop_refuses_another_picture_before_any_key(
    body: FakeCamera, raw: str, card: dict[str, bytes], why: str
) -> None:
    body.card.update(card)
    camera = Camera(camrecipes.Cam(body.link(), lambda _: None, lambda _: None))
    with pytest.raises(camdevelop.DevelopError, match=why):
        camera.develop(File(2, raw, 1), {})
    assert not [line for line in sent(camera, "shell") if line.startswith("ui key")]
