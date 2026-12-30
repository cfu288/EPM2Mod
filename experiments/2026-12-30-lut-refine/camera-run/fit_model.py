"""The camera model on the GPU: the same formulas as epm2mod.lutfit, for all settings and patches at once, and the shipping limits.

    python fit_model.py check KIT                            parity with lutfit
    python fit_model.py judge KIT RUN MODEL [READINGS]       a model of forms.py against the present one, on the held-out settings and colours

Needs PyTorch (its own environment, not the CLI's). Every number is double precision."""
import json, pickle, sys
from pathlib import Path
import numpy as np
import torch

DEV = "cuda" if torch.cuda.is_available() else "cpu"
T = lambda x: torch.as_tensor(np.asarray(x, float), device=DEV)
LUMA = (.299, .587, .114)


def table(t, x):
    """Linear interpolation in tables t (settings, n) at x (settings, patches), held at the ends; as lutfit.tab."""
    n = t.shape[-1]; x = x.clamp(0, n - 1); i = x.detach().floor().long().clamp(max=n - 2); f = x - i
    return torch.gather(t, 1, i) * (1 - f) + torch.gather(t, 1, i + 1) * f


def odd(t, x, zero):
    """The table as an odd function. ``zero``: at exactly 0 give the table's first entry, as the camera does (lutfit gives 0)."""
    y = torch.where(x < 0, -table(t, -x), table(t, x)); return y if zero else torch.where(x == 0, torch.zeros_like(y), y)


def ycc2rgb(y, cb, cr):
    r, b = y + (cr - 128) * 1.402, y + (cb - 128) * 1.772; return r, (y - .299 * r - .114 * b) / .587, b


class Settings:
    """Settings as tensors with one row each."""
    def __init__(self, fits):
        self.G = T([np.asarray(f["G"], float).reshape(3, -1) for f in fits]); self.gain = T([f["gain"] for f in fits])[:, None]
        self.S, self.H = T([f["S"] for f in fits]), T([f["H"] for f in fits]); self.P = T([np.reshape(f["P"], (3, 3)) for f in fits])
        self.c = {k: tuple(T([f[k][q] for f in fits]) for q in "xys") for k in ("cb", "cr")}


def chroma(c, k):
    """A stored chroma curve; as lutfit.ev_bytes."""
    x, y, s = k; i = torch.searchsorted(x.contiguous(), c.detach().contiguous()).clamp(max=15)
    g = lambda t: torch.gather(t, 1, i)
    return g(y) + (c - g(x)) * g(s) / 128


def render(const, st, u, zero=True, rounded=False, ycc=False):
    """RGB (settings, patches, 3) of white-balanced sensor values u (settings, patches, 3), 0 to 255. ``const``: xv (36), K, spg, clamp, and
    the firmware's base and ident tables; optional: ``fade`` (where, factor), the chroma's loss in bright colours: 1 while the brightest channel
    after the tone curve is below ``where``, then straight down to ``factor`` at 256; ``fades``, the same as a table (values at ``fade_at``);
    ``fade_last``: after the stored chroma curves instead of before; ``dy``, an offset of luma;
    ``dv`` and ``dg``, offsets of the values that enter the base table and the tone curves; ``mix``: Cr's share in Cb, Cb's in Cr, and Cr's
    gain above Cb's. ``rounded``: whole
    numbers for luma, Cb, Cr and RGB, as a JPEG holds them. ``ycc``: luma, Cb and Cr instead, not clipped."""
    v = torch.einsum("sij,snj->sni", st.P, u); m, o = torch.sort(v, dim=-1, descending=True, stable=True)
    sec = torch.tensor([[0, 3, 5], [3, 0, 4], [5, 4, 0]], device=DEV); xv = const["xv"].reshape(6, 2, 3)
    for k, w in ((o[..., 0], m[..., 0] - m[..., 1]), (sec[o[..., 0], o[..., 1]], m[..., 1] - m[..., 2])):
        v = v + w[..., None] * (torch.gather(st.S, 1, k)[..., None] * xv[k, 0] + torch.gather(st.H, 1, k)[..., None] * xv[k, 1])
    n = len(v); one = lambda t: t[None].expand(n, -1)
    b = torch.stack([odd(st.G[:, i], odd(one(const["base"]), const["K"] * v[..., i] + const.get("dv", 0.0), True) + const.get("dg", 0.0), zero) / 4 for i in range(3)], -1)
    y = b @ T(LUMA); yl = table(one(const["ident"]), y.clamp(min=0)) / 4; sat = st.gain * const["spg"]; lim = const["clamp"]
    lim_ = lambda c: torch.minimum(torch.maximum(c, -lim), lim) + 128
    cb, cr = .564 * sat * (b[..., 2] - y), .713 * sat * (b[..., 0] - y); fade = 1.0
    if "mix" in const: cb, cr = cb + const["mix"][0] * cr, const["mix"][1] * cb + (1 + const["mix"][2]) * cr
    cb, cr = lim_(cb), lim_(cr)
    if "fade" in const or "fades" in const:
        top = b.max(-1).values
        if "fade" in const: where, least = const["fade"]; fade = 1 - (1 - least) * ((top - where) / (256 - where)).clamp(0, 1)
        else:
            at, f = const["fade_at"], const["fades"]; i = torch.searchsorted(at, top.detach().contiguous(), right=True).clamp(1, len(at) - 1)
            w = ((top - at[i - 1]) / (at[i] - at[i - 1])).clamp(0, 1); fade = f[i - 1] * (1 - w) + f[i] * w
        if not const.get("fade_last"): cb, cr, fade = 128 + (cb - 128) * fade, 128 + (cr - 128) * fade, 1.0
    r, g, bl = ycc2rgb(yl + const.get("dy", 0.0), cb, cr)
    y = .299 * r + .587 * g + .114 * bl; cb, cr = chroma(128 + (bl - y) * .564, st.c["cb"]), chroma(128 + (r - y) * .713, st.c["cr"])
    if const.get("fade_last"): cb, cr = 128 + (cb - 128) * fade, 128 + (cr - 128) * fade
    if rounded: y, cb, cr = y.round(), cb.round(), cr.round()
    if ycc: return torch.stack([y, cb, cr], -1)
    out = torch.stack(ycc2rgb(y, cb, cr), -1).clamp(0, 255); return out.round() if rounded else out


def shipped(lf, model, tables):
    m = lf.load_model(model, tables); return dict(xv=T(m["xv"]).ravel(), K=T(m["K"]), spg=T(m["satPerGain"]), clamp=T(float(m["clamp"])), base=T(m["base"]), ident=T(m["ident"]))


EXTRA = {"dy": "lumaOffset", "dv": "baseOffset", "dg": "toneOffset", "mix": "chromaMix"}


def save_model(const, path):
    """Write the constants of a form beside the shipped model's names."""
    out = {"Xv": const["xv"].tolist(), "K": float(const["K"]), "satPerGain": float(const["spg"]), "clamp": float(const["clamp"])}
    if "fade" in const: out |= {"fadeFrom": float(const["fade"][0]), "fadeTo": float(const["fade"][1])}
    for k, n in EXTRA.items():
        if k in const: out[n] = const[k].tolist()
    Path(path).write_text(json.dumps(out, indent=1) + "\n")


def read_model(path, old):
    """The constants of save_model's file, with the firmware tables of ``old``."""
    d = json.loads(Path(path).read_text()); new = {**old, "xv": T(d["Xv"]), "K": T(d["K"]), "spg": T(d["satPerGain"]), "clamp": T(d["clamp"])}
    if "fadeFrom" in d: new["fade"] = T([d["fadeFrom"], d["fadeTo"]])
    for k, n in EXTRA.items():
        if n in d: new[k] = T(d[n])
    return new


def kit_inputs(kit):
    """The model, the firmware's tables, the settings and lutfit, from the checkout that this file is in."""
    from epm2mod import container, lutfit as lf
    root = Path(__file__).resolve().parents[3]; model = json.loads((root / "data/films/lut-model.json").read_text())
    fw = lf.firmware_tables(container.parse(next((root / "firmware/stock/E-PM2").glob("*1600*")).read_bytes()).blocks[0].payload)
    return lf, model, fw, pickle.load(open(kit / "settings.pkl", "rb"))


def check(kit):
    lf, model, fw, rows = kit_inputs(kit); const, m = shipped(lf, model, fw), lf.load_model(model, fw); d = np.load(kit / "cover-00.npz"); u = d["raw_rgb"] * d["WB"]; worst = 0
    for b in range(25):
        fits = [r[2] for r in rows[12 * b:12 * b + 12]]; got = render(const, Settings(fits), T(u)[None].expand(12, -1, -1), zero=False).cpu().numpy()
        for f, g in zip(fits, got):
            p = lf.render_pre(m, f["G"], f["gain"] * m["satPerGain"], f["S"], f["H"], f["P"], *u.T); want = np.clip(np.stack(lf.chroma_stored(*p, f["cb"], f["cr"]), 1), 0, 255); worst = max(worst, abs(g - want).max())
    import new_model
    new = {**const, "xv": T(new_model.MODEL["Xv"]), "K": T(new_model.MODEL["K"]), "spg": T(new_model.MODEL["satPerGain"]), "clamp": T(new_model.MODEL["clamp"]), "fade": T([new_model.MODEL["fadeFrom"], new_model.MODEL["fadeTo"]]), "dy": T(new_model.MODEL["lumaOffset"])}; m, off = lf.load_model({**model, **new_model.MODEL}, fw), 0
    for r in rows[:300:7]:
        f = r[2]; p = new_model.render_pre(m, f["G"], f["gain"] * m["satPerGain"], f["S"], f["H"], f["P"], *u.T); off = max(off, abs(render(new, Settings([f]), T(u)[None])[0].cpu().numpy() - np.clip(np.stack(lf.chroma_stored(*p, f["cb"], f["cr"]), 1), 0, 255)).max())
    print(f"parity of new_model.py with the scored model: {off:.2e} codes"); assert off < 1e-6
    print(f"parity with lutfit: 300 settings x {len(u)} patches, largest difference {worst:.2e} codes"); assert worst < 1e-6


def lab_de(a, b):
    from epm2mod import lutcheck
    return lutcheck._de(lutcheck._lab(a.reshape(-1, 3)), lutcheck._lab(b.reshape(-1, 3))).reshape(a.shape[:-1])


KINDS = {21: "even", 22: "clipping", 23: "sign change", 24: "chroma limit", 25: "dark saturated", 26: "sector borders", 27: "anchors"}
NORMAL = ("skin", "foliage", "sky and water", "neutrals", "warm indoor light", "night", "other")


def judge(kit, run, model_file, readings=None):
    """Apply the shipping limits of RUN.md to a model: the parts that no fit and no choice of a form has used."""
    lf, model, fw, rows = kit_inputs(kit); old = shipped(lf, model, fw); new = read_model(model_file, old); held = json.loads((kit / "held.json").read_text()); tests, out = [], {}
    for batch in json.loads((kit / "plan-main.json").read_text()):
        name, f = batch["name"], run / "read" / f"{batch['name']}.npz"; b = int(name[-2:]) if name.startswith("cover") else None
        if b is None and not name.startswith("normal") or not f.exists(): continue
        r, L = np.load(f)["rgb"][1:], np.load(kit / batch["layout"]); at = (L["kind"] >= 40) | (L["kind"] >= 21) & (L["kind"] <= 27)
        idx = held[12 * int(batch["pack"][6]):][:12] if b is None else list(range(12 * b, 12 * b + 12)); test = [n for n in range(12) if b in (None, 24) or rows[idx[n]][3]]
        if test: tests.append(("normal" if b is None else "cover-24" if b == 24 else "held-out settings", [rows[idx[n]] for n in test], T(L["raw_rgb"][at] * L["WB"]), L["kind"][at], r[test][:, at]))
    forms = {"present": (old, dict(zero=False)), "new": (new, {}), "new, rounded": (new, dict(rounded=True)), "rounding alone": None}
    def add(part, key, form, v): out.setdefault((part, key), {}).setdefault(form, []).append(v[np.isfinite(v)])
    for part, rs, u, kind, cam in tests:
        st, x = Settings([r[2] for r in rs]), u[None].expand(len(rs), -1, -1); got = {n: render(v[0], st, x, **v[1]).cpu().numpy() for n, v in forms.items() if v}
        for n in forms:
            de = lab_de(got[n], cam) if forms[n] else np.where(np.isfinite(cam[..., 0]), lab_de(got["new"], got["new, rounded"]), np.nan)
            for r, d in zip(rs, de):
                add(part, "all", n, d); add(part, f"type {r[0]}", n, d)
                if part != "normal": add(part, "all but the anchors", n, d[kind != 27])
                for k in np.unique(kind): add(part, KINDS.get(k) or NORMAL[k - 40], n, d[kind == k])
                if r[0] == "random": add(part, f"random, level {'below' if float(r[1][6:]) < .5 else 'above'} 0.5", n, d)
    if readings:
        from epm2mod import lutfit
        D = pickle.load(open(readings, "rb")); p = D["model"]["patches"]; u = T(np.reshape(p["u"], (-1, 3))); tested = np.isin(p["kind"], lutfit.TEST_KINDS)
        for r in D["rows"]:
            st = Settings([r["fit"]]); de = {n: lab_de(render(v[0], st, u[None], **v[1])[0].cpu().numpy(), np.asarray(r["rgb"], float))[tested] for n, v in forms.items() if v}
            if np.nanmean(de["present"]) < 2:
                for n in de: add("earlier readings", r["family"], n, de[n])
                add("earlier readings", r["family"], "rounding alone", de["new"][:0])
    print("mean / 95 %, dE2000".ljust(48) + " | ".join(forms)); stat = {}
    for key, v in sorted(out.items()):
        stat[key] = {n: (np.concatenate(x).mean(), np.percentile(np.concatenate(x), 95)) if sum(map(len, x)) else (np.nan, np.nan) for n, x in v.items()}; print(f"{key[0]:18s} {key[1]:28s}", " | ".join(f"{m:.3f} / {q:.2f}" for m, q in stat[key].values()))
    a = lambda k, n: stat[k][n]; h, c, b = ("held-out settings", "all"), ("cover-24", "all"), []
    b.append(("1 held-out settings: the mean falls by 0.06 or more", a(h, "present")[0], a(h, "new")[0], a(h, "present")[0] - a(h, "new")[0] >= .06)); b.append(("1 held-out settings: the 95th percentile does not rise", a(h, "present")[1], a(h, "new")[1], a(h, "new")[1] <= a(h, "present")[1])); b.append(("1 cover-24: the mean falls", a(c, "present")[0], a(c, "new")[0], a(c, "new")[0] < a(c, "present")[0]))
    for part, g, n in [("normal", g, 2) for g in NORMAL] + [k + (3,) for k in stat if k[0] == "earlier readings"]: q = (part, g); b.append((f"{n} {part}, {g}: not worse by more than 0.02", a(q, "present")[0], a(q, "new")[0], a(q, "new")[0] <= a(q, "present")[0] + .02))
    for what, x, y, ok in b: print("pass " if ok else "FAIL ", f"{what}: {x:.3f} -> {y:.3f}")
    return all(x[3] for x in b)


if __name__ == "__main__":
    if sys.argv[1] == "check": check(Path(sys.argv[2]))
    else: sys.exit(not judge(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], *sys.argv[5:]))
