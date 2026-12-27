"""Construit l'archive unique de distribution d'Agora.

    python tools/make_release.py

Produit release/Agora-<version>.zip, qui contient tout : le code, l'interface,
les visuels, les scripts de packaging (Windows, Android), la CI, et l'historique
Git complet (importable avec `git clone historique/agora-<version>.bundle`).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agora.config import VERSION  # noqa: E402

WORK = ROOT / "build" / "release"
OUT = ROOT / "release" / f"Agora-{VERSION}.zip"
PREFIX = f"Agora-{VERSION}"


def run(*args: str, cwd: Path = ROOT) -> None:
    subprocess.run(args, cwd=cwd, check=True)


def export_sources() -> Path:
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    tarball = ROOT / "build" / "agora.tar"
    with tarball.open("wb") as handle:
        subprocess.run(
            ["git", "archive", "--format=tar", f"--prefix={PREFIX}/", "HEAD"],
            cwd=ROOT,
            check=True,
            stdout=handle,
        )
    run("tar", "-xf", str(tarball), cwd=WORK)
    tarball.unlink()
    return WORK / PREFIX


def bundle_history(tree: Path) -> None:
    history = tree / "historique"
    history.mkdir(exist_ok=True)
    run("git", "bundle", "create", str(history / f"agora-{VERSION}.bundle"), "--all")


def make_zip(tree: Path) -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(tree.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(tree.parent).as_posix())
    return OUT


def main() -> None:
    tree = export_sources()
    bundle_history(tree)
    archive = make_zip(tree)
    size = archive.stat().st_size / 1024
    print(f"archive prête : {archive.relative_to(ROOT)} ({size:.0f} Ko)")


if __name__ == "__main__":
    main()
