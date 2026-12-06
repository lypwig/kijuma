"""Tests du cadran de fond : demi-disque de papier fixe, tenu par le tenon droit."""

from math import cos, hypot, pi, radians, sin

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.assembly import merit_profile
from kijuma.backdrop import backdrop, backdrop_face, backdrop_slot, slot_lowest
from kijuma.foot import foot_axes, window_height
from kijuma.pieces import backdrop_pieces
from kijuma.strips import strips

TOLERANCE = 0.01  # mm


@pytest.fixture(scope="module")
def outline() -> Face:
    """Retourne le contour du cadran de fond."""
    return backdrop_face()


def test_backdrop_is_a_half_disc_with_a_hole_and_a_slot(outline: Face) -> None:
    """Le fond est un demi-disque des cadrans, percé du rivet et de la fente."""
    assert outline.is_valid
    box = outline.bounding_box()
    assert pytest.approx(u.dial_radius, abs=TOLERANCE) == box.max.Y
    assert pytest.approx(u.dial_radius, abs=0.1) == box.max.X
    # Il s'arrête sous la fente, loin du haut : ce n'est qu'un demi-disque
    assert -c.merit_profile.backdrop.slot_margin - c.construction.rivets.diam < box.min.Y
    assert pi * u.dial_radius**2 / 2 < outline.area < 0.55 * pi * u.dial_radius**2
    lengths = sorted(w.length for w in outline.inner_wires())
    assert len(lengths) == 2  # noqa: PLR2004 - le rivet, et la fente
    assert pytest.approx(pi * c.construction.rivets.diam, abs=TOLERANCE) == lengths[0]


def test_backdrop_surrounds_the_rivet_and_the_slot(outline: Face) -> None:
    """Le papier entoure le rivet et la fente de `slot_margin` au moins."""
    margin = c.merit_profile.backdrop.slot_margin
    assert (
        -c.construction.rivets.diam / 2 - margin + TOLERANCE > outline.bounding_box().min.Y
    )
    assert slot_lowest() - margin < 0  # le bord plat est sous l'horizontale du rivet
    # Autour de la fente, il reste un peu de papier de chaque côté
    slot = backdrop_slot()
    far = slot.length / 2 + margin
    angle = radians(slot.angle)
    tip = Vector(slot.center[0] + far * cos(angle), slot.center[1] + far * sin(angle), 0)
    assert outline.is_inside(tip)


def test_backdrop_hides_the_foot_window(outline: Face) -> None:
    """Le haut de la fenêtre du pied, visible dans la découpe en V, est couvert."""
    foot = c.merit_profile.foot
    along, up = foot_axes()
    half = foot.width / 2
    for side in (-1, 1):
        corner = Vector(
            foot.x + side * half * along[0] + window_height() * up[0],
            foot.y + side * half * along[1] + window_height() * up[1],
            0,
        )
        assert corner.Y > 0
        assert hypot(corner.X, corner.Y) < u.dial_radius
        assert outline.is_inside(corner)


def test_slot_receives_the_wall_of_the_right_tab() -> None:
    """La fente est centrée sur le mur du tenon droit, plus longue et plus large que lui."""
    slot, strip = backdrop_slot(), strips()[0]
    play = c.merit_profile.backdrop.slot_play
    assert slot.length == pytest.approx(strip.width + 2 * play)
    assert slot.width == pytest.approx(c.materials.cardboard.thickness + 2 * play)
    assert slot.angle == pytest.approx(strip.angle)
    # Le mur est un peu sous le bord de la découpe, de la moitié de l'épaisseur du carton
    edge = u.polar_point(u.base_right_strip_pos, strip.angle)
    gap = (slot.center[0] - edge[0]) * -sin(radians(strip.angle))
    gap += (slot.center[1] - edge[1]) * cos(radians(strip.angle))
    assert pytest.approx(-c.materials.cardboard.thickness / 2, abs=0.01) == gap


def test_backdrop_is_the_last_paper_before_the_back_panel() -> None:
    """Le fond touche le dos des cadrans et le panneau arrière, sans les traverser."""
    part = backdrop()
    assert pytest.approx(u.PAPER_THICKNESS) == part.bounding_box().size.Y
    group = next(
        child
        for child in merit_profile().children
        if child.label == c.merit_profile.backdrop.group_label
    )
    box = group.children[0].bounding_box()
    assert pytest.approx(u.back_front, abs=TOLERANCE) == box.max.Y
    assert pytest.approx(u.PAPER_THICKNESS, abs=TOLERANCE) == box.size.Y


def test_backdrop_is_cut_once_per_merit_profile() -> None:
    """Chaque profil de mérite a son cadran de fond, en papier : un patron, ou numérotés."""
    label = c.merit_profile.backdrop.group_label
    assert [p.label for p in backdrop_pieces(1)] == [label]
    assert [p.label for p in backdrop_pieces(3)] == [f"{label} {n}" for n in (1, 2, 3)]
    assert backdrop_pieces(0) == []
