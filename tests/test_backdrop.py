"""Tests du cadran de fond : demi-disque de papier fixe, tenu par le tenon droit."""

from math import cos, hypot, pi, radians, sin, sqrt

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.assembly import merit_profile
from kijuma.backdrop import backdrop, backdrop_face, backdrop_slot, slot_lowest
from kijuma.foot import foot_axes, foot_position, window_height
from kijuma.pieces import backdrop_pieces
from kijuma.strips import back_window_level, strips

TOLERANCE = 0.01  # mm


@pytest.fixture(scope="module")
def outline() -> Face:
    """Retourne le contour du cadran de fond."""
    return backdrop_face()


def test_backdrop_is_a_half_disc_with_a_hole_and_a_slot(outline: Face) -> None:
    """Le fond est un demi-disque des cadrans, percé du rivet et de la fente."""
    assert outline.is_valid
    box = outline.bounding_box()
    assert pytest.approx(u.tab_base_radius, abs=TOLERANCE) == box.max.Y
    assert pytest.approx(u.tab_base_radius, abs=0.1) == box.max.X
    # Il s'arrête sous la fente, loin du haut : ce n'est qu'un demi-disque
    assert -c.merit_profile.backdrop.slot_margin - c.construction.rivets.diam < box.min.Y
    assert pi * u.tab_base_radius**2 / 2 < outline.area < 0.65 * pi * u.tab_base_radius**2
    lengths = sorted(w.length for w in outline.inner_wires())
    assert len(lengths) == 2  # noqa: PLR2004 - le rivet, et la fente
    assert pytest.approx(pi * c.construction.rivets.diam, abs=TOLERANCE) == lengths[0]


def test_backdrop_surrounds_the_rivet_and_the_slot(outline: Face) -> None:
    """Le papier entoure le rivet et la fente de `slot_margin` au moins."""
    margin = c.merit_profile.backdrop.slot_margin
    assert (
        -c.construction.rivets.diam / 2 - margin + TOLERANCE > outline.bounding_box().min.Y
    )
    assert slot_lowest() - margin < 0  # le bord du bas est sous le niveau du rivet
    # Au-delà du bout de la fente, il reste du papier
    slot = backdrop_slot()
    far = slot.length / 2 + 1
    angle = radians(slot.angle)
    tip = Vector(slot.center[0] + far * cos(angle), slot.center[1] + far * sin(angle), 0)
    assert outline.is_inside(tip)


def test_backdrop_leaves_the_left_cut_of_the_back_panel_free(outline: Face) -> None:
    """Au-delà du disque intact du panneau arrière, le fond ne passe pas dans la découpe."""
    level = back_window_level()
    x = -sqrt((u.tab_base_radius + 0.5) ** 2 - level**2)
    assert not outline.is_inside(Vector(x, level + 4, 0))

    # Le bord du bas part du bord haut de la découpe, au bord du disque : à quelques
    # millimètres de là, il est dessous, et le fond couvre le haut de la découpe
    x = -sqrt(u.tab_base_radius**2 - level**2) + 4.5
    assert outline.is_inside(Vector(x, level + 0.05, 0))
    assert not outline.is_inside(Vector(x, level - 3, 0))


def test_bottom_edges_are_tangent_to_the_ring_around_the_rivet(outline: Face) -> None:
    """Les bords du bas rejoignent l'anneau du rivet sans angle : ils lui sont tangents."""
    ring = c.construction.rivets.diam / 2 + c.merit_profile.backdrop.slot_margin
    wire = outline.outer_wire()
    joints = [
        v for v in wire.vertices() if hypot(v.X, v.Y) == pytest.approx(ring, abs=TOLERANCE)
    ]
    assert len(joints) == 2  # noqa: PLR2004 - un à gauche, un à droite
    for joint in joints:
        first, second = (e for e in wire.edges() if e.distance_to(joint) < TOLERANCE)
        point = Vector(joint.X, joint.Y, 0)
        a = first.tangent_at(first.param_at_point(point))
        b = second.tangent_at(second.param_at_point(point))
        assert abs(a.cross(b).length) < TOLERANCE


def test_backdrop_hides_the_foot_window(outline: Face) -> None:
    """Le haut de la fenêtre du pied, visible dans la découpe en V, est couvert."""
    foot = c.merit_profile.foot
    x, y = foot_position()
    along, up = foot_axes()
    half = foot.width / 2
    for side in (-1, 1):
        corner = Vector(
            x + side * half * along[0] + window_height() * up[0],
            y + side * half * along[1] + window_height() * up[1],
            0,
        )
        assert corner.Y > 0
        assert hypot(corner.X, corner.Y) < u.tab_base_radius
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
