"""Side-by-side images for the visual check: the owner's photos next to the renders (preprint/views.py output),
and R1's overlays: the model's back drawn to scale on the head-on photo 7a7ee9fb and on acb2199f.
Run: uv run --with pillow python preprint/compare.py RENDER_DIR PHOTO_DIR. Writes preprint/compare_*.png."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
R, P = Path(sys.argv[1]), Path(sys.argv[2])
p = json.loads((HERE / "results.json").read_text())["params"]
# photo 7a7ee9fb (black body): the back seen head-on; scale from the body outline (109.8 mm = 1745 px), right edge x 1907,
# bottom y 1300. Its right edge reads about 2 mm short of the end (PLAN.md, "OK, measured"), so OK sits right of the drawing.
# photo acb2199f (silver body), turned upright: 15.6 px/mm from the 15.2 mm arrow ring, right end x 511, bottom y 1205.
SHOTS = {"7a7ee9fb": (15.9, 1907, 1300, 0), "acb2199f": (15.6, 511, 1205, -90)}


def overlay(photo: str) -> Image.Image:
    S, XR, YB, turn = SHOTS[photo]
    im = Image.open(P / f"{photo}-image.jpg").convert("RGB").rotate(turn, expand=True)

    def px(x_src: float, z_cam: float) -> tuple[float, float]:
        """Source X (+X = the right end) and Z above the camera bottom to photo pixels (seen from the back: right end right)."""
        return XR - (p["cam_right"] - x_src) * S, YB - z_cam * S

    d = ImageDraw.Draw(im)
    red = (255, 40, 40)
    d.rectangle([*px(-p["cam_left"], p["cam_h"]), *px(p["cam_right"], 0)], outline=red, width=4)
    w, h = p["lcd_w"], p["lcd_h"]
    d.rectangle([*px(p["lcd_cx"] - w / 2, p["lcd_cz"] + h / 2), *px(p["lcd_cx"] + w / 2, p["lcd_cz"] - h / 2)], outline=red, width=4)
    for name, (x, _, z) in p["btn"].items():
        if name in ("Fn", "shutter"):
            continue
        cx, cy = px(x, z - p["cam_z"])
        r = 2.5 * S if not name.startswith("arrow") else 0.8 * S
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=red, width=4)
    cx, cy = px(p["ok_x"], p["ok_z"])
    for r in (7.6 * S, 2.7 * S):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(40, 255, 40), width=4)
    d.text((40, 40), f"red/green: the model's body, screen, buttons and arrow pad, drawn at {S} px/mm on photo {photo}", fill=(255, 255, 255))
    return im


def pair(photo: Image.Image, render: Image.Image, title: str) -> Image.Image:
    hgt = 700
    a = photo.resize((int(photo.width * hgt / photo.height), hgt))
    b = render.resize((int(render.width * hgt / render.height), hgt))
    out = Image.new("RGB", (a.width + b.width + 20, hgt + 40), "white")
    out.paste(a, (0, 40))
    out.paste(b, (a.width + 20, 40))
    ImageDraw.Draw(out).text((10, 10), title, fill=(0, 0, 0))
    return out


ov = overlay("7a7ee9fb")
ov.save(HERE / "compare_r1_overlay.png")
overlay("acb2199f").save(HERE / "compare_r1_overlay_acb.png")
jobs = [("back", ov, "view_back_close_cam.png", "back: owner photo 7a7ee9fb with the model drawn on it | model, camera and what sits on it"),
        ("top", Image.open(P / "ae37085e-image.jpg").rotate(90, expand=True), "view_top_cam.png",
         "top: owner photo ae37085e (turned so the lens points down) | model from above"),
        ("front", Image.open(P / "50eb57e0-image.jpg").rotate(90, expand=True), "view_front.png", "front: owner photo 50eb57e0 | model from the front"),
        ("side", Image.open(P / "b6bb6760-image.jpg"), "view_right.png", "right end: owner photo b6bb6760 (top, right end) | model from the right end"),
        ("three_quarter", Image.open(P / "7645d447-image.jpg"), "view_three_quarter.png", "3/4: owner photo 7645d447 | model from behind, right, above")]
for name, photo, render, title in jobs:
    pair(photo, Image.open(R / render), title).save(HERE / f"compare_{name}.png")
    print(HERE / f"compare_{name}.png")
