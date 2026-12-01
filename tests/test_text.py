"""Vérifie le texte gravé d'un seul trait, lissé puis épaissi."""

import pytest
from build123d import *

from kijuma.text import stroke_face, text_strokes

SAMPLE = "Proposition"  # contient des lettres fermées, à angles vifs et à boucle


def test_closed_letters_are_not_filled() -> None:
    """Un trait fermé, comme le « o », reste un anneau, au lieu d'être rempli."""
    closed = [s for s in text_strokes(SAMPLE, 12) if s.is_closed]
    assert closed
    for stroke in closed:
        assert len(stroke_face(stroke).inner_wires()) == 1


def test_text_curves_are_smooth_but_corners_stay_sharp() -> None:
    """Les courbes du texte sont lissées, et les angles marqués séparent des courbes."""
    strokes = text_strokes(SAMPLE, 12)
    kinds = {e.geom_type for s in strokes for e in s.edges()}
    assert GeomType.BSPLINE in kinds
    assert GeomType.LINE in kinds
    # Un trait à angle vif (le « P », le « t ») est fait de plusieurs courbes
    assert any(len(s.edges()) > 1 for s in strokes)


@pytest.mark.parametrize("text", ["Proposition", "abcdefghijklmnopqrstuvwxyz", "ABC 0123"])
def test_every_letter_can_be_thickened(text: str) -> None:
    """Tous les traits du texte, y compris ceux qui bouclent (le « e »), s'épaississent."""
    for stroke in text_strokes(text, 12):
        assert stroke_face(stroke).is_valid


def test_long_straight_segments_stay_straight() -> None:
    """La barre verticale du « t » reste droite, et n'est pas courbée avec son crochet."""
    stem = max(text_strokes("t", 12), key=lambda s: s.length).edges()[0]
    assert stem.geom_type == GeomType.LINE


@pytest.mark.parametrize("size", [5, 3.8, 3.5, 3])
@pytest.mark.parametrize("digit", "0123456789")
def test_every_digit_can_be_thickened_at_card_size(digit: str, size: float) -> None:
    """
    Les chiffres s'épaississent, dont le « 6 » qui se touche, le « 8 » qui se croise.

    Le ventre du « 5 », une longue courbe presque fermée, fait échouer le décalage de
    OpenCascade en dessous de 4 : le trait est alors coupé en morceaux, puis refusionné.
    """
    for stroke in text_strokes(digit, size):
        face = stroke_face(stroke)
        assert face.is_valid
        assert len(face.faces()) == 1


def test_self_crossing_stroke_is_cut_at_the_crossing() -> None:
    """Le « 8 » se croise : il est coupé en traits simples qui ne se croisent plus."""
    strokes = text_strokes("8", 5)
    assert len(strokes) > 1
    assert any(s.is_closed for s in strokes)
