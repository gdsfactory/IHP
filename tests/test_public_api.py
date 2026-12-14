"""Our own code defines and calls public names only.

Walks ``ihp/``, ``tools/`` and ``scripts/`` (not the vendored upstream files in
``scripts/upstream_manifest.json``, ``ihp/refs`` or ``cni/``, which mirrors an
external API) and fails on any underscore-prefixed module, function, class or
module-level name we define, and on any private name we import from or read
off a third-party module. Dunders are allowed.
"""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDORED = {
    ROOT / entry["dest"]
    for entry in json.loads((ROOT / "scripts/upstream_manifest.json").read_text())
}
FIRST_PARTY = {"ihp", "tools", "scripts", "cni", "tests"}


def is_private(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def our_files() -> list[Path]:
    files = []
    for top in ("ihp", "tools", "scripts"):
        for path in (ROOT / top).rglob("*.py"):
            if "refs" in path.relative_to(ROOT).parts or path in VENDORED:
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
    if is_private(path.stem):
        found.append(f"private module {path.stem}")
    for parent in path.relative_to(ROOT).parts[:-1]:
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
    imported_modules = {}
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
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if is_third_party(alias.name):
                    imported_modules[alias.asname or alias.name.split(".")[0]] = 1
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and is_private(node.attr)
            and isinstance(node.value, ast.Name)
            and node.value.id in imported_modules
        ):
            found.append(f"{node.value.id}.{node.attr}")
    return [f"{path.relative_to(ROOT)}: {v}" for v in found]


def test_is_private() -> None:
    assert is_private("_x") and is_private("_X")
    assert not is_private("__init__") and not is_private("x")


def test_no_private_names() -> None:
    found = [v for path in our_files() for v in violations(path)]
    assert not found, "\n".join(found)
