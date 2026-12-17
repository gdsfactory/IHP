#!/usr/bin/env bash
# Build FastCap2, FastHenry2 and FasterCap from pinned upstream sources into ~/.local/bin (or $PREFIX/bin).
#
# Usage: tools/install_solvers.sh [fastcap2] [fasthenry] [fastercap]   (no argument: all three)
#
# Idempotent: a solver already in $PREFIX/bin is skipped (delete it to rebuild). Each source is cloned into a
# temporary directory, checked out at the commit pinned in docs/gap_analysis.md, built and copied; the temporary
# directory is removed afterwards.
#
# Prerequisites: git, make, a C compiler (FastCap2, FastHenry2); for FasterCap also cmake and a C++ compiler
# (its console build needs no wxWidgets on the iic-jku fork; the upstream one may want wxWidgets).
#
# Palace is not built here: install it with Spack (`spack install palace`) or the Apptainer recipe in
# awslabs/palace (singularity/), then put its `palace` wrapper on PATH, or set PALACE_BIN; the tools also take a
# Docker image of your own through PALACE_DOCKER_IMAGE. The tools find the others through PATH or
# FASTCAP_BIN / FASTERCAP_BIN / FASTHENRY_BIN.
set -euo pipefail

PREFIX="${PREFIX:-$HOME/.local}"
BIN="$PREFIX/bin"
mkdir -p "$BIN"

build() {  # name repo commit binary build-command...
    local name=$1 repo=$2 commit=$3 binary=$4
    shift 4
    if [ -x "$BIN/$binary" ]; then
        echo "$name: $BIN/$binary already there, skipped"
        return
    fi
    local work
    work="$(mktemp -d)"
    trap 'rm -rf "$work"' RETURN
    git clone --quiet "$repo" "$work/src"
    git -C "$work/src" checkout --quiet "$commit"
    (cd "$work/src" && "$@")
    local built
    built="$(find "$work/src" -type f -name "$binary" -perm -u+x | head -n 1)"
    if [ -z "$built" ]; then
        echo "$name: build finished but no $binary binary found" >&2
        return 1
    fi
    cp "$built" "$BIN/$binary"
    echo "$name: installed $BIN/$binary"
}

wanted=("$@")
[ ${#wanted[@]} -eq 0 ] && wanted=(fastcap2 fasthenry fastercap)
for solver in "${wanted[@]}"; do
    case $solver in
    fastcap2)
        build FastCap2 https://github.com/ediloren/FastCap2 \
            ec3479ebdbfe0e6dbc6eda33ca170d525a7423ee fastcap make all ;;
    fasthenry)
        build FastHenry2 https://github.com/ediloren/FastHenry2 \
            363e43ed57ad3b9affa11cba5a86624fad0edaa9 fasthenry make all ;;
    fastercap)
        build FasterCap https://github.com/ediloren/FasterCap \
            b42179a8fdd25ab42fe45527282b4a738d7e7f87 FasterCap \
            sh -c 'cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j' ;;
    *)
        echo "unknown solver $solver (fastcap2, fasthenry, fastercap)" >&2
        exit 2 ;;
    esac
done
case ":$PATH:" in
*":$BIN:"*) ;;
*) echo "add $BIN to PATH" ;;
esac
