"""Tests du rechargement des modules par le watcher."""

import importlib
import sys
from pathlib import Path

import pytest

from kijuma.watcher import run_module


def test_run_module_reloads_modules_imported_with_from_import(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Un `from . import config` voit la nouvelle valeur du fichier modifié."""
    package = tmp_path / "pkg_reload"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "cfg.py").write_text("value = 1\n")
    (package / "main.py").write_text("from . import cfg\nprint('value', cfg.value)\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    # Comme `kijuma`, le paquet est importé avant le watcher : il n'est pas rechargé
    importlib.import_module("pkg_reload")
    protected = set(sys.modules)
    try:
        run_module("pkg_reload.main", protected)
        (package / "cfg.py").write_text("value = 22\n")
        run_module("pkg_reload.main", protected)
    finally:
        for name in [n for n in sys.modules if n.startswith("pkg_reload")]:
            del sys.modules[name]
    assert capsys.readouterr().out.count("value 22") == 1
