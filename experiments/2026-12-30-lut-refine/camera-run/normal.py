"""The normal RAW: colours in the shares of a photographer's pictures. It scores a model and fits none.

    python normal.py KIT DONOR PHOTOS SPECTRA SCENES     writes KIT/normal.ORF, KIT/normal.npz, KIT/normal-sheet.png, KIT/normal.json

PHOTOS: a folder of E-PM2 RAWs. SCENES: a local file {"RAW name": ["scene", "outdoor" | "indoor" | "night"]}: photos of one place are one
scene, and each scene of a group gives equally many colours. SPECTRA: a folder with nist.txt (Reference Data Set of Human Skin Reflectance,
NIST, doi 10.18434/M38597, a US government work) and usgs.zip (ASCIIdata_splib07a.zip of the USGS Spectral Library Version 7, public
domain, doi 10.5066/F7RR1WDJ). Needs the packages colour-science and scipy.

The RAW holds colours only: no part of a photo, no name, no place. Neither it nor SCENES goes into git; normal.json has counts and
statistics by group."""
import csv, hashlib, io, json, struct, sys, zipfile
from pathlib import Path
import numpy as np
import colour
from PIL import Image, ImageDraw
import cover, orf
from epm2mod import lutfit as lf

PATCH, SEED, GRAY = 48, 20261232, 264.0                  # GRAY: an 18 % gray in white-balanced sensor units (fit_look.V_GRAY)
SHARES = {"skin": .20, "foliage": .15, "sky and water": .15, "neutrals": .15, "warm indoor light": .10, "night": .10, "other": .15}
HUES = {"red": (345, 45), "orange": (45, 75), "yellow": (75, 100), "yellow-green": (100, 135), "green": (135, 180), "cyan and blue": (180, 285), "purple": (285, 345)}
NM = np.arange(400, 701, 5)
MINV = np.linalg.inv(np.array(lf.M5300).reshape(3, 3))
rng = np.random.default_rng(SEED)
lab = lambda u: cover.lab(np.clip(u, 0, orf.UMAX))


# ---- photos ----
def as_shot(path):
    """The red and blue multipliers of the camera's white balance (Olympus ImageProcessing tag 0x0100)."""
    import subprocess
    r, b, *_ = map(int, subprocess.run(["exiftool", "-s3", "-WB_RBLevels", path], capture_output=True, text=True, check=True).stdout.split())
    return np.array([r / 256, 1, b / 256])


def blocks(path):
    """The mean of each uniform 16 x 16 px block, white-balanced as shot: not clipped, not noise, not an edge."""
    raw = orf.read_raw(path).astype(float) - orf.BLACK
    q = np.stack([raw[0::2, 0::2], (raw[0::2, 1::2] + raw[1::2, 0::2]) / 2, raw[1::2, 1::2]], -1); h, w = q.shape[0] // 8 * 8, q.shape[1] // 8 * 8
    q = q[:h, :w].reshape(h // 8, 8, w // 8, 8, 3); mean, sd = q.mean((1, 3)).reshape(-1, 3), q.std((1, 3)).reshape(-1, 3)
    ok = (q.max((1, 3)).reshape(-1, 3) < 3600).all(1) & (mean[:, 1] > 12) & (sd / np.maximum(mean, 25) < .12).all(1)
    u = mean[ok] * as_shot(path); return u[(u < orf.UMAX).all(1)]


def photo_groups(folder, scenes):
    """{group: {scene: colours}}: skin is never taken from photos."""
    out = {g: {} for g in SHARES}
    for name, (scene, light) in scenes.items():
        u = blocks(Path(folder) / name); c = lab(u); C, h = np.hypot(c[:, 1], c[:, 2]), np.degrees(np.arctan2(c[:, 2], c[:, 1])) % 360
        if light != "outdoor": parts = {"night" if light == "night" else "warm indoor light": np.ones(len(u), bool)}
        else:
            leaf, blue, gray = (C >= 10) & (h > 95) & (h < 170), (C >= 8) & (h > 200) & (h < 290), C < 8
            parts = {"foliage": leaf, "sky and water": blue, "neutrals": gray, "other": ~(leaf | blue | gray)}
        for g, at in parts.items():
            if at.sum() >= 200: out[g].setdefault(scene, []).append(u[at])
    return {g: {s: np.concatenate(v) for s, v in d.items()} for g, d in out.items()}


# ---- spectra ----
def skin_spectra(path):
    """NIST's 100 subjects, and darker skin than theirs, because their L* ends at 43 and few are below 60: the darkest quarter behind an
    absorption exp(-depth (nm / 550)^power). Depths and powers are set so that a* and b* follow the medians by L* of 15,000 measured
    records of the International Skin Spectra Archive (doi 10.6084/m9.figshare.28228571; its page names no license, so no spectrum of it
    is used). Melanin's own law, steeper in wavelength, gives a chroma twice as high as measured skin has."""
    r = list(csv.reader(open(path, encoding="latin1"))); top = next(i for i, x in enumerate(r) if x[0].startswith("Wavelength")); at = [i for i, x in enumerate(r[top]) if x == "Average"]
    d = np.array([[float(x[0]), *(float(x[i]) for i in at)] for x in r[top + 1:] if x[0].strip()])
    R = np.array([np.interp(NM, d[:, 0], d[:, i]) for i in range(1, d.shape[1])]); dark = R[np.argsort(R[:, (NM > 530) & (NM < 570)].mean(1))[:25]]
    return np.concatenate([R, *(dark * np.exp(-depth * (NM / 550.0) ** power) for depth, power in ((.3, -.9), (.6, -.8), (.9, -.5), (1.2, 0), (1.5, .2)))])


def usgs(path):
    """{chapter: spectra} of the ASD measurements."""
    z = zipfile.ZipFile(path); num = lambda n: np.array([float(x) for x in z.read(n).decode("latin1").split("\n")[1:] if x.strip()])
    x = num(next(n for n in z.namelist() if "Wavelengths_ASD" in n)) * 1000; out = {}
    for n in z.namelist():
        if n.endswith("AREF.txt") and "/Chapter" in n and len(v := num(n)) == len(x):
            at = np.interp([*NM, 800], x, v)
            if at.min() > 0 and at.max() <= 1.2: out.setdefault(n.split("Chapter")[1][0], []).append(at)
    return {k: np.array(v) for k, v in out.items()}


def light(name): return colour.SDS_ILLUMINANTS[name].copy().align(colour.SpectralShape(400, 700, 5)).values
_cmf = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"].copy().align(colour.SpectralShape(400, 700, 5)).values
_xyz2rgb = np.array([[3.2406, -1.5372, -.4986], [-.9689, 1.8758, .0415], [.0557, -.2040, 1.0570]])


def rendered(R, ev, lights, balance=1.0):
    """Sensor values of reflectances under a light, each at its exposure (EV against an 18 % gray at the usual place). ``balance``: 1 takes the
    light's whole colour away, less leaves some of it. The colour comes from the CIE observer and the inverse of the camera's 5300 K matrix."""
    out = np.zeros((len(R), 3)); pick = rng.integers(0, len(lights), len(R))
    for i, n in enumerate(lights):
        E = light(n); rgb = (R[:, :len(NM)] * E) @ _cmf @ _xyz2rgb.T; white = E @ _cmf @ _xyz2rgb.T
        out[pick == i] = (rgb / (white ** balance * white[1] ** (1 - balance)))[pick == i]
    return (out / .18 * GRAY * 2.0 ** np.asarray(ev)[:, None]) @ MINV.T


def valid(u): return u[((u >= 0) & (u < orf.UMAX)).all(1)]
def exposure(n, mean=0, sd=.8): return np.clip(rng.normal(mean, sd, n), -4, 2)
def draw(a, n): return a[rng.choice(len(a), n, replace=len(a) < n)]
def even_by_lightness(u, n):
    """n colours, equally many in each step of 5 L*."""
    b = (lab(u)[:, 0] // 5).astype(int); steps = np.unique(b); return np.concatenate([draw(u[b == s], n // len(steps) + 1) for s in steps])[rng.permutation((n // len(steps) + 1) * len(steps))[:n]]


def spectra_groups(folder):
    """{group: a function that gives n colours}."""
    skin = skin_spectra(Path(folder) / "nist.txt"); lib = usgs(Path(folder) / "usgs.zip"); V = lib["V"]
    seen = V[:, :len(NM)]; g, r, nir = seen[:, (NM > 540) & (NM < 560)].mean(1), seen[:, (NM > 660) & (NM < 680)].mean(1), V[:, -1]
    leaf = V[(g > 1.15 * r) & (nir > 3 * r)]                 # living leaves: green over red, and the near-infrared step
    things = np.concatenate([lib["A"], lib["S"], V[~((g > 1.15 * r) & (nir > 3 * r))]])[:, :len(NM)]
    day = ["D50", "D55", "D65", "D75"]
    base = rendered(things, np.zeros(len(things)), ["D65"]); flat = np.hypot(*lab(np.clip(base, 0, orf.UMAX))[:, 1:].T) < 8
    def make(R, ev, lights, balance=lambda: 1.0):
        def colours(n):
            out = []
            while sum(map(len, out)) < n: out.append(valid(rendered(draw(R, 4 * n), ev(4 * n), lights, balance())))
            return rng.permutation(np.concatenate(out))[:n]
        return colours
    # each step of 4 L* of skin equally often, from the darkest that ISSA measured in number (L* 25) to the lightest
    E = light("D65"); tone = 116 * np.cbrt((skin * E) @ _cmf[:, 1] / (E @ _cmf[:, 1])) - 16; skin, tone = skin[tone >= 25], tone[tone >= 25]; steps = (tone // 4).astype(int); weight = 1 / np.bincount(steps)[steps]; even_skin = skin[rng.choice(len(skin), 20000, p=weight / weight.sum())]
    print("spectra: skin", len(skin), "living leaves", len(leaf), "materials, soils and dry plants", len(things), "of them near-neutral", int(flat.sum()))
    print("skin tones, CIE L* from", tone.min().round(), "to", tone.max().round(), "in steps", np.bincount(steps)[steps.min():])
    def faces(n):
        """Skin as photos expose it: 70 % within a stop of correct for that tone, 25 % one to two stops off, 5 % two to two and a half."""
        out, off = [], np.concatenate([rng.uniform(0, 1, n - round(.25 * n) - round(.05 * n)), rng.uniform(1, 2, round(.25 * n)), rng.uniform(2, 2.5, round(.05 * n))])
        for ev, R in zip(off, draw(even_skin, n)):
            at = [*day, *day, "A", "FL11"][rng.integers(10)]; b = rng.uniform(.8, 1)
            tries = [valid(rendered(R[None], [e], [at], b)) for e in (ev * rng.choice([-1, 1]), -ev, ev)]; out.append(next(t for t in tries if len(t)))   # over by so much that it clips: under by as much
        return np.concatenate(out)
    return {"skin": faces, "foliage": make(leaf, exposure, day), "neutrals": make(things[flat], exposure, day),
            "warm indoor light": make(np.concatenate([things, draw(skin, 60)]), lambda n: exposure(n, -.5, .9), ["A", "A", "LED-B1", "FL12"], lambda: rng.uniform(.5, .85)),
            "night": make(things, lambda n: exposure(n, -2.7, .9), ["A", "LED-B1", "HP1"], lambda: rng.uniform(.3, .8)), "other": make(things[~flat], exposure, day)}


def choose(n, photos, scenes, spectra):
    """n colours with their group, and how many come from photos: half of a group, or all of sky and water."""
    pho, spe = photo_groups(photos, scenes), spectra_groups(spectra); U, G, count = [], [], {}
    for k, (g, share) in enumerate(SHARES.items()):
        want = round(n * share) if g != "other" else n - sum(map(len, U)); scenes_ = pho[g]; from_photos = 0 if not scenes_ else want if g not in spe else want // 2
        parts = []
        for i, s in enumerate(scenes_): parts.append(even_by_lightness(scenes_[s], from_photos // len(scenes_) + (i < from_photos % len(scenes_))))
        if want > from_photos: parts.append(spe[g](want - from_photos))
        u = np.concatenate(parts); U.append(u); G.append(np.full(len(u), k)); count[g] = dict(colours=len(u), from_photos=from_photos, scenes=len(scenes_))
    return np.concatenate(U), np.concatenate(G), count


def sheet(path, u, group, info):
    """The colours as Natural shows them, by group, light to dark."""
    cell, per = 11, 110; rows = [int(np.ceil((group == k).sum() / per)) for k in range(len(SHARES))]; im = Image.new("RGB", (per * cell + 20, sum(r * cell + 46 for r in rows) + 10), (119, 119, 119)); d = ImageDraw.Draw(im); y = 6
    for k, g in enumerate(SHARES):
        i = info[g]; d.text((10, y), f"{g}: {i['colours']} colours, {i['from_photos']} from photos of {i['scenes']} scenes, {i['colours'] - i['from_photos']} from measured reflectances", fill="white", font_size=15)
        d.text((10, y + 19), f"L* {i['L']}   chroma {i['C']}   (5, 50, 95 %)   hue: {', '.join(f'{k} {v:.0%}' for k, v in i['hue'].items() if v >= .005)}", fill="white", font_size=13)
        v = u[group == k]; c = np.clip(cover.natural(v), 0, 255).astype(int); c = c[np.argsort(-lab(v)[:, 0])]; y += 38
        for n, x in enumerate(c): d.rectangle((10 + n % per * cell, y + n // per * cell, 9 + (n % per + 1) * cell, y + (n // per + 1) * cell - 1), fill=tuple(x))
        y += rows[k] * cell + 8
    im.save(path)


if __name__ == "__main__":
    kit, donor, photos, spectra = map(Path, sys.argv[1:5]); scenes = json.loads(Path(sys.argv[5]).read_text())
    nr, nc, markers, inner, border = orf.cells(PATCH); u, group, info = choose(len(inner), photos, scenes, spectra)
    raw = np.clip(np.round(u / orf.WB), 0, orf.UMAX).astype(int); u = raw * orf.WB; c = lab(u)
    for k, g in enumerate(SHARES):
        x = c[group == k]; C, h = np.hypot(x[:, 1], x[:, 2]), np.degrees(np.arctan2(x[:, 2], x[:, 1])) % 360; pc = lambda v: [int(round(t)) for t in np.percentile(v, (5, 50, 95))]
        info[g] |= dict(L=pc(x[:, 0]), C=pc(C), hue={n: round(float((((h[C >= 5] - a) % 360) < (b - a) % 360).mean()), 2) for n, (a, b) in HUES.items()})
    order = orf.colour_order(c); red = np.round(np.array([3600, 150, 150]) / orf.WB).astype(int); black = (markers.sum(1) // 8) % 2 == 1
    pos = np.concatenate([markers, inner, border]); R = np.concatenate([np.where(black[:, None], 0, orf.WHITE), raw[order], np.tile(red, (len(border), 1))])
    kind = np.concatenate([np.full(len(markers), 20), 40 + group[order], np.full(len(border), 29)])       # 40 + the group's number
    orf.write(kit / "normal.ORF", donor, PATCH, pos, R)
    np.savez_compressed(kit / "normal.npz", pos=pos, raw_rgb=R, kind=kind, sid=np.full(len(pos), -1), P=PATCH, X0=orf.X0, Y0=orf.Y0, NC=nc, NR=nr, WB=orf.WB, M=np.array(lf.M5300).reshape(3, 3))
    share, idle = orf.scene_stats(R); info["file"] = dict(sha256=hashlib.sha256((kit / "normal.ORF").read_bytes()).hexdigest(), colours_sha256=hashlib.sha256(np.concatenate([R, kind[:, None], pos], 1).astype("<i4").tobytes()).hexdigest(), scene_stage_idle=idle, patches=len(inner))
    (kit / "normal.json").write_text(json.dumps(info, indent=1)); sheet(kit / "normal-sheet.png", u, group, info); print(json.dumps(info, indent=0))
