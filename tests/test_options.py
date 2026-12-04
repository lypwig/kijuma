"""Tests de la lecture de la config, de `config.yml` et du fichier donné avec `--config`."""

import importlib
from pathlib import Path

import pytest

from kijuma import config as c
from kijuma import options
from kijuma.options import load_file, read_options, set_overrides, stub_text


def test_yaml_entries_are_named_after_their_section() -> None:
    """Une valeur sous une section est `section_nom`, et un `#` entre guillemets reste."""
    found = read_options(
        "plat: 1  # au 1er niveau\n"
        "rendu:  # Rendu\n"
        "  # --- Texte ---\n"
        '  texte: "a # b"  # un texte\n'
        "  liste: [1, 2]  # nombres (liste)\n"
        "  couple: [1, 2]  # nombres\n",
        "test.yml",
    )
    assert [(o.name, o.value, o.free) for o in found] == [
        ("plat", 1, False),
        ("rendu_texte", "a # b", False),
        ("rendu_liste", (1, 2), True),
        ("rendu_couple", (1, 2), False),
    ]


def test_invalid_yaml_value_is_reported_with_its_line() -> None:
    """Une valeur YAML invalide donne une erreur claire, avec son fichier et sa ligne."""
    with pytest.raises(ValueError, match=r"test\.yml, ligne 2"):
        read_options("a: 1\nb: [1, 2\n", "test.yml")


def test_yaml_value_outside_a_section_is_refused() -> None:
    """Une valeur indentée sans section est une erreur, avec sa ligne."""
    with pytest.raises(ValueError, match="ligne 1"):
        read_options("  a: 1\n", "test.yml")


def test_type_stub_is_up_to_date() -> None:
    """`config.pyi` correspond à `config.yml` : sinon, `uv run poe stub`."""
    assert options.STUB.read_text(encoding="utf-8") == stub_text()


def test_overrides_replace_the_loaded_config() -> None:
    """Les valeurs données remplacent celles de la config, et un rechargement les garde."""
    set_overrides({"base_size": c.base_size + 10})
    assert c.base_size == options.OVERRIDES["base_size"]
    c.base_size = 0
    importlib.reload(c)
    assert c.base_size == options.OVERRIDES["base_size"]


def test_overrides_given_again_replace_the_previous_ones() -> None:
    """Ce qui n'est plus donné revient à la valeur du fichier."""
    before = c.base_size
    set_overrides({"base_size": before + 10})
    set_overrides({})
    assert c.base_size == before


def write(tmp_path: Path, text: str) -> Path:
    """Écrit un fichier de config, et retourne son chemin."""
    file = tmp_path / "kijuma.yml"
    file.write_text(text)
    return file


def test_load_file_gives_only_the_values_it_has(tmp_path: Path) -> None:
    """Le fichier donne les valeurs à changer, avec leurs listes en tuples."""
    file = write(tmp_path, "rivet:\n  diam: 7\n  head: [9, 2]\nbase:\n  size: 150\n")
    assert load_file(file) == {"rivet_diam": 7, "rivet_head": (9, 2), "base_size": 150}


def test_load_file_accepts_the_default_config(tmp_path: Path) -> None:
    """`config.yml`, copié, est un fichier de config valide qui redonne ses valeurs."""
    file = write(tmp_path, options.CONFIG.read_text(encoding="utf-8"))
    assert load_file(file) == {o.name: o.value for o in options.options()}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("rivet:\n  inconnue: 1\n", "valeur inconnue 'rivet_inconnue'"),
        ("rivet:\n  diam: grand\n", "rivet_diam doit être de type nombre"),
        ("rivet:\n  head: [1, 2, 3]\n", "rivet_head doit avoir 2 valeurs"),
        ("rivet:\n  diam: [1\n", "ligne 2"),
    ],
)
def test_load_file_is_checked(tmp_path: Path, text: str, message: str) -> None:
    """Une valeur inconnue, d'un autre type ou de la mauvaise longueur est refusée."""
    with pytest.raises(ValueError, match=message):
        load_file(write(tmp_path, text))


def test_load_file_accepts_any_length_for_a_free_list(tmp_path: Path) -> None:
    """Une liste de longueur libre, marquée `(liste)`, a n'importe quelle taille."""
    file = write(tmp_path, "animated:\n  votes: [1, 2, 3]\n")
    assert load_file(file) == {"animated_votes": (1, 2, 3)}


def test_load_file_refuses_a_missing_file(tmp_path: Path) -> None:
    """Un fichier absent est refusé avec un message."""
    with pytest.raises(ValueError, match="illisible"):
        load_file(tmp_path / "absent.yml")
