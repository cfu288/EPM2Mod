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
from pathlib import Path

import pytest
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
assert len(LUTS) > 10, "the folder of the test LUTs is empty or moved: no test of them would run"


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


def inputs(data: dict, folder: Path) -> dict[str, str]:
    """Write the inputs that lut_fit.mjs reads from the folder that EPM2_ROOT names; return its environment."""
    for path, content in (
        ("data/films/lut-model.json", json.dumps(data)),
        ("web/apps/site/public/lut/firmware-tables.json", json.dumps(TABLES)),
    ):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(content)
    return {**os.environ, "EPM2_ROOT": str(folder)}


@pytest.fixture(scope="module")
def page_fitter(tmp_path_factory: pytest.TempPathFactory) -> list[str]:
    """Return the command that runs the TypeScript fitter. In CI the test fails without the web packages (support.needs)."""
    if not (WEB / "node_modules" / ".bin" / "rolldown").exists():
        (pytest.fail if os.environ.get("CI") else pytest.skip)("needs the web packages (cd web && npm ci)")
    return bundle(tmp_path_factory.mktemp("page"))


def both_fits(run: list[str], data: dict, lut: Path, folder: Path) -> tuple[dict, dict]:
    """Fit a LUT file with the TypeScript fitter and, beside it, with the Python one; return the two fits."""
    job = subprocess.Popen([*run, "fit", str(lut)], env=inputs(data, folder), stdout=subprocess.PIPE, text=True)
    py = fit_lut_lm.fit_lut(data, TABLES, fit_lut_lm.read_lut(lut.name, lut.read_text())[0])
    out = job.communicate()[0]
    assert job.returncode == 0, "lut_fit.mjs failed"
    return json.loads(out), py


def check(ts: dict, py: dict, name: str) -> None:
    """Check that two fits store the same look, and that curves and costs agree to within TOLERANCE."""
    for key in ("gain", "S", "H", "A", "cb", "cr", "mono"):
        assert ts[key] == py[key], f"{name}: {key}"
    assert ts["naturalRegions"] == py["natural_regions"], name
    worst = 0.0
    for a, b in zip(ts["G"], py["G"].tolist()):
        for x, y in zip(a, b):
            worst = max(worst, abs(x - y) / max(1.0, abs(y)))
    for key in py["costs"]:
        worst = max(worst, abs(ts["costs"][key] - py["costs"][key]) / py["costs"][key])
    assert worst <= TOLERANCE, name
    # the result that the page shows: the grade and every colour group
    assert ts["score"]["grade"] == py["score"]["grade"], name
    assert [g["id"] for g in ts["score"]["groups"]] == [g["id"] for g in py["score"]["groups"]], name
    for a, b in zip(ts["score"]["groups"], py["score"]["groups"]):
        assert abs(a["mean"] - b["mean"]) <= 1e-6, f"{name}: {a['id']}"
    assert abs(ts["highlightShift"] - py["highlight_shift"]) <= 1e-6, name
    assert ts["atLimit"] == py["at_limit"], name
    # a fit with Natural's table has one without it beside it
    assert ("base" in py) == py["natural_regions"], name
    assert ("base" in ts) == ("base" in py), name
    if "base" in py:
        check(ts["base"], py["base"], f"{name}, without the table")


@pytest.mark.when("slow")  # the release workflow runs it
def test_the_two_fitters_give_the_same_fit(page_fitter: list[str], tmp_path: Path) -> None:
    (tmp_path / "lut.cube").write_text(CUBE)
    check(*both_fits(page_fitter, model_data(), tmp_path / "lut.cube", tmp_path), "lut.cube")


@pytest.mark.when("slow")  # the release workflow runs it
@pytest.mark.parametrize("path", LUTS, ids=lambda path: path.stem)
def test_the_two_fitters_give_the_same_fit_for_every_test_lut(page_fitter: list[str], path: Path, tmp_path: Path) -> None:
    check(*both_fits(page_fitter, model_data(64), path, tmp_path), path.name)


def test_both_convert_an_f_log2c_lut_alike(page_fitter: list[str]) -> None:
    logs = [p for p in LUTS if fit_lut_lm.log_curve_of(p.name)]
    assert logs
    for path in logs:
        ts = subprocess.run([*page_fitter, "convert", str(path)], check=True, capture_output=True, text=True).stdout
        py = fit_lut_lm.read_lut(path.name, path.read_text())[1]
        rows = [(a.split(), b.split()) for a, b in zip(ts.splitlines(), py.splitlines(), strict=True)]
        assert rows[:2] == [(a, a) for a, _ in rows[:2]], path.name
        worst = max(abs(float(x) - float(y)) for a, b in rows[2:] for x, y in zip(a, b, strict=True))
        assert worst <= CONVERT_TOLERANCE, path.name
