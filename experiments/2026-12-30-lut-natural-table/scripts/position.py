"""Where Natural's 12-region table acts in the camera's color stages, and the constants of the model with the table on.

    python position.py ROOT KIT RUN          compare the positions and the rounding rules

Data: camera JPEGs that exist. With the table: the 24 films K01 to K24 and ART2 of the calibration run (2026-11-20), the 31 film simulations
of the confirmation round (CA, CB, CC), and Natural in the 25 coverage RAWs of 2026-12-30. Needs PyTorch; the GPU is used when there is one."""
import json, sys
from pathlib import Path
import numpy as np
import torch

HERE = Path(__file__).resolve(); ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / "cli/src"), str(ROOT / "experiments/2026-12-30-lut-refine/camera-run"), str(ROOT / "experiments/2026-11-20-twelve-region/scripts")]
import fit_model as fm, new_model  # noqa: E402
import tables as twelve  # noqa: E402
from epm2mod import container, lutfit as lf  # noqa: E402
from epm2mod.looks import lookfile  # noqa: E402
T, DEV = fm.T, fm.DEV
G0 = 282.0                                                  # Natural's gain


class Regions:
    """The table as tensors, for the records that are on."""
    def __init__(self, data):
        t = twelve.decode(data); self.recs = [(i // 6, r["win"].tolist(), r["ms"].tolist(), r["eff"].tolist(), T(r["curves"])) for i, r in enumerate(t["recs"]) if t["mask"] >> i & 1]


def curve(c, p):
    i = (p.detach() // 16).long().clamp(0, 15); return (c[..., 0][i] + c[..., 1][i] * (p - 16 * i) / 16) / 64


def regions(tab, y, cb, cr, kc=4.0, ky=4.0, whole=False, turn0=0.13, every=False):
    """The 12-region stage (experiments/2026-12-30-raw-edit-hsl/scripts/hsl.py, `stage`) on tensors; cb and cr without 128."""
    C, h = torch.hypot(cb, cr), torch.rad2deg(torch.atan2(cr, cb)) + turn0; q = torch.floor if whole else (lambda v: v); zero = torch.zeros_like(y); dh, ds, dl = zero, zero, zero; taken = [torch.zeros_like(y, dtype=torch.bool) for _ in range(2)]
    for g, win, ms, eff, c in tab.recs:
        def at(v, k, around=False):
            d = torch.remainder((v - win[k][0]), 32768.) if around else v - win[k][0]; p = d * ms[k][0] / 2.0 ** ms[k][1]; return q(p), (d >= 0) & ((d <= win[k][1]) | (win[k][1] == 0)) & (p < 256)
        ph, ih = at(h * twelve.DEG, 0, True); pc, ic = at(C * kc, 1); py, iy = at(y * ky, 2); on = ih & ic & iy; use = on if every else on & ~taken[g]; taken[g] = taken[g] | on
        wy = torch.where(use, curve(c[5], py), zero); t = curve(c[1], ph) * curve(c[4], pc) * wy * eff[0] / twelve.DEG
        ph2, i2 = at((h + t) * twelve.DEG, 0, True); dh = dh + t; ds = ds + curve(c[0], ph) * curve(c[3], pc) * wy * eff[1] / 4; dl = dl + torch.where(i2, curve(c[6], ph2), zero) * curve(c[2], pc) * wy * eff[2] / 4
    C2, a = (C + ds).clamp(min=0), torch.deg2rad(h - turn0 + dh); return y + dl, C2 * torch.cos(a), C2 * torch.sin(a)


def render(const, st, u, tab=None, where="before gain", **kw):
    """fit_model.render with the table. ``where``: before gain, after gain (before the limit), after fade, after curves."""
    v = torch.einsum("sij,snj->sni", st.P, u); m, o = torch.sort(v, dim=-1, descending=True, stable=True)
    sec = torch.tensor([[0, 3, 5], [3, 0, 4], [5, 4, 0]], device=DEV); xv = const["xv"].reshape(6, 2, 3)
    for k, w in ((o[..., 0], m[..., 0] - m[..., 1]), (sec[o[..., 0], o[..., 1]], m[..., 1] - m[..., 2])):
        v = v + w[..., None] * (torch.gather(st.S, 1, k)[..., None] * xv[k, 0] + torch.gather(st.H, 1, k)[..., None] * xv[k, 1])
    n = len(v); one = lambda t: t[None].expand(n, -1); b = torch.stack([fm.odd(st.G[:, i], fm.odd(one(const["base"]), const["K"] * v[..., i], True), True) / 4 for i in range(3)], -1); y = b @ T(fm.LUMA)
    g0 = const.get("g0", T(G0)) * const["spg"]; s = st.gain * const["spg"]; lim = const["clamp"]; clamp = lambda c: torch.minimum(torch.maximum(c, -lim), lim); step = lambda *x: regions(tab, *x, **kw)
    cb, cr = .564 * g0 * (b[..., 2] - y), .713 * g0 * (b[..., 0] - y)
    if tab and where == "before gain": y, cb, cr = step(y, cb, cr)
    cb, cr = cb * s / g0, cr * s / g0
    if tab and where == "after gain": y, cb, cr = step(y, cb, cr)
    cb, cr = clamp(cb), clamp(cr); fade = 1.0
    if "fade" in const: f0, f1 = const["fade"]; fade = 1 - (1 - f1) * ((b.max(-1).values - f0) / (256 - f0)).clamp(0, 1)
    cb, cr = cb * fade, cr * fade; y = fm.table(one(const["ident"]), y.clamp(min=0)) / 4 + const.get("dy", 0.0)
    if tab and where == "after fade": y, cb, cr = step(y, cb, cr)
    cb, cr = fm.chroma(128 + cb, st.c["cb"]), fm.chroma(128 + cr, st.c["cr"])
    if tab and where == "after curves": y, cb, cr = step(y, cb - 128, cr - 128); cb, cr = cb + 128, cr + 128
    return torch.stack(fm.ycc2rgb(y, cb, cr), -1).clamp(0, 255)


def stages(look):
    """A record of a look pack as the fitter's stages."""
    c = np.frombuffer(look.chroma, np.uint8).astype(float); cb, cr = dict(x=c[:16], y=c[16:32], s=c[32:49]), dict(x=c[49:65], y=c[65:81], s=np.append(c[81:97], c[96]))
    return dict(G=np.array(look.curves, float), gain=look.gain, S=look.saturation, H=look.hue, P=np.array(lf.renormalise(list(look.matrix))) / 128, cb=cb, cr=cr)


def pack(path): return {k.slot + 1: k for k in lookfile.unpack(Path(path).read_bytes())}


def natural():
    c = lf.quantise(lf.XK.tolist()); return dict(G=np.tile(np.arange(1024.), (3, 1)), gain=282, S=[0] * 6, H=[0] * 6, P=np.array([lf.rint(v * 128) for v in lf.M5300]) / 128, cb=c, cr=c)


def readings(kit, run):
    """[(set, name, stages, u, rgb, kind, table on)] of the camera."""
    out = []; good = lambda z: np.isfinite(z["jpg"]).all(1) & (z["spread"] < 3) & (z["kind"] != 0)
    for f in range(1, 5):
        look = pack(ROOT / f"build/calib/EPM2LOOK-{f}.BIN")
        for art in (1, 2, *range(7, 13)):
            for raw in "TA":
                z = np.load(ROOT / f"experiments/2026-11-20-model-calibration/out/readings/f{f}/{raw}_ART{art}.npz"); ok = good(z); out.append(("pair" if art < 3 else "K", f"f{f} ART{art} {raw}", stages(look[art]), z["u"][ok], z["jpg"][ok], z["kind"][ok], art != 1))
    mock = ROOT / "experiments/2026-11-09-film-portra/out/mock"
    for p in "ABC":
        listing = json.loads((ROOT / f"build/films-confirm/{p}.json").read_text()); names = {k.slot + 1: k for k in lookfile.unpack(next((ROOT / f"build/films-confirm/{p}").glob("*.BIN")).read_bytes())}
        for art, id_ in films(listing).items():
            if art not in names or not isinstance(names[art], lookfile.ColourLook): continue
            for tag, on in ((f"C{p}_", True), ("OFF_", False)):
                f = mock / f"read_{tag}{id_}.npz"
                if f.exists() and id_ != "double-x": z = np.load(f); ok = good(z); out.append(("film", f"{id_} {'on' if on else 'off'}", stages(names[art]), z["u"][ok], z["jpg"][ok], z["kind"][ok], on))
    for b in range(25):
        f = run / f"cover-{b:02d}.npz"
        if f.exists():
            L = np.load(kit / f"cover-{b:02d}.npz"); rgb = np.load(f)["rgb"][0]; ok = (L["kind"] >= 21) & (L["kind"] <= 27) & np.isfinite(rgb).all(1); out.append(("Natural", f"cover-{b:02d}", natural(), (L["raw_rgb"] * L["WB"])[ok], rgb[ok], L["kind"][ok], True))
    return out


def films(listing):
    """{ART entry: catalogue id} of a list of a look pack."""
    cat = {x["id"]: x for x in json.loads((ROOT / "data/films/catalogue.json").read_text())["films"]}; out = {}
    rows = listing["looks"] if isinstance(listing, dict) else listing
    for r in rows:
        art = lookfile.MENU_ENTRIES.index(r["entry"]) + 1; key = r.get("film") or r.get("id") or r["name"]; norm = lambda s: s.lower().replace(" ", "-"); hit = [i for i, x in cat.items() if key in (i, x.get("name"), x.get("menu_name")) or norm(key) == i or r.get("fit") == x.get("fit")]
        if hit: out[art] = hit[0]
        else: print("no id for", r)
    return out


def consts(which, old):
    if which == "shipped": return old
    M = new_model.MODEL; return {**old, "xv": T(M["Xv"]), "K": T(M["K"]), "spg": T(M["satPerGain"]), "clamp": T(M["clamp"]), "fade": T([M["fadeFrom"], M["fadeTo"]]), "dy": T(M["lumaOffset"])}


def error(const, tab, rows, **kw):
    """Mean dE2000 per set, on and off."""
    got = {}
    for set_, name, st, u, rgb, kind, on in rows:
        p = render(const, fm.Settings([st]), T(u)[None], tab if on else None, **kw)[0].cpu().numpy(); inside = (rgb > 2).all(1) & (rgb < 253).all(1); d = fm.lab_de(p, rgb)[inside]; got.setdefault((set_, "on" if on else "off"), []).append(d.mean())
    return {k: float(np.mean(v)) for k, v in got.items()}


def firmware():
    model = json.loads((ROOT / "data/films/lut-model.json").read_text()); block = container.parse(next((ROOT / "firmware/stock/E-PM2").glob("*1600*")).read_bytes()).blocks[0].payload; at = 0x7E76C3C8 - 0x7E421020
    return model, lf.firmware_tables(block), bytes(block[at:at + 3028])


if __name__ == "__main__":
    kit, run = Path(sys.argv[1]), Path(sys.argv[2]); model, fw, a = firmware(); old = fm.shipped(lf, model, fw); tab = Regions(a); rows = readings(kit, run); print(len(rows), "pictures"); keys = None
    for which in ("shipped", "new"):
        c = consts(which, old)
        for what, kw in (("no table", None), ("before gain", {}), ("after gain", dict(where="after gain")), ("after fade", dict(where="after fade")), ("after curves", dict(where="after curves")), ("before gain, whole", dict(whole=True)), ("before gain, all add", dict(every=True)), ("after fade, whole", dict(where="after fade", whole=True))):
            e = error(c, tab if kw is not None else None, rows, **(kw or {}));
            if keys is None: keys = sorted(e); print(" " * 32 + " ".join(f"{a_[:7]:>8s}{b[:3]:>4s}" for a_, b in keys))
            print(f"{which:8s} {what:22s} " + " ".join(f"{e[k]:12.3f}" for k in keys), flush=True)
