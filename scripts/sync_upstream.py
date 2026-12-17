"""Vendor pinned IHP-Open-PDK assets into this repo and record a manifest.

Usage:
    python scripts/sync_upstream.py          # download, convert, write, manifest
    python scripts/sync_upstream.py --check  # verify files against the manifest
"""

import argparse
import fnmatch
import hashlib
import json
import os
import posixpath
import sys
import tempfile
import urllib.parse
import urllib.request
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import klayout.db as kdb

UPSTREAM_REPO = "IHP-GmbH/IHP-Open-PDK"
UPSTREAM_SHA = "e73adb4045731ddec21634146d536380057f6a26"
PALACE_REPO = "VolkerMuehlhaus/gds2palace_ihp_sg13g2"
PALACE_SHA = "c8abeadc6ef8e4126d82f02a6adfd58c5b893c50"

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "scripts" / "upstream_manifest.json"
MAX_BYTES = 500 * 1024
FLAVOURS = ("sg13g2", "sg13cmos5l")
PALACE_STACKS = {
    "sg13g2": "SG13G2_FEM_200um.xml",
    "sg13cmos5l": "SG13CMOS5L_200um.xml",
}
SKIP_DIRS = ("testing", "images")
PALACE_STACK_DIR = "XML_stackup/latest/IHP"


@dataclass(frozen=True)
class Rule:
    """Copy files of `src` (a directory in `repo`) matching `pattern` to `dest`."""

    src: str
    dest: str
    pattern: str = "*"
    recursive: bool = False
    skip_dirs: tuple[str, ...] = ()
    repo: str = UPSTREAM_REPO
    sha: str = UPSTREAM_SHA


def rules_for(flavour: str) -> list[Rule]:
    """Return the vendoring rules of one flavour (paths are repo-relative)."""
    up = f"ihp-{flavour}"
    ref = f"{up}/libs.ref"
    tech = f"{up}/libs.tech"
    out = f"ihp/{flavour}"
    klayout = f"{tech}/klayout"
    rules = [
        Rule(f"{ref}/{flavour}_{lib}/{kind}", f"{out}/{kind}", f"*.{kind}")
        for lib in ("stdcell", "io")
        for kind in ("gds", "lef")
    ]
    rules += [
        Rule(f"{ref}/sg13g2_pr/gds", f"{out}/gds", "*.gds"),
        Rule(f"{tech}/ngspice/models", f"{out}/models/spice/ngspice"),
        Rule(f"{tech}/ngspice", f"{out}/models/spice/ngspice", ".spiceinit"),
        Rule(f"{tech}/xyce/models", f"{out}/models/spice/xyce"),
        Rule(f"{tech}/verilog-a", f"{out}/models/vacask/va", recursive=True),
        Rule(f"{tech}/parasitics/itf", f"{out}/parasitics", "*.itf"),
        Rule(f"{klayout}/tech/d25", f"{out}/klayout/tech/d25"),
        Rule(
            f"{klayout}/python/{flavour}_pycell_lib",
            f"ihp/refs/{flavour}_pycell_lib",
            recursive=True,
        ),
        Rule(
            PALACE_STACK_DIR,
            f"{out}/em_stack",
            PALACE_STACKS[flavour],
            repo=PALACE_REPO,
            sha=PALACE_SHA,
        ),
    ]
    rules += [
        Rule(f"{klayout}/tech", f"{out}/klayout/tech", pattern)
        for pattern in ("*.lyp", "*.lyt", "*.map")
    ]
    rules += [
        Rule(
            f"{klayout}/tech/{kind}",
            f"{out}/klayout/{kind}",
            recursive=True,
            skip_dirs=SKIP_DIRS,
        )
        for kind in ("drc", "lvs")
    ]
    if flavour == "sg13g2":
        rules += [
            Rule(f"{ref}/sg13g2_sram/gds", f"{out}/gds/sram", "*.gds"),
            Rule(f"{ref}/sg13g2_sram/lef", f"{out}/lef/sram", "*.lef"),
        ]
    return rules


def request(url: str) -> bytes:
    """GET `url`, sending GITHUB_TOKEN when set."""
    headers = {"User-Agent": "ihp-sync-upstream"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(
        urllib.request.Request(url, headers=headers), timeout=120
    ) as response:
        return response.read()


def list_tree(repo: str, sha: str) -> dict[str, dict]:
    """Return every tree entry of `repo@sha` keyed by path."""
    tree = json.loads(
        request(f"https://api.github.com/repos/{repo}/git/trees/{sha}?recursive=1")
    )
    if tree["truncated"]:
        raise RuntimeError(f"tree of {repo}@{sha} is truncated")
    return {entry["path"]: entry for entry in tree["tree"]}


def download(repo: str, sha: str, path: str) -> bytes:
    """Download one blob from raw.githubusercontent.com."""
    return request(
        f"https://raw.githubusercontent.com/{repo}/{sha}/{urllib.parse.quote(path)}"
    )


def expand(entries: dict[str, dict], repo: str, sha: str, path: str) -> dict[str, str]:
    """Map `path` to {path: real blob path}; symlinks (files or dirs) are followed."""
    entry = entries[path]
    if entry["mode"] == "120000":
        link = download(repo, sha, path).decode().strip()
        target = posixpath.normpath(posixpath.join(posixpath.dirname(path), link))
        return {
            path + rel[len(target) :]: real
            for rel, real in expand(entries, repo, sha, target).items()
        }
    if entry["type"] == "blob":
        return {path: path}
    children = (child for child in entries if posixpath.dirname(child) == path)
    return {
        k: v for child in children for k, v in expand(entries, repo, sha, child).items()
    }


def select(rule: Rule, entries: dict[str, dict]) -> dict[str, str]:
    """Return {dest path: real upstream path} for the files a rule selects."""
    selected = {}
    for path, entry in entries.items():
        if entry["type"] == "tree" or not path.startswith(rule.src + "/"):
            continue
        rel = posixpath.relpath(path, rule.src)
        parts = rel.split("/")
        if len(parts) > 1 and not rule.recursive:
            continue
        if (
            parts[0] in rule.skip_dirs
            or "~" in parts[-1]
            or not fnmatch.fnmatch(parts[-1], rule.pattern)
        ):
            continue
        for found, real in expand(entries, rule.repo, rule.sha, path).items():
            selected[posixpath.join(rule.dest, posixpath.relpath(found, rule.src))] = (
                real
            )
    return selected


def collect(rule: Rule, entries: dict[str, dict]) -> dict[str, str]:
    """Like `select`, but a missing source directory yields nothing (and a warning)."""
    if not any(path.startswith(rule.src + "/") for path in entries):
        print(
            f"MISSING upstream path: {rule.repo}@{rule.sha[:8]}:{rule.src}",
            file=sys.stderr,
        )
        return {}
    return select(rule, entries)


def layer_regions(
    layout: kdb.Layout, cell: kdb.Cell, layer: tuple[int, int]
) -> kdb.Region:
    """Flattened region of one (layer, datatype) of `cell`."""
    index = layout.find_layer(*layer)
    return (
        kdb.Region(cell.begin_shapes_rec(index)) if index is not None else kdb.Region()
    )


def layer_keys(layout: kdb.Layout) -> set[tuple[int, int]]:
    """The set of (layer, datatype) pairs of a layout."""
    return {(info.layer, info.datatype) for info in layout.layer_infos()}


def oasis_string(text: str) -> str:
    """`text` as an OASIS a-string (printable ASCII only) would store it."""
    return "".join(c if " " <= c <= "~" else "*" for c in text)


def text_shapes(
    layout: kdb.Layout, cell: kdb.Cell
) -> list[tuple[int, int, str, int, int]]:
    """Sorted distinct (layer, datatype, string, x, y) of every flattened text of `cell`.

    Distinct, not a multiset: the OASIS writer drops exact duplicate texts (same
    layer, string and position in one cell), which carry no information. Strings are
    reduced to printable ASCII with `*` for the rest, as OASIS a-strings cannot hold
    other characters (KLayout writes a newline as `*`).
    """
    texts = []
    for index in layout.layer_indexes():
        info = layout.get_info(index)
        iterator = cell.begin_shapes_rec(index)
        while not iterator.at_end():
            shape = iterator.shape()
            if shape.is_text():
                text = shape.text.transformed(iterator.trans())
                texts.append(
                    (
                        info.layer,
                        info.datatype,
                        oasis_string(text.string),
                        text.x,
                        text.y,
                    )
                )
            iterator.next()
    return sorted(set(texts))


def verify_same_layout(gds: Path, oas: Path) -> None:
    """Raise unless `oas` has the same cells, geometry and text as `gds`."""
    ref, new = kdb.Layout(), kdb.Layout()
    ref.read(str(gds))
    new.read(str(oas))
    if ref.dbu != new.dbu or layer_keys(ref) != layer_keys(new):
        raise ValueError(f"{oas}: dbu or layers differ from {gds}")
    if {c.name for c in ref.top_cells()} != {c.name for c in new.top_cells()}:
        raise ValueError(f"{oas}: top cells differ from {gds}")
    for top in ref.top_cells():
        other = new.cell(top.name)
        for layer in layer_keys(ref):
            diff = layer_regions(ref, top, layer) ^ layer_regions(new, other, layer)
            if diff.count():
                raise ValueError(
                    f"{oas}: layer {layer} of {top.name} differs from {gds}"
                )
        if text_shapes(ref, top) != text_shapes(new, other):
            raise ValueError(f"{oas}: texts of {top.name} differ from {gds}")


def gds_to_oasis(data: bytes) -> bytes:
    """Convert GDS bytes to verified, compressed OASIS bytes."""
    with tempfile.TemporaryDirectory() as tmp:
        gds, oas = Path(tmp) / "in.gds", Path(tmp) / "out.oas"
        gds.write_bytes(data)
        layout = kdb.Layout()
        layout.read(str(gds))
        options = kdb.SaveLayoutOptions()
        options.format = "OASIS"
        options.oasis_compression_level = 10
        layout.write(str(oas), options)
        verify_same_layout(gds, oas)
        return oas.read_bytes()


def sha256(data: bytes) -> str:
    """Hex SHA-256 of `data`."""
    return hashlib.sha256(data).hexdigest()


def build_files(rules: Iterable[Rule]) -> list[dict[str, str]]:
    """Download everything the rules select and return manifest entries with `data`."""
    trees: dict[tuple[str, str], dict[str, dict]] = {}
    wanted: dict[str, tuple[Rule, str]] = {}
    for rule in rules:
        key = (rule.repo, rule.sha)
        if key not in trees:
            trees[key] = list_tree(*key)
        for dest, real in collect(rule, trees[key]).items():
            if dest in wanted:
                raise ValueError(f"duplicate destination {dest}")
            wanted[dest] = (rule, real)
    with ThreadPoolExecutor(max_workers=16) as pool:
        blobs = list(
            pool.map(
                lambda item: download(item[0].repo, item[0].sha, item[1]),
                wanted.values(),
            )
        )
    return [
        build_entry(dest, rule, real, blob)
        for (dest, (rule, real)), blob in zip(wanted.items(), blobs, strict=True)
    ]


def build_entry(dest: str, rule: Rule, real: str, blob: bytes) -> dict:
    """Convert GDS to OASIS when needed and describe the resulting file."""
    data = blob
    if dest.endswith(".gds"):
        dest = dest.removesuffix(".gds") + ".oas"
        data = gds_to_oasis(blob)
    if len(data) >= MAX_BYTES:
        raise ValueError(f"{dest} is {len(data)} bytes (limit {MAX_BYTES})")
    return {
        "dest": dest,
        "source": f"{rule.repo}@{rule.sha}:{real}",
        "source_sha256": sha256(blob),
        "sha256": sha256(data),
        "data": data,
    }


def sync() -> None:
    """Download, convert and write all assets plus the manifest."""
    entries = build_files(rule for flavour in FLAVOURS for rule in rules_for(flavour))
    for entry in entries:
        path = ROOT / entry["dest"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(entry.pop("data"))
    entries.sort(key=lambda entry: entry["dest"])
    MANIFEST.write_text(json.dumps(entries, indent=2) + "\n")
    print(f"synced {len(entries)} files")


def check() -> int:
    """Verify every manifest file exists with the recorded hash; return an exit code."""
    bad = []
    for entry in json.loads(MANIFEST.read_text()):
        path = ROOT / entry["dest"]
        if not path.is_file() or sha256(path.read_bytes()) != entry["sha256"]:
            bad.append(entry["dest"])
    for dest in bad:
        print(f"MISMATCH {dest}", file=sys.stderr)
    return 1 if bad else 0


def main() -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify files against the manifest (no network)",
    )
    if parser.parse_args().check:
        return check()
    sync()
    return 0


if __name__ == "__main__":
    sys.exit(main())
