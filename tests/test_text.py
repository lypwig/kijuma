"""Vérifie le texte gravé d'un seul trait, lissé."""

import pytest
from build123d import *

from kijuma.text import text_strokes

SAMPLE = "Proposition"  # contient des lettres fermées, à angles vifs et à boucle


def test_text_curves_are_smooth_but_corners_stay_sharp() -> None:
    """Les courbes du texte sont lissées, et les angles marqués séparent des courbes."""
    strokes = text_strokes(SAMPLE, 12)
    kinds = {e.geom_type for s in strokes for e in s.edges()}
    assert GeomType.BSPLINE in kinds
    assert GeomType.LINE in kinds
    # Un trait à angle vif (le « P », le « t ») est fait de plusieurs courbes
    assert any(len(s.edges()) > 1 for s in strokes)


def test_long_straight_segments_stay_straight() -> None:
    """La barre verticale du « t » reste droite, et n'est pas courbée avec son crochet."""
    stem = max(text_strokes("t", 12), key=lambda s: s.length).edges()[0]
    assert stem.geom_type == GeomType.LINE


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


def test_self_crossing_stroke_is_cut_at_the_crossing() -> None:
    """Le « 8 » se croise : il est coupé en traits simples qui ne se croisent plus."""
    strokes = text_strokes("8", 5)
    assert len(strokes) > 1
    assert any(s.is_closed for s in strokes)
