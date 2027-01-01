"""What code a test case runs, found from the source: a hash of each function, value and data file that it can reach.

A camera result stays valid while the code that produced it is the same. ``reach`` follows the names from a case's
function through the test helpers and into epm2mod, and gives one hash for each definition it finds. It errs towards
too much, so a result is measured again rather than kept wrongly:

- ``module.name`` and imported names go to that definition.
- ``anything.name()`` goes to the method ``name`` of every class that the reached code names. A string that is a
  method's name counts as such a use (``getattr``).
- A command line for ``epm2mod`` in a list of strings goes to that command's handler (``cli.HANDLERS``).
- A string that ends in the name of a data file, or a location of epm2mod.json that the code asks for, adds that file.
  A spec does not count here, because the build's image has its own hash, nor does a file that this computer made, nor
  what a pin changes (``PINNED_FILE``, ``PINNED_LABEL``).

Comments, docstrings and layout do not change a hash, nor does what ``@case`` says about a test and not to it
(``ABOUT``). The module needs only the standard library.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

#: Names that are not followed: the environments that are not the camera, and the CLI's list of all its commands (a
#: case's own commands are found from its command lines).
NEVER = frozenset(
    {"FakeEnv", "EmulatorEnv", "FakeCamera", "FakeLink", "HANDLERS", "COMMANDS"}
)
#: What a pin changes and no case runs: which build the installer and its server offer, and the firmware date that an error
#: text and the page name. An attempt keeps its own build and image, so a pin leaves every result valid.
#: ``test_what_reads_the_pin`` holds the readers.
PINNED_FILE, PINNED_LABEL = "data/pinned-build.json", "WEBCAM_LABEL"
#: The arguments of ``@case`` that change nothing in what the test does.
ABOUT = frozenset({"on", "when", "seconds", "uses", "covers"})
Node = tuple[Path, str]


def _digest(text: str) -> str:
    """The first 12 digits of a sha256: enough to tell two versions of one definition apart."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def _code(node: ast.AST) -> str:
    """The code of a definition without its docstrings."""
    bare = ast.parse(ast.unparse(node))
    for n in ast.walk(bare):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if ast.get_docstring(n, clean=False) is not None:
                n.body = n.body[1:] or [ast.Pass()]
    return ast.unparse(bare)


def _plain(node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
    """A function with the arguments of its ``@case`` that it runs with, such as its set-up, in place of the decorator."""
    out = copy.copy(node)
    out.decorator_list = []
    for mark in node.decorator_list:
        called = mark.func if isinstance(mark, ast.Call) else None
        if isinstance(called, ast.Name) and called.id == "case":
            assert isinstance(mark, ast.Call)
            runs = [k for k in mark.keywords if k.arg not in ABOUT]
            mark = ast.Dict(
                [ast.Constant(k.arg) for k in runs], [k.value for k in runs]
            )
        out.decorator_list.append(mark)
    return out


class Module:
    """One source file: its top-level definitions, its classes' methods, and what its imports bind."""

    def __init__(self, path: Path, folders: tuple[Path, ...]) -> None:
        """Read the file; ``folders`` are where its imports of ours can be."""
        tree = ast.parse(path.read_text(encoding="utf-8"))
        self.path = path
        self.defs: dict[str, ast.AST] = {}
        self.methods: dict[str, dict[str, ast.AST]] = {}
        #: name -> (module, name in it); the name is "" for the module itself
        self.imports: dict[str, Node] = {}
        rest: list[ast.stmt] = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.defs[node.name] = _plain(node)
            elif isinstance(node, ast.ClassDef):
                self._class(node)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = (
                    node.targets if isinstance(node, ast.Assign) else [node.target]
                )
                for target in targets:
                    for n in ast.walk(target):
                        if isinstance(n, ast.Name):
                            self.defs[n.id] = node
            elif not isinstance(node, (ast.Import, ast.ImportFrom)):
                if not (
                    isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                ):
                    rest.append(node)
        if rest:
            self.defs["<module>"] = ast.Module(body=rest, type_ignores=[])
        for found in ast.walk(tree):
            if isinstance(found, (ast.Import, ast.ImportFrom)):
                self._import(found, folders)

    def _class(self, node: ast.ClassDef) -> None:
        """Keep the class without its plain methods, and those by name. Special methods stay with the class."""
        plain: dict[str, ast.AST] = {
            n.name: n
            for n in node.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and not n.name.startswith("__")
        }
        self.methods[node.name] = plain
        own = copy.copy(node)
        own.body = [n for n in node.body if n not in plain.values()] or [ast.Pass()]
        self.defs[node.name] = own

    def _import(
        self, node: ast.Import | ast.ImportFrom, folders: tuple[Path, ...]
    ) -> None:
        """Bind the names of an import of a file in ``folders``; other modules are not ours."""

        def find(*parts: str) -> Path | None:
            """The file of a module of ours."""
            for folder in (*folders, self.path.parent):
                file = folder.joinpath(*parts).with_suffix(".py")
                if file.is_file():
                    return file
            return None

        if isinstance(node, ast.Import):
            for name in node.names:
                file = find(*name.name.split("."))
                if file:
                    self.imports[name.asname or name.name] = (file, "")
            return
        package = [] if node.module is None else node.module.split(".")
        if package[:1] == ["epm2mod"]:
            package = package[1:]
        for name in node.names:
            module = find(*package, name.name)
            source = find(*package) if package else None
            if module:
                self.imports[name.asname or name.name] = (module, "")
            elif source:
                self.imports[name.asname or name.name] = (source, name.name)


def _file_digest(path: Path) -> str:
    """The hash of a data file."""
    return digest_of(path.read_bytes())


def digest_of(data: bytes) -> str:
    """The hash of a data file with these bytes."""
    return hashlib.sha256(data).hexdigest()[:12]


@dataclass
class Uses:
    """What one definition uses: its own ``digest``, the ``nodes`` it names, the ``names`` it reads from values whose class
    is not known, and the data ``files``."""

    digest: str
    nodes: list[Node] = field(default_factory=list)
    names: set[str] = field(default_factory=set)
    files: list[Path] = field(default_factory=list)


class Code:
    """The source files of a checkout, read once."""

    def __init__(self, root: Path) -> None:
        """Find the data files and the places that epm2mod.json names; a source file is read when it is needed."""
        self.root = root
        tests, source = root / "cli" / "tests", root / "cli" / "src" / "epm2mod"
        self.folders = (source, tests, tests / "features")
        self.cli = source / "cli.py"
        manifest = json.loads((root / "epm2mod.json").read_text(encoding="utf-8"))
        self.places = {
            k: root / v
            for k, v in manifest.items()
            if isinstance(v, str)
            and not v.startswith(("build/", "data/specs/"))
            and (root / v).is_file()
        }
        self.files: dict[str, list[Path]] = {}
        for folder in (root / "data" / "cam", root / "data" / "logdict", tests):
            for file in folder.rglob("*"):
                if file.suffix in (".json", ".tsv") and file.is_file():
                    self.files.setdefault(file.name, []).append(file)
        self.module = lru_cache(maxsize=None)(self._module)
        self.hashed = lru_cache(maxsize=None)(_file_digest)
        self.uses: dict[Node, Uses] = {}

    def _module(self, path: Path) -> Module:
        """Read a source file."""
        return Module(path, self.folders)

    def handler(self, words: list[str]) -> Iterator[Node]:
        """The handlers of the epm2mod commands that a list of words holds."""
        table = self.module(self.cli).defs.get("HANDLERS")
        for n in ast.walk(table) if table else ():
            if isinstance(n, ast.Dict):
                for key, value in zip(n.keys, n.values):
                    if (
                        isinstance(key, ast.Constant)
                        and isinstance(value, ast.Name)
                        and str(key.value).split()
                        in [words[i : i + 2] for i in range(len(words))]
                    ):
                        yield self.cli, value.id


def _uses(code: Code, node: ast.AST, module: Module) -> Uses:
    """What a definition of a module uses."""
    found = Uses(_digest(_code(node)))
    docs = {
        id(n.body[0].value)
        for n in ast.walk(node)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and isinstance(n.body[0], ast.Expr)
    }
    for n in ast.walk(node):
        if id(n) in docs:
            continue
        if isinstance(n, ast.Attribute):
            base = n.value.id if isinstance(n.value, ast.Name) else ""
            target = module.imports.get(base)
            if target and not target[1]:
                found.nodes.append((target[0], n.attr))
            else:
                found.names.add(n.attr)
        elif isinstance(n, ast.Name):
            found.nodes.append((module.path, n.id))
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            text = n.value
            if text.isidentifier():
                found.names.add(text)
            found.files += code.files.get(text.rsplit("/", 1)[-1], [])
        elif isinstance(n, ast.Call):
            if isinstance(n.func, ast.Attribute) and n.func.attr == "location":
                found.files += [
                    code.places[str(a.value)]
                    for a in n.args
                    if isinstance(a, ast.Constant) and a.value in code.places
                ]
        elif isinstance(n, (ast.List, ast.Tuple)):
            words = [
                e.value
                for e in n.elts
                if isinstance(e, ast.Constant) and isinstance(e.value, str)
            ]
            found.nodes.extend(code.handler(words))
    return found


def near(code: Code, start: Node) -> list[Node]:
    """The definition ``start``, and each function and value that it names itself, no class."""
    module = code.module(start[0])
    out = [start]
    for path, name in _uses(code, module.defs[start[1]], module).nodes:
        there = code.module(path)
        path, name = there.imports.get(name, (path, name))
        there = code.module(path)
        if name in there.defs and name not in there.methods:
            out.append((path, name))
    return out


def reach(
    code: Code,
    starts: Iterable[Node],
    without: frozenset[str] = frozenset(),
    outside: Path | None = None,
) -> dict[str, str]:
    """{definition or file: hash} of all that the start definitions can use; a definition reads ``FILE:NAME``. The methods
    ``without`` (``CLASS.METHOD``) are not followed, nor is a definition in the folder ``outside`` that is no start.
    """
    out: dict[str, str] = {}
    names: set[str] = set()  # attributes used on values whose class is not known
    classes: set[Node] = set()
    todo = list(starts)
    first = frozenset(todo)
    done: set[Node] = set()

    def add(node: ast.AST, module: Module, key: str) -> None:
        """Record a definition and follow what it uses."""
        found = code.uses.get((module.path, key))
        if found is None:
            found = code.uses[module.path, key] = _uses(code, node, module)
        where = module.path.relative_to(code.root).as_posix()
        out[f"{where}:{key}"] = found.digest
        todo.extend(found.nodes)
        names.update(found.names)
        for path in found.files:
            file = path.relative_to(code.root).as_posix()
            if file != PINNED_FILE:
                out[file] = code.hashed(path)

    def methods() -> None:
        """Follow each method of a reached class whose name the reached code uses."""
        for where, owner in sorted(classes):
            for method, node in code.module(where).methods[owner].items():
                if f"{owner}.{method}" in without:
                    continue
                if method in names and (where, f"{owner}.{method}") not in done:
                    done.add((where, f"{owner}.{method}"))
                    add(node, code.module(where), f"{owner}.{method}")

    while todo:
        path, name = todo.pop()
        if not todo:  # the last known use: what the methods add comes next
            methods()
        if (path, name) in done or name in NEVER or name == PINNED_LABEL:
            continue
        if outside and path.is_relative_to(outside) and (path, name) not in first:
            continue
        done.add((path, name))
        module = code.module(path)
        if name in module.defs:
            if name in module.methods:
                classes.add((path, name))
            add(module.defs[name], module, name)
            todo.append((path, "<module>"))
        elif name in module.imports and module.imports[name][1]:
            todo.append(module.imports[name])
        if not todo:
            methods()
    return dict(sorted(out.items()))
