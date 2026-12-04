"""Tests des options de la ligne de commande, générées d'après la config."""

import argparse

import pytest

from kijuma import config as c
from kijuma import options
from kijuma.options import (
    Many,
    add_config_arguments,
    apply_overrides,
    evaluate,
    overrides_of,
    parse,
    set_overrides,
    spec_of,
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
    assert by_name["animated_votes"].group.startswith("Rendu 3D")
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
    assert parsed("--cardboard=Carton-1-0-0").cardboard == ("Carton", (1, 0, 0))


def test_nested_values_are_read_like_python() -> None:
    """Un tuple de tuples de longueur libre s'écrit comme en Python."""
    value = parsed("--dials=(('A', (0, 0, 0)),)").dials
    assert value == (("A", (0, 0, 0)),)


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


def test_specs_follow_the_default_value_and_the_annotation() -> None:
    """Le type vient de la valeur par défaut, et `tuple[T, ...]` est de longueur libre."""
    assert spec_of((1, "a")) == ("number", "text")
    by_name = {option.name: option for option in options.options()}
    assert by_name["animated_votes"].spec == Many("number")
    assert by_name["proposal_text_content"].spec == Many("text")


def test_derived_values_follow_a_changed_value() -> None:
    """Les valeurs calculées d'après une autre sont recalculées avec la valeur donnée."""
    values = evaluate({"base_size": c.base_size + 10})
    assert values["dial_diam"] == c.dial_diam + 10
    assert values["dial_travel"] == c.dial_travel
    assert values["base_wrap_slot_arc_angle"] == c.base_wrap_slot_arc_angle


def test_overrides_replace_the_loaded_config() -> None:
    """Les valeurs données, et celles qui en dépendent, remplacent celles de la config."""
    set_overrides({"base_size": c.base_size + 10})
    assert c.base_size == options.OVERRIDES["base_size"]
    assert c.dial_diam == c.base_size - 5
    # Un rechargement de la config les reprend
    namespace = dict(vars(c))
    namespace["base_size"] = 0
    apply_overrides(namespace)
    assert namespace["base_size"] == options.OVERRIDES["base_size"]


def test_overrides_given_again_replace_the_previous_ones() -> None:
    """Ce qui n'est plus donné revient à la valeur du fichier."""
    before = c.base_size
    set_overrides({"base_size": before + 10})
    set_overrides({})
    assert c.base_size == before
    assert c.dial_diam == before - 5
