"""Tests du rechargement des modules par le watcher."""

import importlib
import sys
from pathlib import Path
from types import ModuleType

import pytest

from kijuma import options
from kijuma.watcher import (
    config_files,
    config_stamp,
    is_watched,
    protected_modules,
    run_module,
)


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


def test_protected_modules_leave_the_model_to_the_reload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le modèle, même déjà importé, est rechargé : ni lui ni la config ne sont gardés."""
    for name in ("kijuma.config", "kijuma.base", "kijuma.export", "kijuma.cli"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    protected = protected_modules()
    assert not protected & {"kijuma.config", "kijuma.base", "kijuma.export"}
    # Le reste est gardé : le paquet, les modules qui portent l'état, les autres paquets
    assert {"kijuma", "kijuma.cli", "kijuma.options", "kijuma.watcher", "json"} <= protected


def test_config_files_are_the_default_one_and_the_given_one(tmp_path: Path) -> None:
    """Le watcher surveille `config.yml`, et le fichier donné avec `--config`."""
    assert config_files() == (options.CONFIG,)
    file = tmp_path / "kijuma.yml"
    file.write_text("materials:\n  rivets:\n    diam: 7\n")
    options.use_config_file(file)
    try:
        assert config_files() == (options.CONFIG, file)
    finally:
        options.use_config_file(None)


def test_watched_files_are_the_sources_and_the_config_files_of_any_name(
    tmp_path: Path,
) -> None:
    """Un fichier de config est surveillé quelle que soit son extension, pas les autres."""
    given = tmp_path / "ma.conf"
    other = tmp_path / "autre.conf"
    watched = is_watched((given,))
    assert watched(None, str(given))
    assert watched(None, str(tmp_path / "modele.py"))
    assert watched(None, str(tmp_path / "autre.yml"))
    assert not watched(None, str(other))
    assert not watched(None, str(tmp_path / "__pycache__" / "x.py"))


def test_reload_config_file_rereads_the_given_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Le fichier donné est relu après un changement, et refusé s'il est invalide."""
    assert options.reload_config_file()  # sans fichier donné
    file = tmp_path / "kijuma.yml"
    file.write_text("materials:\n  rivets:\n    diam: 7\n")
    options.use_config_file(file)
    try:
        file.write_text("materials:\n  rivets:\n    diam: 8\n")
        assert options.reload_config_file()
        assert options.OVERRIDES == {"materials_rivets_diam": 8}
        file.write_text("materials:\n  rivets:\n    diam: grand\n")
        assert not options.reload_config_file()
        assert options.OVERRIDES == {
            "materials_rivets_diam": 8,
        }  # les valeurs d'avant sont gardées
        assert "Config invalide" in capsys.readouterr().out
    finally:
        options.use_config_file(None)


def test_config_stamp_changes_when_the_file_is_replaced(tmp_path: Path) -> None:
    """Un fichier remplacé par un autre (comme `git apply`) change son état."""
    file = tmp_path / "config.yml"
    file.write_text("a: 1\n")
    before = config_stamp((file,))
    assert config_stamp((file,)) == before

    new = tmp_path / "config.yml.new"
    new.write_text("a: 1\n")
    new.replace(file)
    assert config_stamp((file,)) != before

    file.unlink()
    assert config_stamp((file,)) == (None,)
