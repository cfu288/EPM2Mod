"""The firmware write over USB goes only through the screen gate: no other code in the repository can send it.

UpdateInitiate (0x9123, and 0x9117, the same stock handler) starts the camera's update. On 2026-12-19 webcam-9 was
written while the menu bar app had the backlight off, so the owner pressed ON/OFF without seeing the screen. These
checks fail when code sends the write without ``camflash.screen_lit``, the gate that holds the screen lock, switches
the backlight on and waits for the owner's yes.
"""

from __future__ import annotations

import ast
import re
import subprocess

from support import ROOT

SRC = ROOT / "cli" / "src" / "epm2mod"
#: The file that defines the op codes. The firmware's sources (gen/) register and handle them in the camera, and
#: emulator labs (a folder lab/ of an experiment) reach no camera: they may name them too.
DEFINITION = "cli/src/epm2mod/camlink.py"
CODE = re.compile(r"0x0*91(23|17)\b|\b37155\b|\b37143\b", re.I)
SUFFIXES = (".py", ".swift", ".ts", ".tsx", ".js", ".mjs", ".sh", ".s", ".c", ".m")


def tracked() -> list[str]:
    """Return the repository's tracked files with a code suffix."""
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [f for f in out.splitlines() if f.endswith(SUFFIXES) and (ROOT / f).is_file()]


def uses(tree: ast.AST, name: str) -> list[ast.AST]:
    """Return every node of ``tree`` that names ``name``, bare or as an attribute."""
    return [
        n
        for n in ast.walk(tree)
        if (isinstance(n, ast.Name) and n.id == name) or (isinstance(n, ast.Attribute) and n.attr == name)
    ]


def functions(path: str) -> dict[str, ast.FunctionDef]:
    """Return the top-level functions of a module of the package by name."""
    tree = ast.parse((SRC / path).read_text())
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


def test_no_code_names_the_update_start_but_its_definition() -> None:
    """Only camlink.py names 0x9123 and 0x9117 among the files that can reach a camera."""
    found = [
        f
        for f in tracked()
        if f not in (DEFINITION, "cli/tests/unit/test_firmup_gate.py")
        and f.split("/")[0] != "gen"
        and not (f.split("/")[0] == "experiments" and "/lab/" in f)
        and CODE.search((ROOT / f).read_text(errors="replace"))
    ]
    assert found == [], f"these files name UpdateInitiate's op code outside the screen gate: {found}"


def test_only_the_recipe_sends_the_write_and_only_the_gate_makes_its_proof() -> None:
    """FIRMUP_WRITE is sent in camrecipes.flash alone; camlink.ScreenLit is made in camflash.screen_lit alone."""
    writes, proofs = [], []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text())
        for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            if uses(fn, "FIRMUP_WRITE"):
                writes.append(f"{path.name}:{fn.name}")
            if any(isinstance(c, ast.Call) and uses(c.func, "ScreenLit") for c in ast.walk(fn)):
                proofs.append(f"{path.name}:{fn.name}")
    # camlink's own firmup names it to refuse it without the proof
    assert sorted(writes) == ["camlink.py:firmup", "camrecipes.py:flash"], writes
    assert proofs == ["camflash.py:screen_lit"], proofs


def test_the_recipe_is_called_only_with_the_gates_proof() -> None:
    """camrecipes.flash has one caller, which passes it the proof that screen_lit yielded in the same function."""
    callers = []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text())
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            for call in [c for c in ast.walk(fn) if isinstance(c, ast.Call)]:
                f = call.func
                if isinstance(f, ast.Attribute) and f.attr == "flash" and getattr(f.value, "id", "") == "camrecipes":
                    callers.append((path.name, fn, call))
    assert [(p, fn.name) for p, fn, _ in callers] == [("camflash.py", "_flash_link")], callers
    _, fn, call = callers[0]
    proof = call.args[3]
    assert isinstance(proof, ast.Name), ast.dump(call)
    made = [
        a
        for a in ast.walk(fn)
        if isinstance(a, ast.Assign)
        and [t.id for t in a.targets if isinstance(t, ast.Name)] == [proof.id]
        and any(isinstance(c, ast.Call) and uses(c.func, "screen_lit") for c in ast.walk(a.value))
    ]
    assert made, f"the proof {proof.id} does not come from screen_lit"


def test_the_gate_holds_the_lock_lights_the_screen_and_reads_it_before_it_yields() -> None:
    """screen_lit takes flashlock.hold, sends the backlight on and reads the light, in that order, before its yield."""
    fn = functions("camflash.py")["screen_lit"]
    order = []
    for n in ast.walk(fn):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            if n.func.attr in ("hold", "backlight", "read_light"):
                order.append((n.lineno, n.func.attr))
        if isinstance(n, ast.Yield):
            order.append((n.lineno, "yield"))
    assert [k for _, k in sorted(order)] == ["hold", "backlight", "read_light", "yield"], order
