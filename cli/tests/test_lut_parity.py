"""The TypeScript LUT fitter and its Python twin give the same fit.

The TypeScript one (web/packages/ui/src/lib/lut) runs in the browser. The Python one (web/scripts/fit_lut_lm.py)
repeats it line for line and made the catalogue's fitted film simulations. Both fit one made-up LUT here, on made-up
tone tables in place of Olympus's and on every 16th patch of data/films/lut-model.json. What the look file stores
must be equal, and the tone curves and the costs equal to within TOLERANCE.

The check is in this suite because the web checks (tools/ci.sh web) run where there is no Python.

    uv run python -m unittest discover -s cli/tests -p test_lut_parity.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

ROOT = support.ROOT
WEB = ROOT / "web"
sys.path.insert(0, str(WEB / "scripts"))
import fit_lut_lm  # noqa: E402

#: The largest relative difference of a tone-curve point or a cost between the two fits.
TOLERANCE = 1e-9
TABLES = {
    "base": [round(1023 * (i / 255) ** (1 / 2.2)) for i in range(256)],
    "identity": [4 * i for i in range(256)],
}
#: A LUT that darkens the middle grays and takes some red out of them.
CUBE = "LUT_1D_SIZE 33\n" + "".join(
    f"{(i / 32) ** 1.3:.6f} {(i / 32) ** 1.15:.6f} {(i / 32) ** 1.15:.6f}\n"
    for i in range(33)
)


def model_data() -> dict:
    """Return the model data with every 16th patch, so that the two fits take seconds."""
    data = json.loads((ROOT / "data" / "films" / "lut-model.json").read_text())
    patches = data["patches"]
    keep = range(0, len(patches["kind"]), 16)
    data["patches"] = {
        "u": [v for i in keep for v in patches["u"][3 * i : 3 * i + 3]],
        "jpg": [v for i in keep for v in patches["jpg"][3 * i : 3 * i + 3]],
        "kind": [patches["kind"][i] for i in keep],
        "weight": [patches["weight"][i] for i in keep],
    }
    return data


def typescript_fit(data: dict, folder: Path) -> dict:
    """Return the fit of web/scripts/lut_fit.mjs, which reads its inputs from the folder that EPM2_ROOT names."""
    for path, content in (
        ("data/films/lut-model.json", json.dumps(data)),
        ("web/apps/site/public/lut/firmware-tables.json", json.dumps(TABLES)),
        ("lut.cube", CUBE),
    ):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(content)
    node = [str(ROOT / "tools" / "node.sh")]
    bundle = str(folder / "lut_fit.mjs")
    subprocess.run(
        [*node, "npx", "rolldown", "scripts/lut_fit.mjs", "--format", "esm", "--platform", "node", "-o", bundle],
        cwd=WEB, check=True, capture_output=True,
    )  # fmt: skip
    done = subprocess.run(
        [*node, "node", bundle, "fit", str(folder / "lut.cube"), "--fast"],
        env={**os.environ, "EPM2_ROOT": str(folder)}, check=True, capture_output=True, text=True,
    )  # fmt: skip
    return json.loads(done.stdout)


@support.needs(
    (WEB / "node_modules" / ".bin" / "rolldown").exists(),
    "needs the web packages (cd web && npm ci)",
)
class LutFitParity(unittest.TestCase):
    def test_the_two_fitters_give_the_same_fit(self) -> None:
        data = model_data()
        with tempfile.TemporaryDirectory() as tmp:
            ts = typescript_fit(data, Path(tmp))
        py = fit_lut_lm.fit_lut(data, TABLES, fit_lut_lm.parse_cube(CUBE), fast=True)
        for key in ("gain", "S", "H", "A", "cb", "cr", "mono"):
            self.assertEqual(ts[key], py[key], key)
        worst = 0.0
        for a, b in zip(ts["G"], py["G"].tolist()):
            for x, y in zip(a, b):
                worst = max(worst, abs(x - y) / max(1.0, abs(y)))
        for key in py["costs"]:
            worst = max(
                worst, abs(ts["costs"][key] - py["costs"][key]) / py["costs"][key]
            )
        self.assertLessEqual(worst, TOLERANCE)


if __name__ == "__main__":
    unittest.main()
