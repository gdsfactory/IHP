"""Run Palace: ``$PALACE_BIN`` or ``palace`` on PATH (the MPI wrapper script), else ``$PALACE_DOCKER_IMAGE``.

Example::

    from tools.palace.run import run

    postpro = run("plate/config.json", processes=4)  # -> plate/postpro
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import gmsh

from tools.common.geometry import Model3D, mesh
from tools.common.solvers import find_binary

__all__ = ["run", "solve", "write_mesh"]


def run(config_path: str | Path, *, processes: int = 1) -> Path:
    """Run the config *config_path* in its directory on *processes* MPI ranks; returns its output directory.

    Raises:
        FileNotFoundError: no Palace binary and no ``PALACE_DOCKER_IMAGE``.
        subprocess.CalledProcessError: Palace failed (its output is in the exception, its stderr in a note).
    """
    config_path = Path(config_path).resolve()
    arguments = ["-np", str(processes), config_path.name]
    if binary := find_binary("PALACE_BIN", "palace"):
        command = [binary, *arguments]
    elif image := os.environ.get("PALACE_DOCKER_IMAGE"):
        mount = f"{config_path.parent}:/work"
        command = [
            "docker",
            "run",
            "--rm",
            "-v",
            mount,
            "-w",
            "/work",
            image,
            "palace",
            *arguments,
        ]
    else:
        raise FileNotFoundError(
            "palace not found: set PALACE_BIN, put palace on PATH or set PALACE_DOCKER_IMAGE"
        )
    try:
        subprocess.run(
            command, cwd=config_path.parent, capture_output=True, text=True, check=True
        )
    except subprocess.CalledProcessError as error:
        error.add_note(f"Palace stderr:\n{error.stderr}")
        raise
    output = json.loads(config_path.read_text())["Problem"]["Output"]
    return config_path.parent / output


def write_mesh(
    model: Model3D, path: str | Path, *, max_size: float, min_size: float
) -> Path:
    """Tetrahedral mesh of *model* (sizes in µm) written to *path* as gmsh 2.2 (physical tags = attributes)."""
    mesh(model, max_size=max_size, min_size=min_size, dim=3)
    gmsh.model.setCurrent(model.name)
    previous = gmsh.option.getNumber("Mesh.MshFileVersion")
    try:
        gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
        gmsh.write(str(path))
    finally:
        gmsh.option.setNumber("Mesh.MshFileVersion", previous)
    return Path(path)


def solve(
    model: Model3D,
    config: dict,
    directory: str | Path,
    *,
    max_size: float,
    min_size: float,
    processes: int = 1,
) -> Path:
    """Mesh *model* to ``config["Model"]["Mesh"]`` and write *config* (``config.json``) in *directory*, then
    :func:`run` it; returns the output directory."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    write_mesh(
        model, directory / config["Model"]["Mesh"], max_size=max_size, min_size=min_size
    )
    path = directory / "config.json"
    path.write_text(json.dumps(config, indent=2) + "\n")
    return run(path, processes=processes)
