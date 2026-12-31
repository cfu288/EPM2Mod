"""The actions of ``epm2mod.camera.Camera`` on the made-up camera: keys, photos, files, another program, the webcam."""

from __future__ import annotations

import contextlib
import datetime
import struct
import threading
from pathlib import Path
from typing import Any, cast

import fakecam
import pytest
from fakecam import FakeCamera
from featurecases import case

from epm2mod import (
    camcard, camconnect, camdevelop, camlink, cammovie, camphoto, camprim, camrecipes, camrun, camscreen, camshot, camwebcam, cli,
)  # fmt: skip
from epm2mod.camera import Camera, File, Lens
from epm2mod.camcard import CardWriteError
from epm2mod.errors import FileError, LookFileError, NotFoundError, UnavailableError, UsageError
from epm2mod.looks import lookfile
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


def test_health(camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch) -> None:
    """One answer; a temperature that cannot be read is None. Nothing reads the battery over the shell."""
    monkeypatch.setattr(camscreen, "read_light", lambda _: (0, 1))
    found = camera.health()
    assert found.lit and found.battery.level == 100 and "middle_set" in found.memory
    assert found.temperature is not None and found.temperature.sensor == 0x200
    assert found.picture is False  # both pages hold one value
    body.memory |= {page + camshot.MIDDLE[0]: bytes(range(256)) * 256 for page in camshot.PAGES}
    assert camera.health().picture is True
    body.gui = 0x5701
    assert camera.health().picture is None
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


def test_files_of_one_name_in_two_folders(body: FakeCamera) -> None:
    """The camera numbers a new folder from 0001 again: each file has its folder, and only the last picture is developed."""
    body.folders |= {"108OLYMP", "109OLYMP"}
    body.card.clear()
    body.card |= {"108OLYMP": b"", "108OLYMP/P1010002.ORF": b"r", "109OLYMP": b"", "109OLYMP/P1010001.ORF": b"n"}
    camera = Camera(camrecipes.Cam(body.link(), lambda _: None, lambda _: None))
    files = {f.path: f for f in camera.files()}
    assert {*files} == {"108OLYMP/P1010002.ORF", "109OLYMP/P1010001.ORF"}
    assert camera.files(files.values()) == camera.files()
    with pytest.raises(camdevelop.DevelopError, match="P1010002.ORF is not the last picture on the card, P1010001.ORF is"):
        camera.develop(files["108OLYMP/P1010002.ORF"], {})


@pytest.mark.parametrize("listed", [True, False])
def test_develop_lists_my_raw_first_and_refuses_the_jpeg_of_another(
    camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch, listed: bool
) -> None:
    """Playback lists a RAW written over USB after a restart; without one the camera develops the picture before it."""
    monkeypatch.setattr(camcard, "can_write", lambda _: True)
    restarts: list[str] = []
    mine, name = tiff(), "LUTC9999.ORF"
    camera.write_card([(f"DCIM/100OLYMP/{name}", mine)])
    body.card[name] = mine
    camera.sync()
    [raw] = [f for f in camera.files() if f.name == name]

    def restart() -> None:
        restarts.append(name)
        camera.unlisted = False

    def developed(cam: camrecipes.Cam, row: str) -> int:
        other = mine.replace(b"2026:12:25", b"2026:12:14")
        body.card["P1010010.JPG"] = b"\xff\xd8\xff\xe1\0\0Exif\0\0" + (mine if listed else other)
        return 1

    monkeypatch.setattr(camera, "restart", restart)
    monkeypatch.setattr(camdevelop, "develop", developed)
    monkeypatch.setattr(camdevelop, "leave_menu", lambda *_: None)
    if listed:
        assert [f.name for f in camera.develop(raw, {})] == ["P1010010.JPG"]
    else:
        with pytest.raises(camdevelop.DevelopError, match="another picture, not LUTC9999.ORF: P1010010.JPG"):
            camera.develop(raw, {})
    assert restarts == [name] and "P1010010.JPG" in body.card


def test_take_off_copies_compares_and_only_then_deletes(camera: Camera, body: FakeCamera, tmp_path: Path) -> None:
    """Only the named files go; at the first one that cannot, it and the ones after it stay."""
    body.card |= {"P1010002.JPG": b"two", "P1010003.JPG": b"three"}
    camera.sync()
    old, two, three = sorted(camera.files(), key=lambda f: f.name)
    assert camera.take_off([two], tmp_path / "new") == [tmp_path / "new" / two.name]
    assert (tmp_path / "new" / two.name).read_bytes() == b"two" and {old.name, three.name} <= set(body.card)
    (tmp_path / old.name).write_bytes(b"mine")
    with pytest.raises(FileError, match=f"{old.name}: it is still on the card: .* exists"):
        camera.take_off([old, three], tmp_path)
    assert (tmp_path / old.name).read_bytes() == b"mine" and {old.name, three.name} <= set(body.card)
    with pytest.raises(NotFoundError, match="list has changed"):
        camera.take_off([File(three.handle, "P1010009.JPG", three.size)], tmp_path)
    body.card["..\\..\\out.JPG"] = b"x"
    camera.sync()
    out = max(camera.files(), key=lambda f: f.handle)
    assert camera.take_off([out], tmp_path / "in") == [tmp_path / "in" / "out.JPG"]


@case("camera API", "When the copy of my photo is not whole, the photo stays on my card.", covers=["camera_api/take-off-differs"])
def test_a_copy_that_differs(camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(camprim, "read_object", lambda *_: b"ol")
    with pytest.raises(FileError):
        camera.take_off(camera.files(), tmp_path)
    assert body.card["P1010001.JPG"] == b"old"


@case("camera API", "My program waits for a photo that the camera saves slowly.", covers=["camera_api/photo-late"])
def test_a_photo_that_comes_late(camera: Camera, monkeypatch: pytest.MonkeyPatch) -> None:
    real, before = camprim.object_handles, camprim.object_handles(camera.link)
    monkeypatch.setattr(camprim, "object_handles", lambda link: real(link) if camera.cam.clock() > 40 else before)
    assert "P1010101.JPG" in [f.name for f in camera.photo()] and camera.cam.clock() > 40


@case("camera API", "When no photo comes, my program goes on after 150 s, with no key held.", covers=["camera_api/photo-none"])
def test_a_photo_that_does_not_come(camera: Camera, monkeypatch: pytest.MonkeyPatch) -> None:
    before = camprim.object_handles(camera.link)
    monkeypatch.setattr(camprim, "object_handles", lambda _: before)
    assert camera.photo() == [] and 150 <= camera.cam.clock() < 160
    keys = [line for line in sent(camera, "shell") if line.startswith("ui key")]
    assert keys and sum(k.endswith(" 0") for k in keys) == sum(k.endswith(" 1") for k in keys)


@case("camera API", "On a screen without live view my program takes no photo and presses no key.", covers=["camera_api/not-live-view"])
@pytest.mark.parametrize(("act", "screen"), [(Camera.photo, 0x3000), (Camera.focus, 0x3000), (Camera.focus, 0x5701)])
def test_no_photo_without_live_view(camera: Camera, body: FakeCamera, act: Any, screen: int) -> None:
    camera.shooting = True  # else live 1 leaves the screen
    body.gui = screen
    with pytest.raises(camrecipes.NotInLiveView):
        act(camera)
    assert not [line for line in sent(camera, "shell") if line.startswith("ui key")]


@case("camera API", "My program gets an error for a name that is not on the card or not one of ours, and the card stays as it was.", covers=["camera_api/refused-name"])
def test_a_wrong_name(camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(camcard, "can_write", lambda _: True)
    card = dict(body.card)
    with pytest.raises(NotFoundError):
        camera.read_file("EPM2LOOK.BIN")
    with pytest.raises(CardWriteError):
        camera.remove_file("OTHER.BIN")
    with pytest.raises(CardWriteError):
        camera.write_card([("OTHER.BIN", b"x")])
    assert body.card == card


def tiff(film: bytes = b"Portra 400\0") -> bytes:
    """A RAW's first bytes: the two directories, with a lens's name and a made-up serial number after it."""
    shot = [
        (0x829A, 5, 1, struct.pack("<2I", 1, 50)), (0x8827, 3, 1, struct.pack("<H", 800)), (0x9003, 2, 20, b"2026:12:25 12:00:00\0"),
        (0x9204, 10, 1, struct.pack("<2i", -7, 10)), (0xA434, 2, 12, b"M.17mm F1.8\0"), (0xA435, 2, 13, b"SN0123456789\0"),
    ]  # fmt: skip
    out = bytearray(b"IIRO\x08\0\0\0".ljust(400, b"\0"))
    for at, rows in ((8, [(0x010E, 2, len(film), film), (0x8769, 4, 1, struct.pack("<I", 100))]), (100, shot)):
        struct.pack_into("<H", out, at, len(rows))
        for n, (tag, kind, count, value) in enumerate(rows):
            struct.pack_into("<HHI", out, at + 2 + 12 * n, tag, kind, count)
            if len(value) > 4:
                struct.pack_into("<I", out, at + 10 + 12 * n, len(out))
                out += value
            else:
                out[at + 10 + 12 * n : at + 10 + 12 * n + len(value)] = value
    return bytes(out)


@case("camera API", "My program gets the exposure and the lens of a photo, and never a serial number.", covers=["camera_api/photo-info"])
@pytest.mark.parametrize("jpeg", [False, True])
def test_photo_info(camera: Camera, body: FakeCamera, jpeg: bool) -> None:
    """The fields of a RAW and of a JPEG; the serial number of the lens is in no answer."""
    body.card["P1010005.JPG"] = (b"\xff\xd8\xff\xe1\0\0Exif\0\0" if jpeg else b"") + tiff()
    camera.sync()
    old, new = sorted(camera.files(), key=lambda f: f.name)
    found = camera.photo_info(new)
    assert found == camphoto.Photo("Portra 400", 800, 0.02, -0.7, "M.17mm F1.8", "2026:12:25 12:00:00")
    assert "SN0123456789" not in repr(found)
    with pytest.raises(FileError, match="no EXIF"):
        camera.photo_info(old)
    with pytest.raises(FileError, match="cannot be read"):
        camphoto.read(tiff()[:60])


def test_connect_waits_for_the_camera(monkeypatch: pytest.MonkeyPatch, body: FakeCamera) -> None:
    body.down, body.usb = 2, "mtp"
    monkeypatch.setattr(camconnect, "USB_POLL", 0)
    monkeypatch.setattr(camlink, "connect", lambda allow, mode, restart: body.open(mode))
    with pytest.raises(UnavailableError), Camera.connect(RepoPaths(ROOT)):
        pass
    with Camera.connect(RepoPaths(ROOT), wait=5) as camera:
        assert camera.usb == "mtp" and camera.free_bytes() == body.free


def test_logging_reads_during_the_waits(camera: Camera, monkeypatch: pytest.MonkeyPatch) -> None:
    """The records come in their order, the last ones after an error too, and the overwritten ones are counted."""

    class Rings:
        """Two records at each read; the second read lost some."""

        lost = n = 0

        def __init__(self, *_: Any) -> None: ...

        def poll(self) -> list[dict[str, Any]]:
            self.n += 2
            self.lost += 5 * (self.n == 4)
            return [{"event": self.n - 1}, {"event": self.n}]

    monkeypatch.setattr(camrun, "Rings", Rings)
    monkeypatch.setattr(Camera, "_events", lambda *_: None)
    wait = camera.cam.wait
    with contextlib.suppress(ZeroDivisionError), camera.logging(RepoPaths(ROOT)) as records:
        assert not camera.until(lambda: False, 1.5)
        assert [r["event"] for r in records] == [1, 2] and records.lost == 0
        raise ZeroDivisionError
    assert [r["event"] for r in records] == [1, 2, 3, 4] and records.lost == 5 and camera.cam.wait is wait


def test_a_root_file_in_pieces(camera: Camera, body: FakeCamera) -> None:
    """A file over one cluster comes by the card's file table, in the table's order."""
    data = bytes(n * 7 % 251 for n in range(2 * 131072 + 700))
    body.card["EPM2LOG.BIN"], body.chains["EPM2LOG.BIN"] = data, [40, 300, 7]
    assert camera.read_file("EPM2LOG.BIN") == data
    del body.chains["EPM2LOG.BIN"]  # in one piece
    assert camera.read_file("EPM2LOG.BIN") == data
    body.chains["EPM2LOG.BIN"] = [40, 300]
    with pytest.raises(UnavailableError, match="do not lie in 2 clusters"):
        camera.read_file("EPM2LOG.BIN")


def test_a_root_file_without_its_table(camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch) -> None:
    """A table in another place is an error, and no wrong bytes."""
    body.card["EPM2LOG.BIN"] = bytes(140000)
    monkeypatch.setattr(fakecam, "PART", 4096)
    monkeypatch.setattr(body, "sector", lambda lba, real=body.sector: real(lba if lba != 4096 else 0))
    with pytest.raises(UnavailableError, match="file table cannot be read"):
        camera.read_file("EPM2LOG.BIN")


def test_focus(camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch) -> None:
    """The button goes up again, also after an error, and no photo is taken."""
    found = camera.focus()
    assert (found.locked, found.iso, found.aperture, found.shutter) == (True, 800, 2.8, 1 / 64)
    body.focuses = False
    assert not camera.focus().locked and not body.half and body.count == 0
    body.gui = 0x5701
    with pytest.raises(camrecipes.NotInLiveView):
        camera.focus()
    body.gui, before = 0x5100, len(sent(camera, "shell"))
    monkeypatch.setattr(camprim, "sdk_api", lambda *_: "")
    with pytest.raises(camprim.ReplyError):
        camera.focus()
    assert sent(camera, "shell")[before:] == ["ui key skey 256 0", "ui key skey 256 1"]


def test_focus_waits_while_live_view_opens(camera: Camera, monkeypatch: pytest.MonkeyPatch) -> None:
    """The states that the camera showed just after it connected (camera 2026-12-30)."""
    states = iter([0x5100, 0x0002, 0x0002, 0x5000])  # start_shooting reads the first
    real = camprim.gui_state
    monkeypatch.setattr(camprim, "gui_state", lambda link: next(states, None) or real(link))
    camera.shooting = False
    assert camera.focus().locked and next(states, None) is None


def test_the_clock(camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch) -> None:
    body.clock = "0000/00/00 00:00:00"
    assert camera.clock() is None
    when = datetime.datetime(2026, 12, 30, 1, 2, 3)
    assert camera.clock(when) == when == camera.clock() and sent(camera, "clock") == ["20261230T010203"]
    monkeypatch.setattr(camera.link, "request", lambda *_, **__: (0x2019, [], b""))
    with pytest.raises(UnavailableError, match="0x2019"):
        camera.clock(when)


def test_expose(camera: Camera, body: FakeCamera) -> None:
    """The nearest value of the allow-list, or nothing at all."""
    body.settings |= {4: [2304, 2304], 6: [0, 0], 2: [0, 0]}
    camera.expose(shutter=1 / 250, iso=800, bias=-0.7)
    assert [body.settings[i][0] for i in (4, 6, 2)] == [2048, 2048, -170]
    camera.expose(iso=0, bias=0)
    assert [body.settings[i][0] for i in (4, 6, 2)] == [2048, 0, 0]
    for wrong in ({"shutter": 30}, {"shutter": 0}, {"iso": 100}, {"iso": -1}, {"bias": 3}, {"iso": 200, "bias": 0.5}):
        with pytest.raises(UsageError, match="not one that this program sets"):
            camera.expose(**wrong)
    assert [body.settings[i][0] for i in (4, 6, 2)] == [2048, 0, 0]


def test_load_looks_gives_the_old_pack_back(camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch) -> None:
    """The card has its own pack again, and the returned one brings the old film simulations back."""
    monkeypatch.setattr(camcard, "can_write", lambda _: True)
    body.settings |= {449: [1, 1], 527: [0, 0]}
    none, pack = lookfile.pack([]), look_pack()
    with pytest.raises(LookFileError):
        camera.load_looks(b"no pack")
    assert camera.load_looks(pack) == none and "EPM2LOOK.BIN" not in body.card
    body.card["EPM2LOOK.BIN"] = b"mine"
    assert camera.load_looks(none) == pack and body.card["EPM2LOOK.BIN"] == b"mine"
    monkeypatch.setattr(body, "menu_key", lambda _: None)  # the camera does not load it
    with pytest.raises(camdevelop.DevelopError):
        camera.load_looks(pack)
    assert body.card["EPM2LOOK.BIN"] == b"mine"


def look_pack() -> bytes:
    """A look pack with one film simulation."""
    look = lookfile.MonoLook(slot=0, name="Mine", matrix=(256, 0, 0, 0, 256, 0, 0, 0, 256), grain=(0,) * lookfile.TABLE_ENTRIES, live=(0,) * lookfile.TABLE_ENTRIES)
    return lookfile.pack([look])


def test_the_commands(camera: Camera, body: FakeCamera, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """take-off, focus, clock and looks print what the methods return."""
    monkeypatch.setattr(Camera, "connect", lambda *_, **__: contextlib.nullcontext(camera))
    monkeypatch.setattr(Camera, "looks", lambda _: ["Portra 400", "Soft Focus"])

    def run(*args: str) -> tuple[int, str]:
        status = cli.main(["--project", str(ROOT), "camera", *args])
        return status, capsys.readouterr().out

    assert run("looks") == (0, "ART1    Portra 400\nART2    Soft Focus\n")
    assert run("focus") == (0, "focus     locked\nISO       800\naperture  f/2.8\nshutter   0.015625 s\n")
    assert run("clock") == (0, "2026-12-25 12:00:00\n")
    status, now = run("clock", "--set")
    assert status == 0 and abs(datetime.datetime.fromisoformat(now.strip()) - datetime.datetime.now()).seconds < 60
    assert run("take-off", "P1010009.JPG", "P1010001.JPG", "-o", str(tmp_path))[0] != 0 and "P1010001.JPG" in body.card
    body.gui, live = 0x3000, body.gui  # the camera deletes nothing while it shows a photo
    assert run("take-off", "P1010001.JPG", "-o", str(tmp_path))[0] == 6 and "P1010001.JPG" in body.card
    assert not list(tmp_path.glob("*.JPG"))
    body.gui = live
    assert run("take-off", "P1010001.JPG", "-o", str(tmp_path)) == (0, f"{tmp_path / 'P1010001.JPG'}\n")
    assert "P1010001.JPG" not in body.card
