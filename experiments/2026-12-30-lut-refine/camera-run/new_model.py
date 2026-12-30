"""The new camera model: the constants of `refit + fade + dy`, fitted to all training data by forms.py on 2026-12-30.

    python new_model.py > MODEL        the file that fit_model.py judge reads"""
import json
import numpy as np
from epm2mod import lutfit as lf

MODEL = {"Xv": [0.007737843008310591, -4.669140593565839e-06, 6.344963668191613e-06, -0.0001533017164959263, -0.00781809323591983, 0.007805889155197263, 1.9472443580970475e-06, 0.007736770080647983, 2.4945038413058385e-06, 0.007820417249783643, 2.7650964208718627e-05, -0.0078106497419384, -4.880301922316267e-06, 6.271413627719791e-06, 0.007838423427093946, -0.007800343261052712, 0.00781734936884144, 5.866904983762219e-05, 0.007818351305108556, 0.007775034391527318, -9.036631039017533e-06, 0.007795584973002258, -0.007767328278214113, 2.59383658624894e-05, -1.3294830784829517e-07, 0.007800854358659301, 0.007818213010275313, 1.6291480916640316e-05, 0.00781210271366065, -0.007848206799230824, 0.007824089071780439, 2.023301725048425e-06, 0.007822789537729195, -0.00788088879119635, 8.301298826067561e-06, 0.007749933426074451], 
         "K": 0.06239743437932334, "satPerGain": 0.003887445721790652, "clamp": 127.7476056357348, "fadeFrom": 208.46337264686255, "fadeTo": 0.9063772822458018, "lumaOffset": -0.47199550940174123}
SEC = np.array([[0, 3, 5], [3, 0, 4], [5, 4, 0]])


def odd(t, x): return np.where(x < 0, -lf.tab(t, -x), lf.tab(t, x))


def render_pre(m, G, sat, S, H, P, u0, u1, u2):
    """lutfit.render_pre with the new form. To fit with the new model, put it in lutfit's place, and use {**shipped model, **MODEL}."""
    v = np.stack([u0, u1, u2], 1) @ np.reshape(P, (3, 3)).T; o = np.argsort(-v, 1, kind="stable"); s = np.take_along_axis(v, o, 1); xv = m["xv"].reshape(6, 2, 3); S, H = np.asarray(S, float), np.asarray(H, float)
    for k, w in ((o[:, 0], s[:, 0] - s[:, 1]), (SEC[o[:, 0], o[:, 1]], s[:, 1] - s[:, 2])): v = v + w[:, None] * (S[k][:, None] * xv[k, 0] + H[k][:, None] * xv[k, 1])
    b = np.stack([odd(np.asarray(G[i]), odd(m["base"], m["K"] * v[:, i])) / 4 for i in range(3)], 1); y = b @ [.299, .587, .114]; c = m["clamp"]
    cb, cr = np.clip(.564 * sat * (b[:, 2] - y), -c, c), np.clip(.713 * sat * (b[:, 0] - y), -c, c); fade = 1 - (1 - MODEL["fadeTo"]) * np.clip((b.max(1) - MODEL["fadeFrom"]) / (256 - MODEL["fadeFrom"]), 0, 1)
    return lf.ycc2rgb(lf.tab(m["ident"], np.maximum(y, 0)) / 4 + MODEL["lumaOffset"], 128 + cb * fade, 128 + cr * fade)


def predict(fit, u, shipped, tables, off=0.0):
    """RGB (0 to 255, not rounded) of the white-balanced sensor values u (patches, 3); ``shipped``: the shipped model's data."""
    m = lf.load_model({**shipped, **MODEL}, tables); p = np.stack(render_pre(m, fit["G"], fit["gain"] * m["satPerGain"], fit["S"], fit["H"], fit["P"], *u.T), 1) + off
    return np.clip(np.stack(lf.chroma_stored(*p.T, fit["cb"], fit["cr"]), 1), 0, 255)


if __name__ == "__main__": print(json.dumps(MODEL))
