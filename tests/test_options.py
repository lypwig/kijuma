"""Tests des options de la ligne de commande, générées d'après la config."""

import argparse
import importlib

import pytest

from kijuma import config as c
from kijuma import options
from kijuma.options import (
    Many,
    add_config_arguments,
    overrides_of,
    parse,
    read_options,
    set_overrides,
    spec_of,
    stub_text,
    to_text,
)


def parsed(*argv: str) -> argparse.Namespace:
    """Retourne les options données, analysées avec celles de la config."""
    parser = argparse.ArgumentParser()
    add_config_arguments(parser)
    return parser.parse_args(argv)


def test_every_config_value_is_an_option() -> None:
    """Chaque valeur de la config a une option, de même nom avec des tirets."""
    flags = {option.flag for option in options.options()}
    assert "--base-size" in flags
    assert "--animated-votes" in flags
    assert all(flag == flag.lower() and "_" not in flag for flag in flags)


def test_help_and_groups_come_from_the_comments() -> None:
    """Le commentaire de chaque valeur est son aide, les titres sont les groupes."""
    by_name = {option.name: option for option in options.options()}
    assert by_name["animated_votes"].help
    assert by_name["animated_votes"].group == "Animation du rendu 3D"
    assert by_name["animated_votes"].help in argparse.ArgumentParser.format_help(
        _parser(),
    )


def _parser() -> argparse.ArgumentParser:
    """Retourne un analyseur avec les options de la config."""
    parser = argparse.ArgumentParser(prog="kijuma")
    add_config_arguments(parser)
    return parser


def test_tuples_are_written_with_dashes_or_x() -> None:
    """Les tuples de nombres s'écrivent avec des tirets ou des x, les tailles avec x."""
    assert parsed("--animated-votes=5-5-5-5-5").animated_votes == (5, 5, 5, 5, 5)
    assert parsed("--animated-votes", "1x2").animated_votes == (1, 2)
    assert parsed("--export-paper-sheet-size=700x500").export_paper_sheet_size == (700, 500)
    assert parsed("--proposal-size=150x52.5").proposal_size == (150, 52.5)


def test_tuples_of_text_and_mixed_values() -> None:
    """Les textes sont séparés par des tirets, et un tuple peut mêler texte et nombres."""
    assert parsed("--proposal-text-content=Pizza-Burger").proposal_text_content == (
        "Pizza",
        "Burger",
    )
    assert parsed("--proposal-text-content=A\\-B-C").proposal_text_content == ("A-B", "C")
    assert parsed("--export-cut-line=0.5-red-1 1").export_cut_line == (0.5, "red", "1 1")
    assert parsed("--dials-colors=aaa-0f0").dials_colors == ("aaa", "0f0")


def test_nested_values_are_read_like_python() -> None:
    """Un tuple de tuples de longueur libre s'écrit comme en Python."""
    assert parse("(('A', (0, 0, 0)),)", None) == (("A", (0, 0, 0)),)


def test_flags_have_a_negative_form() -> None:
    """Un booléen s'active avec `--nom` et se désactive avec `--no-nom`."""
    assert parsed("--export-cardboard-mirror").export_cardboard_mirror is True
    assert parsed("--no-export-cardboard-mirror").export_cardboard_mirror is False


def test_options_not_given_are_absent() -> None:
    """Une option absente n'est pas dans le résultat : la config reste ce qu'elle est."""
    assert overrides_of(parsed()) == {}
    assert overrides_of(parsed("--base-size=100")) == {"base_size": 100}


@pytest.mark.parametrize(
    "argv",
    [["--animated-votes=a-b"], ["--export-paper-sheet-size=700"], ["--base-size=grand"]],
)
def test_invalid_values_are_refused(
    argv: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Une valeur invalide fait échouer la commande avec une erreur d'usage."""
    with pytest.raises(SystemExit):
        parsed(*argv)
    assert "usage" in capsys.readouterr().err


def test_values_written_back_are_read_the_same() -> None:
    """La valeur par défaut affichée dans l'aide se relit en la même valeur."""
    for option in options.options():
        if option.spec in (None, "flag") or not option.spec:
            continue
        text = to_text(option.default, option.spec, option.name)
        if isinstance(option.default, str) and not text:
            continue
        assert parse(text, option.spec) == option.default, option.name


def test_specs_follow_the_default_value_and_the_list_mark() -> None:
    """Le type vient de la valeur par défaut, et "(liste)" marque une liste libre."""
    assert spec_of((1, "a")) == ("number", "text")
    by_name = {option.name: option for option in options.options()}
    assert by_name["animated_votes"].spec == Many("number")
    assert by_name["proposal_text_content"].spec == Many("text")


def test_overrides_replace_the_loaded_config() -> None:
    """Les valeurs données remplacent celles de la config, et un rechargement les garde."""
    set_overrides({"base_size": c.base_size + 10})
    assert c.base_size == options.OVERRIDES["base_size"]
    # Un rechargement de la config les reprend
    c.base_size = 0
    importlib.reload(c)
    assert c.base_size == options.OVERRIDES["base_size"]


def test_overrides_given_again_replace_the_previous_ones() -> None:
    """Ce qui n'est plus donné revient à la valeur du fichier."""
    before = c.base_size
    set_overrides({"base_size": before + 10})
    set_overrides({})
    assert c.base_size == before


def test_yaml_entries_have_their_comment_group_and_list_mark() -> None:
    """Une entrée a son aide et son groupe, et un `#` entre guillemets reste dedans."""
    found = read_options(
        "plat: 1  # au 1er niveau\n"
        "rendu:  # Rendu\n"
        "  # --- Texte ---\n"
        '  texte: "a # b"  # aide du texte\n'
        "  liste: [1, 2]  # nombres (liste)\n"
        "  couple: [1, 2]  # nombres\n",
    )
    assert [(o.name, o.default, o.help, o.group) for o in found] == [
        ("plat", 1, "au 1er niveau", ""),
        ("rendu_texte", "a # b", "aide du texte", "Rendu — Texte"),
        ("rendu_liste", (1, 2), "nombres (liste)", "Rendu — Texte"),
        ("rendu_couple", (1, 2), "nombres", "Rendu — Texte"),
    ]
    assert [o.spec for o in found[1:]] == ["text", Many("number"), ("number", "number")]


def test_yaml_value_outside_a_section_is_refused() -> None:
    """Une valeur indentée sans section est une erreur, avec sa ligne."""
    with pytest.raises(ValueError, match="ligne 1"):
        read_options("  a: 1\n")


def test_invalid_yaml_value_is_reported_with_its_line() -> None:
    """Une valeur YAML invalide donne une erreur claire, avec sa ligne."""
    with pytest.raises(ValueError, match="ligne 2"):
        read_options("a: 1\nb: [1, 2\n")


def test_type_stub_is_up_to_date() -> None:
    """`config.pyi` correspond à `config.yml` : sinon, `uv run poe stub`."""
    assert options.STUB.read_text(encoding="utf-8") == stub_text()
