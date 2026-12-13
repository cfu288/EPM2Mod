"""``epm2mod lut camera-check`` against a fake camera: the look pack goes over the cable, the development's JPEGs come
back, and a region of a slot that the camera renders off the model fails and is named.

The fake camera passes every shell line through the real guard. It keeps the settings, takes the look pack through
the session's write check, lists the card through PTP and writes 13 JPEGs of the test RAW when the ART BKT development
is confirmed: Natural as the model data's reading, then each slot as the model predicts it (the made-up camera of the
tests: made-up tone tables).

    uv run python -m unittest discover -s cli/tests -p test_lutcheck.py
"""

import io
import json
import struct
import unittest
from collections.abc import Sequence

import numpy as np
import support
from PIL import Image

from epm2mod import camlink, camrecipes, camshell, lutcheck, lutfit, testraw

ROOT = support.ROOT
ALLOW = camshell.AllowList.load(json.loads((ROOT / "data" / "cam" / "allow.json").read_text()))
LAYOUT = testraw.load_layout(ROOT / "data" / "films" / "pb130001-layout.json")
MODEL = json.loads((ROOT / "data" / "films" / "lut-model.json").read_text())
TABLES = {"base": [round(1023 * (i / 255) ** (1 / 2.2)) for i in range(256)], "identity": [4 * i for i in range(256)]}
ACCURACY = lutcheck.load_accuracy(ROOT / "data" / "films" / "lut-model-accuracy.json")
LUTS = ROOT / "web" / "packages" / "ui" / "src" / "test" / "luts"


def jpeg(colours: np.ndarray) -> bytes:
    """Return a Large JPEG of the test RAW whose model patches have the given colours (no lens bend)."""
    all_colours = np.full((len(LAYOUT.pos), 3), 128.0)
    all_colours[LAYOUT.model] = colours
    grid = np.zeros((LAYOUT.rows, LAYOUT.cols, 3))
    grid[LAYOUT.pos[:, 0], LAYOUT.pos[:, 1]] = all_colours
    out = io.BytesIO()
    image = np.kron(grid, np.ones((LAYOUT.patch, LAYOUT.patch, 1))).round().astype(np.uint8)
    Image.fromarray(image).save(out, "JPEG", quality=95)
    return out.getvalue()


def slot(art: int, name: str) -> lutcheck.Slot:
    """Fit a test LUT on the model data with the made-up tables (fast) and return it as a slot."""
    cube = lutfit.read_lut(name, (LUTS / name).read_text())[0]
    settings = lutfit.load_settings(ROOT / "data" / "films" / "lut-fit-settings.json")
    fit = lutfit.fit_lut(small_model(), TABLES, cube, settings, fast=True)
    return lutcheck.Slot(art, name.removesuffix(".cube"), fit, cube)


def small_model() -> dict:
    """Return the model data with every 32nd patch (for a fit in seconds)."""
    data = json.loads(json.dumps(MODEL))
    p = data["patches"]
    keep = range(0, len(p["kind"]), 32)
    data["patches"] = {key: [v for i in keep for v in p[key][3 * i : 3 * i + 3]] for key in ("u", "jpg")} | {
        key: [p[key][i] for i in keep] for key in ("kind", "weight")
    }
    return data


class FakeCamera:
    """A ``camlink.Transport`` with a card, settings and keys; ``develop`` gives the 13 JPEGs of a development."""

    def __init__(self, jpegs: Sequence[bytes], newest: str = lutcheck.TEST_RAW) -> None:
        self.guard = camshell.Guard(ALLOW)
        self.session = camlink.LiveSession(self)  # its write check, with this object as the wrap
        self.lines: list[str] = []
        self.settings: dict[int, int] = {449: 1}
        self.objects: dict[int, tuple[str, int, int, bytes]] = {  # handle: name, format, parent, data
            1: ("DCIM", camlink.FOLDER, 0, b""),
            2: ("100OLYMP", camlink.FOLDER, 1, b""),
            3: (newest, 0x3000, 2, b"\0" * 64),
        }
        self.pending: tuple[int, int] | None = None
        self.jpegs = list(jpegs)

    # the wrap of the session's write check
    def request(
        self, code: int, params: Sequence[int], send: bytes | None = None, receive: bool = False, limit: int = 0
    ) -> tuple[int, list[int], bytes]:
        if code == 0x1008:
            return self.read(code, params)[0], [], self.read(code, params)[1]
        if code == camlink.SEND_OBJECT_INFO and send is not None:
            name = send[53 : 53 + 2 * send[52]].decode("utf-16-le").rstrip("\0")
            handle = max(self.objects) + 1
            self.objects[handle] = (name, 0x3000, 0, b"")
            self.pending = (handle, struct.unpack_from("<I", send, 8)[0])
            return camlink.OK, [params[0], 0, handle], b""
        if code == camlink.SEND_OBJECT and send is not None and self.pending:
            handle, _ = self.pending
            name, kind, parent, _ = self.objects[handle]
            self.objects[handle], self.pending = (name, kind, parent, send), None
            return camlink.OK, [], b""
        if code == camlink.DELETE_OBJECT:
            self.objects.pop(params[0], None)
            return camlink.OK, [], b""
        return camlink.NOT_SUPPORTED, [], b""

    def peek(self, address: int, length: int) -> bytes:
        return bytes(length)

    def live(self, parameter: int) -> int:
        return camlink.OK

    def has_op(self, code: int) -> bool:
        return True

    def events(self) -> tuple[bytes, list[int]]:
        return b"", []

    def close(self) -> None:
        pass

    def write(self, code: int, params: Sequence[int], data: bytes | None = None) -> int:
        return self.session.request(code, params, send=data)[0]

    def read(self, code: int, params: Sequence[int]) -> tuple[int, bytes]:
        if code == 0x1004:
            return camlink.OK, struct.pack("<II", 1, 0x10001)
        if code == 0x1005:
            return camlink.OK, struct.pack("<HHHQQ", 4, 2, 0, 32 << 30, (1 << 30) - len(self.objects)) + bytes(8)
        if code == 0x1007:
            handles = [h for h, o in self.objects.items() if params[2] != 0xFFFFFFFF or o[2] == 0]
            return camlink.OK, struct.pack(f"<{len(handles) + 1}I", len(handles), *handles)
        if code == 0x1008:
            if params[0] not in self.objects:
                return 0x2009, b""
            name, kind, parent, data = self.objects[params[0]]
            head = struct.pack("<IHHI", 0x10001, kind, 0, len(data)) + bytes(26) + struct.pack("<IHII", parent, 0, 0, 0)
            units = (name + "\0").encode("utf-16-le")
            return camlink.OK, head + bytes([len(units) // 2]) + units
        if code == 0x101B:
            handle, offset, most = params
            return camlink.OK, self.objects[handle][3][offset : offset + most]
        return camlink.NOT_SUPPORTED, b""

    def shell(self, line: str) -> str:
        why = self.guard.check(line)
        if why:
            raise PermissionError(why)
        self.lines.append(line)
        words = line.split()
        if words[:2] == ["app", "Set_CameraInfo"] or words[:2] == ["app", "Set_CameraUserInfo"]:
            info, value = int(words[2]), int(words[3])
            self.settings[info] = 1 if info == 449 else value  # Load Looks reads 1 once it has loaded
            answer = f"value:{self.settings[info]}\n"
        elif words[:2] in (["app", "Get_CameraInfo"], ["app", "Get_CameraUserInfo"]):
            answer = f"value:{self.settings.get(int(words[2]), 0)}\n"
        elif words[:3] == ["ui", "key", "skey"]:
            answer = "event = 00000000\nstate = 00000000\n"
        else:
            answer = ""
        self.guard.learn(line, answer)
        return answer

    def develop(self) -> None:
        for i, data in enumerate(self.jpegs):
            self.objects[max(self.objects) + 1] = (f"PC13{i + 2:04d}.JPG", 0x3801, 2, data)


def cam_of(link: FakeCamera) -> camrecipes.Cam:
    return camrecipes.Cam(link, say=lambda _: None, wait=lambda _: None)


class CameraCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.slots = [slot(1, "velvia-like.cube"), slot(2, "dimmed-white.cube")]
        natural = np.array(MODEL["patches"]["jpg"], float).reshape(-1, 3)
        cls.natural = jpeg(natural)
        cls.predicted = [lutcheck.predict(s.fit, MODEL, TABLES) for s in cls.slots]
        filler = [cls.natural] * (lutcheck.JPEGS - 1 - len(cls.slots))
        cls.jpegs = [cls.natural, *(jpeg(p) for p in cls.predicted), *filler]

    def test_a_camera_that_renders_as_the_model_passes(self) -> None:
        camera = FakeCamera(self.jpegs)
        before = lutcheck.prepare(cam_of(camera), lutcheck.pack(self.slots))
        self.assertIn(camera.objects[3][0], {p.rsplit("/", 1)[-1] for p in before})
        camera.develop()  # RAW Data Edit → ART BKT, by hand
        got = lutcheck.collect(camera, before)
        self.assertEqual(len(got), lutcheck.JPEGS)
        pack = next(o[3] for o in camera.objects.values() if o[0] == "EPM2LOOK.BIN")
        self.assertEqual(pack, lutcheck.pack(self.slots))
        result = lutcheck.score(got, self.slots, LAYOUT, MODEL, TABLES, ACCURACY)
        self.assertTrue(result.passed, result)
        self.assertLess(result.natural, 0.5)
        self.assertIn("highlights", [r.id for r in result.slots[1].regions])

    def test_a_region_off_the_model_fails_and_is_named(self) -> None:
        off = self.predicted[0].copy()
        off[:, 0] = np.clip(off[:, 0] + 25, 0, 255)  # the camera's reds come out stronger than the model's
        jpegs = [self.natural, jpeg(off), *self.jpegs[2:]]
        result = lutcheck.score(jpegs, self.slots, LAYOUT, MODEL, TABLES, ACCURACY)
        self.assertFalse(result.passed)
        self.assertIn("All colors", result.slots[0].failed)
        self.assertEqual(result.slots[1].failed, ())

    def test_fewer_than_13_new_jpegs_stop_the_check(self) -> None:
        camera = FakeCamera(self.jpegs[:5])
        before = lutcheck.prepare(cam_of(camera), lutcheck.pack(self.slots))
        camera.develop()
        with self.assertRaises(lutcheck.CheckError):
            lutcheck.collect(camera, before)

    def test_another_white_balance_stops_the_check(self) -> None:
        natural = np.array(MODEL["patches"]["jpg"], float).reshape(-1, 3) * [1.08, 1.0, 0.9]
        with self.assertRaises(lutcheck.CheckError):
            lutcheck.score([jpeg(np.clip(natural, 0, 255)), *self.jpegs[1:]], self.slots, LAYOUT, MODEL, TABLES, ACCURACY)

    def test_a_card_whose_newest_picture_is_not_the_test_raw_is_refused_before_anything_is_written(self) -> None:
        camera = FakeCamera(self.jpegs, newest="P1010001.JPG")
        with self.assertRaises(lutcheck.CheckError):
            lutcheck.prepare(cam_of(camera), lutcheck.pack(self.slots))
        self.assertNotIn("EPM2LOOK.BIN", [o[0] for o in camera.objects.values()])
        self.assertEqual(camera.lines, [])

    def test_the_committed_test_fits_make_a_pack_of_12(self) -> None:
        slots = lutcheck.test_slots(LUTS, ROOT / "data" / "films" / "lut-check")
        self.assertEqual([s.art for s in slots], list(range(1, 13)))
        data = lutcheck.pack(slots)
        self.assertLessEqual(len(data), camlink.WRITABLE[0].most)
        self.assertTrue(all(len(s.name.encode()) <= 16 for s in slots))

    def test_the_evidence_lines_name_each_file_with_its_sha256(self) -> None:
        files = [(p.relative_to(ROOT).as_posix(), p) for p in lutcheck.checked_files()]
        lines = lutcheck.evidence(files, True, "commit abc1234")
        self.assertEqual(len(lines), len(lutcheck.CHECKED_MODULES))
        self.assertRegex(lines[0], r"^Tested: cli/src/epm2mod/camlink\.py [0-9a-f]{64} PASS commit abc1234$")


if __name__ == "__main__":
    unittest.main()
