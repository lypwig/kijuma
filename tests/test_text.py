"""Vérifie le texte gravé d'un seul trait, lissé."""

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


def test_self_crossing_stroke_is_cut_at_the_crossing() -> None:
    """Le « 8 » se croise : il est coupé en traits simples qui ne se croisent plus."""
    strokes = text_strokes("8", 5)
    assert len(strokes) > 1
    assert any(s.is_closed for s in strokes)
