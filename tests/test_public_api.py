"""Our own code defines and calls public names only.

Walks ``ihp/``, ``tools/``, ``scripts/``, ``tests/``, ``examples/``, ``docs/``
and ``.github/`` (not the vendored upstream files in
``scripts/upstream_manifest.json``, ``ihp/refs`` or ``cni/``, which mirrors an
external API) and fails on any underscore-prefixed module, function, class,
module-level name or import alias we define, and on any private name we import
from, or read anywhere along an attribute chain rooted at, a third-party module
or object. Dunders are allowed.
"""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDORED = {
    ROOT / entry["dest"]
    for entry in json.loads((ROOT / "scripts/upstream_manifest.json").read_text())
}
SCANNED = ("ihp", "tools", "scripts", "tests", "examples", "docs", ".github")
# our packages, plus the test helper modules the tests import by bare name
FIRST_PARTY = {"ihp", "tools", "scripts", "cni", "tests"} | {
    path.stem for path in (ROOT / "tests").glob("*.py")
}


def is_private(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def our_files() -> list[Path]:
    files = []
    for top in SCANNED:
        for path in (ROOT / top).rglob("*.py"):
            parts = path.relative_to(ROOT).parts
            if {"refs", "_build"} & set(
                parts
            ) or path in VENDORED:  # vendored or generated
                continue
            files.append(path)
    return sorted(files)


def is_third_party(module: str | None) -> bool:
    return bool(module) and module.split(".")[0] not in FIRST_PARTY


def module_targets(node: ast.stmt) -> list[str]:
    """Names a module-level statement binds."""
    targets = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, ast.AnnAssign | ast.AugAssign):
        targets = [node.target]
    names = []
    for target in targets:
        for sub in ast.walk(target):
            if isinstance(sub, ast.Name):
                names.append(sub.id)
    return names


def violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(), filename=str(path))
    found = []
    relative = path.relative_to(ROOT) if path.is_relative_to(ROOT) else Path(path.name)
    if is_private(path.stem):
        found.append(f"private module {path.stem}")
    for parent in relative.parts[:-1]:
        if is_private(parent):
            found.append(f"private package {parent}")
    for node in tree.body:
        for name in module_targets(node):
            if is_private(name):
                found.append(f"module name {name}")
        if isinstance(node, ast.Import | ast.ImportFrom):
            for alias in node.names:
                if alias.asname and is_private(alias.asname):
                    found.append(f"import alias {alias.asname}")
    third_party = set()  # names bound to a third-party module or object
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            if is_private(node.name):
                found.append(f"def {node.name}")
        elif (
            isinstance(node, ast.ImportFrom)
            and not node.level
            and is_third_party(node.module)
        ):
            for alias in node.names:
                if is_private(alias.name):
                    found.append(f"from {node.module} import {alias.name}")
                third_party.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if is_third_party(alias.name):
                    third_party.add(alias.asname or alias.name.split(".")[0])
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and is_private(node.attr):
            root = node.value
            while isinstance(root, ast.Attribute | ast.Call | ast.Subscript):
                root = root.func if isinstance(root, ast.Call) else root.value
            if isinstance(root, ast.Name) and root.id in third_party:
                found.append(f"{ast.unparse(node)}")
    return [f"{relative}: {v}" for v in found]


def test_is_private() -> None:
    assert is_private("_x") and is_private("_X")
    assert not is_private("__init__") and not is_private("x")


def test_attribute_chains_are_checked(tmp_path) -> None:
    probe = tmp_path / "probe_private_access.py"
    probe.write_text(
        "import gdsfactory as gf\nimport kwasm.embed\n"
        "from gdsfactory import components as gc\n"
        "kwasm.embed._read_artifacts()\ngf.config._foo\ngc._bar()\n"
    )
    found = violations(probe)
    assert len(found) == 3, found


def test_no_private_names() -> None:
    found = [v for path in our_files() for v in violations(path)]
    assert not found, "\n".join(found)
