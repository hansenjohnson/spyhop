"""0.109 (code review C3): the Python package built from pyproject.toml holds all of Spyhop: every subpackage
(spyhop/narwc was left out before), the web page's files and the report definitions. Spyhop isn't installed with
pip (the start files run it from its folder), but the package description should still be right."""
from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {"__pycache__"}


def _repo_files() -> set[str]:
    out = set()
    for p in (ROOT / "spyhop").rglob("*"):
        if p.is_file() and not SKIP_DIRS & set(p.parts) and p.suffix not in (".pyc", ".pyo"):
            out.add(p.relative_to(ROOT).as_posix())
    return out


def test_built_package_has_every_file(tmp_path):
    pytest.importorskip("setuptools")
    pytest.importorskip("wheel")
    src = tmp_path / "src"
    src.mkdir()
    shutil.copy(ROOT / "pyproject.toml", src)
    for f in ("README.md", "LICENSE"):
        if (ROOT / f).is_file():
            shutil.copy(ROOT / f, src)
    shutil.copytree(ROOT / "spyhop", src / "spyhop", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    out = tmp_path / "out"
    out.mkdir()
    r = subprocess.run([sys.executable, "-c", "import sys, setuptools.build_meta as b; print(b.build_wheel(sys.argv[1]))",
                        str(out)], cwd=src, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    whl = next(out.glob("*.whl"))
    with zipfile.ZipFile(whl) as z:
        names = {n for n in z.namelist() if n.startswith("spyhop/")}
    missing = sorted(_repo_files() - names)
    assert not missing, f"not in the built package: {missing[:20]}"
    for sub in (p.parent.relative_to(ROOT).as_posix() for p in (ROOT / "spyhop").rglob("__init__.py")):
        assert f"{sub}/__init__.py" in names


def test_guide_and_changelog_say_when_missing(monkeypatch, tmp_path):
    """The Guide and Changelog pages read docs/USER_GUIDE.md and CHANGELOG.md from Spyhop's folder; if one is
    missing the page says so rather than showing nothing."""
    from spyhop import server
    resp = server.App._markdown(tmp_path / "nope.md", "the user guide")
    assert "missing" in resp.text and "nope.md" in resp.text and "the user guide" in resp.text
    for name in ("CHANGELOG.md", "docs/USER_GUIDE.md"):
        assert (ROOT / name).is_file()
