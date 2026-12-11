"""shot2png.py [--video] DIR N OUT.png: one stop of a camera script that dumps the whole screen as a full screenshot (docs/dev/camera-scripts.md).
shot2png.py --selftest: the format code on made-up input (exit status 0 = pass).

It reads DIR/EPM2SnA.BIN and B (the display planes and palettes: grab2png.py), D (`file memdump` of the memory area
MENU_BG, 0xBE016000, 883,200 bytes: the decoded picture at 0, 640 x 480, and from 0xAC840 the buffer its JPEG file
was read to), and when they are there E (0xBD73E000, 3,145,728 bytes: the two video pages, 1024 x 768 pixels of 2
bytes, the shown part is 720 x 480 at 0, 0) and F (0x60505F40: word 0 is the shown page's address).

The picture behind the planes is taken (1) from the shown video page, the true pixels, when one of the known YCbCr
layouts gives a picture that is near the JPEG's, else (2) from the JPEG, decoded here and stretched to 720 x 480,
else (3) a flat gray (the emulator has no picture). The output's first line says which. The layout of the camera's
buffers is not known before a camera run (experiments/2026-12-08-screen-grab/NOTES.md section 6): the JPEG is the reference that picks it.
--video: for a stop with no fresh JPEG in part D (live view, playback), decode the shown video page as packed
YUYV, the layout the camera's mode screen stop of release14 run 1 had (difference 0.4); part D may be left out.
Part I (0xB7636200, 1 MiB, the memory area HIGH_ISO), when part F names an address in it: playback showed a
picture from there on the camera (guide-shots run 2, stop 3: 640 x 480, packed YUYV, 1,280 bytes a line, from
the named address), drawn into the display window that part F's words 8 and 11 give (480 x 540 there, centred).
shortcut: full-range BT.601 for every buffer, and a bilinear stretch in case 2; change them when a camera dump
shows another range or filter (the printed error of case 1 is the measure).
"""

import io
import os
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grab2png as G  # noqa: E402

JPEG_AT, PAGE, PAGES = 0xAC800, 0x180000, (0xBD73E000, 0xBD8BE000)
NEAR = 12.0   # mean absolute difference (0 to 255) under which a decoded buffer counts as the JPEG's picture


def rgb_of(y, cb, cr):
    y, cb, cr = y.astype(np.float32), cb.astype(np.float32) - 128, cr.astype(np.float32) - 128
    return np.clip(np.stack([y + 1.402 * cr, y - 0.344 * cb - 0.714 * cr, y + 1.772 * cb], axis=-1), 0, 255)


def layouts(rows, h):
    """Return (name, decoder) per candidate layout of a buffer of `rows` lines that holds a picture of h lines.

    A decoder takes (buf, stride, w, h).
    """
    out = []
    for name, (yi, ci, swap) in {"YUYV": (0, 1, 0), "YVYU": (0, 1, 1), "UYVY": (1, 0, 0), "VYUY": (1, 0, 1)}.items():
        def packed(buf, stride, w, h, yi=yi, ci=ci, swap=swap):
            a = np.frombuffer(buf, np.uint8, stride * 2 * h).reshape(h, stride, 2)[:, :w]
            c = (a[:, 0::2, ci], a[:, 1::2, ci])
            return rgb_of(a[:, :, yi], *(np.repeat(x, 2, axis=1) for x in (c[swap], c[1 - swap])))
        out.append(("packed " + name, packed))
    for start in sorted({rows, h}):   # the chroma plane after the buffer's last line, or after the picture's
        for swap in (0, 1):
            for v in (1, 2):
                def planar(buf, stride, w, h, start=start, swap=swap, v=v):
                    off = stride * start
                    y = np.frombuffer(buf, np.uint8, stride * h).reshape(h, stride)[:, :w]
                    c = np.frombuffer(buf, np.uint8, stride * (h // v), off).reshape(h // v, stride)[:, :w]
                    c = np.repeat(c, v, axis=0)
                    c = (c[:, 0::2], c[:, 1::2])
                    return rgb_of(y, *(np.repeat(x, 2, axis=1) for x in (c[swap], c[1 - swap])))
                out.append(("planar Y, then %s from line %d, 4:2:%d" % (("CbCr", "CrCb")[swap], start, (2, 0)[v - 1]), planar))
    return out


def best(buf, stride, w, h, rows, ref):
    """Return (error, layout name, picture) of the layout whose picture is nearest to ref."""
    found = []
    for name, dec in layouts(rows, h):
        try:
            pic = dec(buf, stride, w, h)
        except ValueError:   # the layout does not fit the buffer
            continue
        found.append((float(np.abs(pic - ref).mean()), name, pic))
    return min(found, key=lambda f: f[0])


def jpeg(area):
    """Return the JPEG file left in the MENU_BG dump as an RGB array, or None."""
    at = area.find(b"\xff\xd8\xff", JPEG_AT)
    if at < 0:
        return None
    return np.asarray(Image.open(io.BytesIO(area[at:])).convert("RGB"), np.float32)


def behind(area, video, shown):
    """Return (the 720 x 480 picture behind the planes or None, the lines that say where it came from)."""
    ref = jpeg(area)
    if ref is None:
        return None, ["picture: none (no JPEG in part D): a flat gray"]
    h, w = ref.shape[:2]
    says = ["JPEG in part D: %d x %d" % (w, h)]
    err, name, _ = best(area, (w + 31) & ~31, w, h, h, ref)
    says.append("decoded buffer in part D: nearest layout %s, mean difference %.1f%s" % (name, err, "" if err < NEAR else " (not understood)"))
    ref = np.asarray(Image.fromarray(ref.astype(np.uint8)).resize((G.W, G.H), Image.BILINEAR), np.float32)
    if video:
        pages = [PAGES.index(shown)] if shown in PAGES else [0, 1]
        err, name, pic, n = min(best(video[n * PAGE:(n + 1) * PAGE], 1024, G.W, G.H, 768, ref) + (n,) for n in pages)
        says.append("video page %d (%s): nearest layout %s, mean difference %.1f" % (n, "named by part F" if shown in PAGES else "part F names none: the nearer of the two", name, err))
        if err < NEAR:
            return pic, ["picture: the video page, as the screen shows it"] + says
    return ref, ["picture: the JPEG, stretched to 720 x 480 here (the video page is missing or not understood)"] + says


def video_page(video, shown):
    """Return the shown video page decoded as packed YUYV, and the line that says so."""
    n = PAGES.index(shown) if shown in PAGES else 0
    dec = dict(layouts(768, G.H))["packed YUYV"]
    return dec(video[n * PAGE:(n + 1) * PAGE], 1024, G.W, G.H), ["picture: video page %d (%s), packed YUYV (--video)" % (
        n, "named by part F" if shown in PAGES else "part F names none: page 0")]


HIGH_ISO, PART_I = 0xB7636200, 1048576


def high_iso(buf, shown, state):
    """Return the picture part F names inside part I, placed as the display shows it, and the line that says so."""
    at = shown - HIGH_ISO
    if not 0 <= at <= len(buf) - 1280 * 480:
        return None, []
    a = np.frombuffer(buf, np.uint8, 1280 * 480, at).reshape(480, 640, 2)
    c = a[:, :, 1]
    pic = rgb_of(a[:, :, 0], np.repeat(c[:, 0::2], 2, axis=1), np.repeat(c[:, 1::2], 2, axis=1))
    h, w = (struct.unpack_from("<I", state, 32)[0] >> 16) & 0xFFFF, struct.unpack_from("<I", state, 32)[0] & 0xFFFF
    h, w = (h, w) if 0 < w <= G.W and 0 < h <= G.H else (G.H, G.W)
    out = np.zeros((G.H, G.W, 3), np.float32)
    x, y = (G.W - w) // 2, (G.H - h) // 2
    out[y:y + h, x:x + w] = np.asarray(Image.fromarray(pic.astype(np.uint8)).resize((w, h), Image.BILINEAR), np.float32)
    return out, ["picture: part I at 0x%08X, 640 x 480 packed YUYV, shown %d x %d at %d, %d" % (shown, w, h, x, y)]


def shot(folder, n, out, video_only=False):
    def part(letter, need=True):
        path = os.path.join(folder, "EPM2S%s%s.BIN" % (n, letter))
        if not need and not os.path.exists(path):
            return b""
        return open(path, "rb").read()
    planes, pals, area, video, state = part("A"), part("B"), part("D", not video_only), part("E", False), part("F", False)
    shown = struct.unpack_from("<I", state)[0] if len(state) >= 4 else 0
    pic, says = high_iso(part("I", False), shown, state)
    if pic is None:
        pic, says = video_page(video, shown) if video_only and video else behind(area, video, shown)
    pal8, pal4b = G.colors(struct.unpack_from("<128I", pals, 0)), G.colors(struct.unpack_from("<16I", pals, 512))
    back = [176, 176, 176] if pic is None else pic.astype(np.uint8).reshape(-1, 3).tolist()
    rgb, frames = G.page(planes, pal8, pal4b, 0, back)
    other = G.page(planes, pal8, pal4b, 1, back)[0]
    with open(out, "wb") as fh:
        fh.write(G.png(rgb))
    if other != rgb:
        says.append("the planes' second page differs from the first, which this picture shows")
    if frames:
        says.append("%d frame-plane pixels drawn magenta" % frames)
    print("\n".join([out] + says))


def selftest():
    """Check the JPEG search, every layout's decoder and the page choice on made-up buffers."""
    y, x = np.mgrid[0:480, 0:640]
    src = np.stack([x * 255 // 639, y * 255 // 479, (x // 80 + y // 80) % 2 * 200], axis=-1).astype(np.uint8)
    file = io.BytesIO()
    Image.fromarray(src).save(file, "JPEG", quality=95, subsampling=1)
    area = bytearray(883200)
    area[0xAC840 + 0x1A0:0xAC840 + 0x1A0 + len(file.getvalue())] = file.getvalue()   # as read from a flash address that ends in 0x1A0
    ref640 = jpeg(bytes(area))
    assert ref640 is not None and ref640.shape == (480, 640, 3)
    ref720 = np.asarray(Image.fromarray(ref640.astype(np.uint8)).resize((720, 480), Image.BILINEAR))

    def ycc(rgb):
        r, g, b = (rgb[..., i].astype(np.float32) for i in range(3))
        yy = 0.299 * r + 0.587 * g + 0.114 * b
        return [np.clip(v, 0, 255).astype(np.uint8) for v in (yy, 128 + (b - yy) / 1.772, 128 + (r - yy) / 1.402)]

    def build(rgb, stride, rows, kind):   # the encoders, written apart from the decoders
        h, w = rgb.shape[:2]
        yy, cb, cr = ycc(rgb)
        cb, cr = cb[:, 0::2], cr[:, 0::2]
        buf = np.zeros(stride * rows * 2, np.uint8)
        if kind in ("YUYV", "UYVY"):
            a = buf[:stride * 2 * h].reshape(h, stride, 2)
            a[:, :w, 0 if kind == "YUYV" else 1] = yy
            a[:, 0:w:2, 1 if kind == "YUYV" else 0] = cb
            a[:, 1:w:2, 1 if kind == "YUYV" else 0] = cr
        else:   # "planar": Y, then CbCr pairs after the buffer's lines
            buf[:stride * h].reshape(h, stride)[:, :w] = yy
            c = buf[stride * rows:stride * rows + stride * h].reshape(h, stride)
            c[:, 0:w:2], c[:, 1:w:2] = cb, cr
        return buf.tobytes()

    for kind, want in (("YUYV", "packed YUYV%s"), ("UYVY", "packed UYVY%s"), ("planar", "planar Y, then CbCr from line %d, 4:2:2")):
        area[:640 * 480 * 2] = build(ref640.astype(np.uint8), 640, 480, kind)
        for page in (0, 1):
            video = bytearray(2 * PAGE)
            video[page * PAGE:(page + 1) * PAGE] = build(ref720, 1024, 768, kind)
            for shown in (PAGES[page], 0):
                pic, says = behind(bytes(area), bytes(video), shown)
                text = "\n".join(says)
                assert says[0].startswith("picture: the video page"), text
                lines = ["nearest layout " + (want % v if "%d" in want else want % "") + "," for v in (480, 768)]
                assert "video page %d" % page in text and lines[0] in says[2] and lines[1] in says[3], text
                assert np.abs(pic - ref720).mean() < 3, text
    pic, says = behind(bytes(area), b"", 0)                 # no part E: the JPEG
    assert says[0].startswith("picture: the JPEG") and np.abs(pic - ref720).max() == 0
    pic, says = behind(bytes(area), bytes(2 * PAGE), PAGES[0])   # a video page that holds no picture: the JPEG
    assert says[0].startswith("picture: the JPEG"), says
    assert behind(bytes(883200), b"", 0)[0] is None          # the emulator's dump: no picture
    src = np.asarray(Image.fromarray(ref640.astype(np.uint8)), np.float32)
    part_i = bytearray(PART_I)
    part_i[0x40:0x40 + 1280 * 480] = build(src.astype(np.uint8), 640, 480, "YUYV")[:1280 * 480]
    state = bytearray(512)
    struct.pack_into("<I", state, 0, HIGH_ISO + 0x40)
    struct.pack_into("<I", state, 32, 480 << 16 | 540)
    pic, says = high_iso(bytes(part_i), HIGH_ISO + 0x40, bytes(state))
    want = np.asarray(Image.fromarray(src.astype(np.uint8)).resize((540, 480), Image.BILINEAR), np.float32)
    assert says and np.abs(pic[:, 90:630] - want).mean() < 3 and pic[:, :90].max() == 0, says
    assert high_iso(bytes(part_i), PAGES[0], bytes(state))[0] is None   # F names a video page: not part I
    print("selftest: pass")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv) == 4:
        shot(*sys.argv[1:])
    elif len(sys.argv) == 5 and sys.argv[1] == "--video":
        shot(*sys.argv[2:], video_only=True)
    else:
        sys.exit(__doc__)
