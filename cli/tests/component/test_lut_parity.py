"""The TypeScript LUT fitter and its Python twin give the same fit, and read every test LUT the same way.

The TypeScript one (web/packages/ui/src/lib/lut) runs in the browser. The Python one (web/scripts/fit_lut_lm.py)
repeats it line for line and made the catalogue's fitted film simulations. Both fit one made-up LUT on every 16th
patch of data/films/lut-model.json, and every LUT of web/packages/ui/src/test/luts on every 64th patch, on made-up
tables in place of Olympus's. What the look file stores must be equal, and the tone curves and the costs equal to
within TOLERANCE. An F-Log2C LUT is converted to sRGB input by both, to within CONVERT_TOLERANCE.

The check is in this suite because the web checks (tools/ci.sh web) run where there is no Python.

    uv run --directory cli pytest tests/component/test_lut_parity.py
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import support

ROOT = support.ROOT
WEB = ROOT / "web"
sys.path.insert(0, str(WEB / "scripts"))
import fit_lut_lm  # noqa: E402

#: The largest relative difference of a tone-curve point or a cost between the two fits.
TOLERANCE = 1e-9
#: The largest difference of a converted LUT value: the last printed digit, and log10's last bit in each language.
CONVERT_TOLERANCE = 2e-6
LUTS = sorted((WEB / "packages" / "ui" / "src" / "test" / "luts").glob("*.cube"))


def regions() -> list[int]:
    """Return a made-up 12-region table: every region on, 88 degrees of hue wide, one after the other."""
    words = [(16 + 7 * i % 48) << 8 | 5 * i % 64 for i in range(1514)]
    for i in range(12):
        # hue, chroma and luma: start and width; the effects; a word nothing reads; the scales 1/32, 1/2 and 1/4
        words[14 * i : 14 * i + 14] = [2730 * i, 8000, 0, 0, 0, 0, 900, 65536 - 60, 40, 0, 0x501, 0x101, 0x201, 0]
    words[1512] = 0xFFF
    return words


TABLES = {
    "base": [round(1023 * (i / 255) ** (1 / 2.2)) for i in range(256)],
    "identity": [4 * i for i in range(256)],
    "regions": regions(),
}
#: A LUT that darkens the middle grays and takes some red out of them.
CUBE = "LUT_1D_SIZE 33\n" + "".join(
    f"{(i / 32) ** 1.3:.6f} {(i / 32) ** 1.15:.6f} {(i / 32) ** 1.15:.6f}\n" for i in range(33)
)


def model_data(step: int = 16) -> dict:
    """Return the model data with every `step`-th patch, so that the fits take seconds."""
    data = json.loads((ROOT / "data" / "films" / "lut-model.json").read_text())
    patches = data["patches"]
    keep = range(0, len(patches["kind"]), step)
    data["patches"] = {
        "u": [v for i in keep for v in patches["u"][3 * i : 3 * i + 3]],
        "jpg": [v for i in keep for v in patches["jpg"][3 * i : 3 * i + 3]],
        "kind": [patches["kind"][i] for i in keep],
        "weight": [patches["weight"][i] for i in keep],
    }
    return data


def bundle(folder: Path) -> list[str]:
    """Bundle web/scripts/lut_fit.mjs into the folder and return the command that runs it."""
    node = [str(ROOT / "tools" / "node.sh")]
    out = str(folder / "lut_fit.mjs")
    subprocess.run(
        [*node, "npx", "rolldown", "scripts/lut_fit.mjs", "--format", "esm", "--platform", "node", "-o", out],
        cwd=WEB, check=True, capture_output=True,
    )  # fmt: skip
    return [*node, "node", out]


def python_fit(args: tuple[dict, Path]) -> dict:
    """Fit a test LUT with the Python fitter as the TypeScript one reads it."""
    data, path = args
    cube = fit_lut_lm.read_lut(path.name, path.read_text())[0]
    return fit_lut_lm.fit_lut(data, TABLES, cube)


def inputs(data: dict, folder: Path) -> dict[str, str]:
    """Write the inputs that lut_fit.mjs reads from the folder that EPM2_ROOT names; return its environment."""
    for path, content in (
        ("data/films/lut-model.json", json.dumps(data)),
        ("web/apps/site/public/lut/firmware-tables.json", json.dumps(TABLES)),
    ):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(content)
    return {**os.environ, "EPM2_ROOT": str(folder)}


def typescript_fits(run: list[str], env: dict[str, str], luts: list[Path]) -> list[dict]:
    """Return the fits of lut_fit.mjs for the LUT files, run side by side."""
    jobs = [subprocess.Popen([*run, "fit", str(p)], env=env, stdout=subprocess.PIPE, text=True) for p in luts]
    out = [job.communicate()[0] for job in jobs]
    if any(job.returncode for job in jobs):
        raise RuntimeError("lut_fit.mjs failed")
    return [json.loads(o) for o in out]


@support.needs((WEB / "node_modules" / ".bin" / "rolldown").exists(), "needs the web packages (cd web && npm ci)")
class LutFitParity(unittest.TestCase):
    def check(self, ts: dict, py: dict, name: str) -> None:
        """Check that two fits store the same look, and that curves and costs agree to within TOLERANCE."""
        for key in ("gain", "S", "H", "A", "cb", "cr", "mono"):
            self.assertEqual(ts[key], py[key], f"{name}: {key}")
        self.assertEqual(ts["naturalRegions"], py["natural_regions"], name)
        worst = 0.0
        for a, b in zip(ts["G"], py["G"].tolist()):
            for x, y in zip(a, b):
                worst = max(worst, abs(x - y) / max(1.0, abs(y)))
        for key in py["costs"]:
            worst = max(worst, abs(ts["costs"][key] - py["costs"][key]) / py["costs"][key])
        self.assertLessEqual(worst, TOLERANCE, name)
        # the result that the page shows: the grade and every colour group
        self.assertEqual(ts["score"]["grade"], py["score"]["grade"], name)
        self.assertEqual([g["id"] for g in ts["score"]["groups"]], [g["id"] for g in py["score"]["groups"]], name)
        for a, b in zip(ts["score"]["groups"], py["score"]["groups"]):
            self.assertLessEqual(abs(a["mean"] - b["mean"]), 1e-6, f"{name}: {a['id']}")
        self.assertLessEqual(abs(ts["highlightShift"] - py["highlight_shift"]), 1e-6, name)
        self.assertEqual(ts["atLimit"], py["at_limit"], name)
        # a fit with Natural's table has one without it beside it
        self.assertEqual("base" in py, py["natural_regions"], name)
        self.assertEqual("base" in ts, "base" in py, name)
        if "base" in py:
            self.check(ts["base"], py["base"], f"{name}, without the table")

    def test_the_two_fitters_give_the_same_fit(self) -> None:
        data = model_data()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "lut.cube").write_text(CUBE)
            ts = typescript_fits(bundle(folder), inputs(data, folder), [folder / "lut.cube"])[0]
        py = fit_lut_lm.fit_lut(data, TABLES, fit_lut_lm.parse_cube(CUBE))
        self.check(ts, py, "lut.cube")

    def test_the_two_fitters_give_the_same_fit_for_every_test_lut(self) -> None:
        self.assertGreater(len(LUTS), 10)
        data = model_data(64)
        with ProcessPoolExecutor() as pool:
            py = list(pool.map(python_fit, [(data, p) for p in LUTS]))
        with tempfile.TemporaryDirectory() as tmp:
            ts = typescript_fits(bundle(Path(tmp)), inputs(data, Path(tmp)), LUTS)
        for t, p, path in zip(ts, py, LUTS):
            self.check(t, p, path.name)

    def test_both_convert_an_f_log2c_lut_alike(self) -> None:
        logs = [p for p in LUTS if fit_lut_lm.log_curve_of(p.name)]
        self.assertTrue(logs)
        with tempfile.TemporaryDirectory() as tmp:
            run = bundle(Path(tmp))
            for path in logs:
                ts = subprocess.run([*run, "convert", str(path)], check=True, capture_output=True, text=True).stdout
                py = fit_lut_lm.read_lut(path.name, path.read_text())[1]
                rows = [(a.split(), b.split()) for a, b in zip(ts.splitlines(), py.splitlines(), strict=True)]
                self.assertEqual(rows[:2], [(a, a) for a, _ in rows[:2]], path.name)
                worst = max(abs(float(x) - float(y)) for a, b in rows[2:] for x, y in zip(a, b, strict=True))
                self.assertLessEqual(worst, CONVERT_TOLERANCE, path.name)


if __name__ == "__main__":
    unittest.main()
