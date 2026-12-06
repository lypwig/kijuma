"""Tests de la lecture de la config, de `config.yml` et du fichier donné avec `--config`."""

import importlib
from pathlib import Path

import pytest

from kijuma import config as c
from kijuma import options
from kijuma.options import load_file, read_options, set_overrides, stub_text


def test_yaml_entries_are_named_after_their_section_and_group() -> None:
    """Une valeur est `section_groupe_nom`, et un `#` entre guillemets reste."""
    found = read_options(
        "rendu:  # Rendu\n"
        "\n"
        "  # Texte\n"
        "  titre:\n"
        '    texte: "a # b"  # un texte\n'
        "    liste: [1, 2]  # nombres\n"
        "\n"
        "  autre:\n"
        "    nombre: 3\n"
        "suite:\n"
        "  groupe:\n"
        "    nombre: 4\n",
        "test.yml",
    )
    assert [(o.name, o.value) for o in found] == [
        ("rendu_titre_texte", "a # b"),
        ("rendu_titre_liste", (1, 2)),
        ("rendu_autre_nombre", 3),
        ("suite_groupe_nombre", 4),
    ]


def test_yaml_value_can_span_several_lines() -> None:
    """Une liste de dictionnaires peut être écrite sur plusieurs lignes."""
    found = read_options(
        "s:\n  g:\n    a:  # tailles\n"
        "      - {w: 1, h: 2}  # un\n"
        "      - {w: 3, h: 4}\n"
        "    b: 5\n",
        "test.yml",
    )
    assert [(o.name, o.value) for o in found] == [
        ("s_g_a", ({"w": 1, "h": 2}, {"w": 3, "h": 4})),
        ("s_g_b", 5),
    ]


def test_invalid_yaml_value_is_reported_with_its_line() -> None:
    """Une valeur YAML invalide donne une erreur claire, avec son fichier et sa ligne."""
    with pytest.raises(ValueError, match=r"test\.yml, ligne 4"):
        read_options("s:\n  g:\n    a: 1\n    b: [1, 2\n", "test.yml")


@pytest.mark.parametrize(
    "text",
    [
        "a: 1\n",
        "  a: 1\n",
        "s:\n  a: 1\n",
        "s:\n  g:\n    a: 1\nb: 2\n",
        "s:\n  g:\n    a: 1\n  b: 2\n",
    ],
)
def test_yaml_value_not_at_the_third_level_is_refused(text: str) -> None:
    """Une valeur au 1er ou au 2e niveau est une erreur, avec sa ligne."""
    with pytest.raises(ValueError, match=r"ligne \d+ : \w+ doit être sous une section"):
        read_options(text, "test.yml")


def test_yaml_level_deeper_than_the_value_is_refused() -> None:
    """Un 4e niveau est une erreur, avec sa ligne."""
    with pytest.raises(ValueError, match=r"ligne 4 : h est au 4e niveau"):
        read_options("s:\n  g:\n    a: 1\n    h:\n      b: 2\n", "test.yml")


def test_type_stub_is_up_to_date() -> None:
    """`config.pyi` correspond à `config.yml` : sinon, `uv run poe stub`."""
    assert options.STUB.read_text(encoding="utf-8") == stub_text()


def test_overrides_replace_the_loaded_config() -> None:
    """Les valeurs données remplacent celles de la config, et un rechargement les garde."""
    set_overrides(
        {"merit_profile_display_stand_size": c.merit_profile.display_stand.size + 10},
    )
    assert (
        c.merit_profile.display_stand.size
        == options.OVERRIDES["merit_profile_display_stand_size"]
    )
    c.merit_profile.display_stand.size = 0
    importlib.reload(c)
    assert (
        c.merit_profile.display_stand.size
        == options.OVERRIDES["merit_profile_display_stand_size"]
    )


def test_overrides_given_again_replace_the_previous_ones() -> None:
    """Ce qui n'est plus donné revient à la valeur du fichier."""
    before = c.merit_profile.display_stand.size
    set_overrides({"merit_profile_display_stand_size": before + 10})
    set_overrides({})
    assert c.merit_profile.display_stand.size == before


def write(tmp_path: Path, text: str) -> Path:
    """Écrit un fichier de config, et retourne son chemin."""
    file = tmp_path / "kijuma.yml"
    file.write_text(text)
    return file


def test_load_file_gives_only_the_values_it_has(tmp_path: Path) -> None:
    """Le fichier donne les valeurs à changer, avec leurs listes en tuples."""
    file = write(
        tmp_path,
        "construction:\n  rivets:\n    diam: 7\n    head_diam: 9\n"
        "merit_profile:\n  display_stand:\n    size: 150\n",
    )
    assert load_file(file) == {
        "construction_rivets_diam": 7,
        "construction_rivets_head_diam": 9,
        "merit_profile_display_stand_size": 150,
    }


def test_load_file_accepts_the_default_config(tmp_path: Path) -> None:
    """`config.yml`, copié, est un fichier de config valide qui redonne ses valeurs."""
    file = write(tmp_path, options.CONFIG.read_text(encoding="utf-8"))
    assert load_file(file) == {o.name: o.value for o in options.options()}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "construction:\n  rivets:\n    inconnue: 1\n",
            "valeur inconnue 'construction_rivets_inconnue'",
        ),
        (
            "construction:\n  rivets:\n    diam: grand\n",
            "construction_rivets_diam doit être de type nombre",
        ),
        (
            "construction:\n  rivets:\n    head_diam: [1, 2]\n",
            "construction_rivets_head_diam doit être de type nombre",
        ),
        ("construction:\n  rivets:\n    diam: [1\n", "ligne 3"),
    ],
)
def test_load_file_is_checked(tmp_path: Path, text: str, message: str) -> None:
    """Une valeur inconnue, ou d'un autre type est refusée."""
    with pytest.raises(ValueError, match=message):
        load_file(write(tmp_path, text))


def test_load_file_accepts_any_length_for_a_list(tmp_path: Path) -> None:
    """Une liste a n'importe quelle taille."""
    file = write(tmp_path, "merit_profile:\n  dials:\n    votes: [1, 2, 3]\n")
    assert load_file(file) == {"merit_profile_dials_votes": (1, 2, 3)}


def test_load_file_refuses_a_missing_file(tmp_path: Path) -> None:
    """Un fichier absent est refusé avec un message."""
    with pytest.raises(ValueError, match="illisible"):
        load_file(tmp_path / "absent.yml")
