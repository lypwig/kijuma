"""Vérifie le texte gravé d'un seul trait, avec la police monoligne de build123d."""

import pytest
from build123d import *

from kijuma.text import text_strokes

SAMPLE = "Proposition"  # contient des lettres fermées, à angles vifs et à boucle


def test_text_is_made_of_open_or_closed_strokes() -> None:
    """Le texte est un ensemble de traits (des fils), sans surface."""
    strokes = text_strokes(SAMPLE, 12)
    assert strokes
    assert all(isinstance(s, Wire) for s in strokes)
    assert pytest.approx(0, abs=1e-3) == Compound(strokes).bounding_box().size.Z


def test_text_height_follows_the_size() -> None:
    """Un texte deux fois plus grand est deux fois plus haut."""
    small = Compound(text_strokes(SAMPLE, 5)).bounding_box()
    big = Compound(text_strokes(SAMPLE, 10)).bounding_box()
    assert pytest.approx(2 * small.size.Y, rel=0.05) == big.size.Y


def test_new_line_stacks_centered_lines_around_the_origin() -> None:
    """Un retour à la ligne empile les lignes, centrées sur l'origine."""
    single = Compound(text_strokes("Kijuma", 5)).bounding_box()
    spacing = 8
    box = Compound(text_strokes("Kijuma\nKi", 5, spacing)).bounding_box()
    # La 2e ligne, plus courte, est centrée sous la 1re : l'ensemble garde sa largeur
    assert pytest.approx(single.size.X, abs=1e-3) == box.size.X
    assert pytest.approx(0, abs=1e-3) == box.center().X
    assert pytest.approx(0, abs=1e-3) == box.center().Y
    assert single.size.Y + spacing / 2 < box.size.Y  # la moitié de l'écart, au moins
    # Sans écart, ou sans retour, le texte est celui d'une seule ligne
    trailing = Compound(text_strokes("Kijuma\n", 5)).bounding_box()
    assert pytest.approx(single.size.X, abs=1e-3) == trailing.size.X


def test_empty_text_has_no_stroke() -> None:
    """Un texte vide, ou fait d'espaces, n'a aucun trait."""
    assert text_strokes("", 5) == []
    assert text_strokes(" \n ", 5) == []
