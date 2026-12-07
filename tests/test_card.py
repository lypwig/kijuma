"""Vérifie la jauge, en papier fin, plaquée contre le rabat."""

from itertools import pairwise
from math import atan2, cos, degrees, hypot, pi, radians, sin

import pytest
from build123d import *

from kijuma import card as card_module
from kijuma import config as c
from kijuma import utils as u
from kijuma.base import base
from kijuma.card import (
    card,
    card_counts,
    card_digits,
    card_ears,
    card_notch,
    card_outline,
    card_ticks,
    card_width,
    digit_groups,
    digit_step,
    floor_card,
    long_angles,
    parse_counts,
    participants,
    tick_angles,
    tick_step,
)
from kijuma.label import proposal


def card_paper() -> Solid:
    """Retourne le papier de la jauge, sans sa graduation, à sa place sur l'assemblage."""
    return max(card().solids(), key=lambda s: s.volume)


def notch_edges(shape: Face | Solid) -> list[Edge]:
    """Retourne les arcs de l'encoche du centre de la jauge, du rayon de la tige."""
    return [
        e
        for e in shape.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(c.materials.rivets.diam / 2) == e.radius
        # Les arrondis des angles ont le même rayon, mais pas le même centre
        and Vector(e.arc_center.X, 0, e.arc_center.Z).length == pytest.approx(0, abs=1e-6)
    ]


def test_card_is_a_half_disc_of_the_dials_disc_with_a_straight_bottom() -> None:
    """La jauge est un demi-disque du rayon du disque des cadrans, au bas droit."""
    outline = card_outline()
    box = outline.bounding_box()
    assert pytest.approx(u.disc_radius) == box.max.Y
    assert pytest.approx(-c.accessories.dipsticks.bottom_depth) == box.min.Y
    assert pytest.approx(0, abs=1e-6) == box.center().X
    # Le polygone de l'arc à la corde, plus le segment circulaire, moins l'encoche
    radius, depth = u.disc_radius, c.accessories.dipsticks.bottom_depth
    (left_start, left_out), (right_start, right_out) = card_ears()
    points = [left_start, left_out, (left_out[0], -depth), (right_out[0], -depth)]
    points += [right_out, right_start]
    shoelace = sum(
        x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in pairwise([*points, points[0]])
    )
    angle = radians(180 - 2 * u.travel_margin)
    segment = radius**2 / 2 * (angle - sin(angle))
    notch = (
        c.accessories.dipsticks.notch_width * depth / 2
        + pi * (c.materials.rivets.diam / 2) ** 2 / 2
    )
    expected = abs(shoelace) / 2 + segment - notch
    # Les arrondis des angles ôtent un peu de papier
    assert expected - 60 < outline.area < expected


def test_notch_sides_are_tangent_to_the_rivet_hole() -> None:
    """Les côtés de l'encoche sont les tangentes du trou, qui finissent au coin du bas."""
    radius, depth = c.materials.rivets.diam / 2, c.accessories.dipsticks.bottom_depth
    corner_left, touch_left, touch_right, corner_right = card_notch()
    assert corner_right == (c.accessories.dipsticks.notch_width / 2, -depth)
    assert corner_left == (-corner_right[0], -depth)
    for touch, corner in ((touch_right, corner_right), (touch_left, corner_left)):
        # Le point de contact est sur le trou, et son rayon est perpendiculaire au côté
        assert hypot(*touch) == pytest.approx(radius)
        side = corner[0] - touch[0], corner[1] - touch[1]
        assert touch[0] * side[0] + touch[1] * side[1] == pytest.approx(0, abs=1e-6)
        # L'encoche s'élargit vers le bas
        assert abs(corner[0]) > abs(touch[0])


def test_card_bottom_is_straight_with_a_triangular_notch() -> None:
    """Le bas est droit, avec une encoche qui part du rivet et finit à la largeur voulue."""
    outline = card_outline()
    depth, half = (
        c.accessories.dipsticks.bottom_depth,
        c.accessories.dipsticks.notch_width / 2,
    )
    # Le long du bas, la matière s'arrête à l'encoche : juste à côté, elle est coupée
    inside = Vector(half + 3, 1 - depth)
    assert outline.is_inside(inside)
    assert outline.is_inside(Vector(-inside.X, inside.Y))
    # Au bas de l'encoche, 1 mm sous le niveau de son sommet, il n'y a pas de matière
    assert not outline.is_inside(Vector(0, 1 - depth))
    # L'encoche s'élargit : à mi-hauteur, elle est deux fois moins large qu'au bas
    mid = -depth / 2
    assert not outline.is_inside(Vector(half / 2 - 1, mid))
    assert outline.is_inside(Vector(half / 2 + 2, mid))
    # Les côtés sont à la verticale, de l'excroissance au bas : au-delà de l'encoche, les
    # seuls bords droits verticaux sont ceux des 2 côtés
    reach = (u.disc_radius + c.accessories.dipsticks.ear_length) * cos(
        radians(u.travel_margin),
    )
    sides = [
        e
        for e in outline.edges()
        if e.geom_type == GeomType.LINE
        and abs(e.start_point().X - e.end_point().X) < TOLERANCE
        and abs(e.center().X) > half + 8
    ]
    assert len(sides) == 2
    for side in sides:
        assert pytest.approx(reach, abs=TOLERANCE) == abs(side.center().X)


def test_card_center_is_cut_for_the_rivet_stem() -> None:
    """Le centre de l'arc est entaillé au diamètre de la tige du rivet."""
    # Le centre est un sommet du secteur : le trou y est une encoche, et non un trou fermé
    notch = notch_edges(card_outline())
    assert len(notch) == 1
    assert pytest.approx(c.materials.rivets.diam / 2) == notch[0].radius


def test_card_notch_is_centered_on_the_rivet() -> None:
    """Une fois en place, le centre de l'arc de la jauge est sur l'axe du rivet."""
    notch = notch_edges(card_paper())
    assert notch
    for edge in notch:
        assert pytest.approx(0, abs=1e-6) == edge.arc_center.X
        assert pytest.approx(0, abs=1e-6) == edge.arc_center.Z


def test_card_rests_against_wrap_without_crossing_it() -> None:
    """La jauge est plaquée contre la face avant du rabat, et le libellé devant elle."""
    part, wrap = card_paper(), base()
    # Le plan avant est celui du rabat (Y=0) : les languettes du bas dépassent devant
    assert pytest.approx(0, abs=1e-6) == part.bounding_box().max.Y
    assert not part.intersect(wrap)
    paper = max(proposal().solids(), key=lambda s: s.volume)
    assert not paper.intersect(part)


ANGLE_TOLERANCE = 1e-6  # °
TOLERANCE = 1e-6  # mm


def tilt_of(wire: Wire) -> float:
    """Retourne l'angle, en °, de la droite radiale de `wire`, depuis l'horizontale."""
    outer = max((wire.position_at(0), wire.position_at(1)), key=abs)
    return degrees(atan2(outer.Y, outer.X))


def test_ticks_are_radial_on_the_upper_half() -> None:
    """La graduation est faite de traits radiaux, depuis le rivet, aux angles des traits."""
    center = Vector(0, 0)
    angles = [*tick_angles(), long_angles()[1]]
    for tick in card_ticks():
        inner, outer = sorted(
            (tick.position_at(0), tick.position_at(1)),
            key=lambda p: abs(p - center),
        )
        # Les traits sont dans le prolongement du rayon
        assert (outer - inner).cross(outer - center).length == pytest.approx(0, abs=1e-6)
        assert tilt_of(tick) == pytest.approx(
            min(angles, key=lambda a: abs(a - tilt_of(tick))),
        )


def test_ordinary_ticks_have_the_tick_length() -> None:
    """Chaque trait ordinaire part du bord de la jauge, sur la longueur des traits."""
    longs = long_angles()
    ordinary = [
        a for a in tick_angles() if all(abs(a - x) > ANGLE_TOLERANCE for x in longs)
    ]
    ticks = card_ticks()
    on_tick = any(abs(long_angles()[1] - a) < ANGLE_TOLERANCE for a in tick_angles())
    assert len(ordinary) == card_module.PARTICIPANTS_AMOUNT - 1 - on_tick
    for angle in ordinary:
        found = [t for t in ticks if abs(tilt_of(t) - angle) < ANGLE_TOLERANCE]
        assert len(found) == 1
        assert pytest.approx(c.accessories.dipsticks.tick_length) == found[0].length
        outer = max((found[0].position_at(0), found[0].position_at(1)), key=abs)
        assert pytest.approx(u.disc_radius) == abs(outer)


@pytest.mark.parametrize("participants", [10, 24, 25, 40])
def test_maximum_and_median_lines_run_to_the_circular_slot(
    monkeypatch: pytest.MonkeyPatch,
    participants: int,
) -> None:
    """Le maximum, la médiane et le minimum ont un grand trait, du bord à la fente."""
    monkeypatch.setattr(card_module, "PARTICIPANTS_AMOUNT", participants)
    angles = tick_angles()
    maximum, median, minimum = long_angles()
    assert maximum == pytest.approx(angles[0])
    assert median == pytest.approx((angles[0] + angles[-1]) / 2)
    assert minimum == pytest.approx(angles[-1])
    slot = c.merit_profile.dipstick_slots.diameter / 2
    for angle in (maximum, median, minimum):
        pieces = [t for t in card_ticks() if abs(tilt_of(t) - angle) < ANGLE_TOLERANCE]
        radii = [abs(p) for t in pieces for p in (t.position_at(0), t.position_at(1))]
        assert max(radii) == pytest.approx(u.disc_radius)
        assert min(radii) == pytest.approx(slot)


@pytest.mark.parametrize("participants", [10, 24, 25, 40])
def test_long_lines_stop_around_digits_instead_of_crossing_them(
    monkeypatch: pytest.MonkeyPatch,
    participants: int,
) -> None:
    """Les grands traits s'interrompent autour des chiffres, avec le jeu des chiffres."""
    monkeypatch.setattr(card_module, "PARTICIPANTS_AMOUNT", participants)
    digits = Compound(card_digits())
    for angle in long_angles():
        pieces = [t for t in card_ticks() if abs(tilt_of(t) - angle) < ANGLE_TOLERANCE]
        for piece in pieces:
            assert piece.distance_to(digits) > 0


def test_long_line_is_interrupted_where_it_passes_over_a_digit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le grand trait du maximum passe sur son chiffre : il s'interrompt, en 2 morceaux."""
    monkeypatch.setattr(card_module, "PARTICIPANTS_AMOUNT", 24)
    pieces = [
        t for t in card_ticks() if abs(tilt_of(t) - long_angles()[0]) < ANGLE_TOLERANCE
    ]
    assert len(pieces) == 2
    # Le vide entre les morceaux englobe le chiffre, avec le jeu autour
    first = Compound(digit_groups()[0])
    assert (
        max(p.distance_to(first) for p in pieces) > c.accessories.dipsticks.digit_gap - 1e-6
    )
    assert (
        min(p.distance_to(first) for p in pieces)
        >= c.accessories.dipsticks.digit_gap - 1e-6
    )


def test_digits_are_engraved_inside_the_card_at_the_inner_end_of_ticks() -> None:
    """Chaque trait a son chiffre, entre le rivet et son bout intérieur, sur la jauge."""
    digits = card_digits()
    assert digits
    inner = u.disc_radius - c.accessories.dipsticks.tick_length
    outline = card_outline()
    for wire in digits:
        for point in (wire.position_at(0), wire.position_at(1)):
            assert abs(point) < inner
            assert outline.is_inside(Vector(point.X, point.Y))


def test_digits_are_read_from_left_to_right() -> None:
    """Le premier chiffre gravé, le maximum, est à droite, et le dernier, le 0, à gauche."""
    digits = card_digits()
    first = Compound(digits[:1]).center()
    last = Compound(digits[-1:]).center()
    assert first.X > 0 > last.X


@pytest.mark.parametrize(
    ("count", "step", "shown"),
    [(4, 1, 5), (20, 1, 21), (21, 2, 12), (25, 2, 14), (40, 2, 21)],
)
def test_one_digit_in_two_when_participants_are_many(
    monkeypatch: pytest.MonkeyPatch,
    count: int,
    step: int,
    shown: int,
) -> None:
    """Dès 21 participants, un chiffre sur 2 est gravé, le 0 compris, sans chevauchement."""
    monkeypatch.setattr(card_module, "PARTICIPANTS_AMOUNT", count)
    monkeypatch.setattr(c.accessories.dipsticks, "digit_step_from", 21)
    assert digit_step() == step
    groups = digit_groups()
    assert len(groups) == shown
    # Les traits de deux chiffres voisins ne se touchent pas, même avec 40 participants
    for a, b in pairwise(groups):
        assert Compound(a).distance_to(Compound(b)) > 0


@pytest.mark.parametrize("participants", range(3, 41))
def test_ticks_span_the_whole_travel(
    monkeypatch: pytest.MonkeyPatch,
    participants: int,
) -> None:
    """Les traits sont à pas égaux, du 0 au repos au maximum en bout de course."""
    monkeypatch.setattr(card_module, "PARTICIPANTS_AMOUNT", participants)
    angles = tick_angles()
    assert len(angles) == participants + 1
    assert angles[-1] == pytest.approx(u.rest_angle)
    assert angles[0] == pytest.approx(u.travel_margin)
    assert angles[-1] - angles[0] == pytest.approx(c.merit_profile.dials.travel)
    assert tick_step() == pytest.approx(c.merit_profile.dials.travel / participants)
    steps = [b - a for a, b in pairwise(angles)]
    assert steps == pytest.approx([tick_step()] * participants)


def test_odd_maximum_is_engraved_where_the_next_even_number_would_be(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avec un chiffre sur 2 et un maximum impair, celui-ci est gravé un pas plus loin."""
    monkeypatch.setattr(card_module, "PARTICIPANTS_AMOUNT", 25)
    monkeypatch.setattr(c.accessories.dipsticks, "digit_step_from", 21)
    first = Compound(digit_groups()[0]).center()
    # Le nombre maximal est à droite de tous les autres, un pas après son trait
    angle = degrees(atan2(first.Y, first.X))
    assert angle == pytest.approx(tick_angles()[0] - tick_step(), abs=3)
    assert len(digit_groups()) == 13 + 1
    assert abs(first) < u.disc_radius


def test_card_has_an_ear_on_each_side() -> None:
    """La jauge a une excroissance de chaque côté, qui suit le bord de la découpe."""
    box = card_outline().bounding_box()
    reach = (u.disc_radius + c.accessories.dipsticks.ear_length) * cos(
        radians(u.travel_margin),
    )
    # Les arrondis rognent le bout : l'avancée est un peu en dessous
    assert reach - 1 < box.max.X <= reach + 1e-6
    assert pytest.approx(-box.min.X, abs=1e-6) == box.max.X
    for (start_x, start_y), (out_x, out_y) in card_ears():
        # Le bord est radial, incliné de `travel_margin` : il prolonge celui de la découpe
        assert out_x * start_x > 0
        assert hypot(out_x - start_x, out_y - start_y) == pytest.approx(
            c.accessories.dipsticks.ear_length,
        )
        slope = abs(out_y - start_y) / abs(out_x - start_x)
        assert slope == pytest.approx(u.cut_slope)
        assert abs(out_y) == pytest.approx(u.cut_height(abs(out_x)))


def test_card_counts_come_from_the_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`dipsticks.participants` donne une jauge chacun, sinon le total des votes."""
    assert card_counts() == [card_module.PARTICIPANTS_AMOUNT]
    monkeypatch.setattr(c.accessories.dipsticks, "participants", "5, 10, 11, 12, 25")
    assert card_counts() == [5, 10, 11, 12, 25]


def test_participants_accept_ranges() -> None:
    """Un intervalle `a-b` donne une jauge par nombre, bornes comprises, sans doublon."""
    assert parse_counts("5-8") == [5, 6, 7, 8]
    assert parse_counts("5, 20, 21-23") == [5, 20, 21, 22, 23]
    assert parse_counts(" 3 - 5  7 ,5") == [3, 4, 5, 7]
    assert parse_counts("") == []


@pytest.mark.parametrize("text", ["a", "5-", "8-5", "0", "5;6", "-3"])
def test_invalid_participants_are_refused(text: str) -> None:
    """Un nombre mal écrit, un intervalle à l'envers ou un zéro sont refusés."""
    with pytest.raises(ValueError, match="participants"):
        parse_counts(text)


def test_card_of_a_given_count_leaves_the_default_untouched() -> None:
    """Une jauge pour `count` participants a ses propres traits, sans changer le défaut."""
    before = card_module.PARTICIPANTS_AMOUNT
    few, many = card(5), card(40)
    assert len(many.children[1].wires()) > len(few.children[1].wires())
    with participants(7):
        assert card_module.PARTICIPANTS_AMOUNT == 7
    assert before == card_module.PARTICIPANTS_AMOUNT


def test_other_cards_lie_flat_on_the_floor_left_of_the_display() -> None:
    """Une jauge au sol est à plat, sur le niveau du bas du présentoir, vers sa gauche."""
    floor = -u.base_half_width
    right = -u.base_right - c.assembly.positions.x_gap
    outline = card_outline().bounding_box()
    for rank in range(3):
        group = floor_card(8, rank, right)
        assert group.label == f"{c.accessories.dipsticks.group_label} 8"
        box = group.bounding_box()
        assert pytest.approx(floor, abs=TOLERANCE) == box.min.Z
        assert pytest.approx(floor + u.PAPER_THICKNESS, abs=TOLERANCE) == box.max.Z
        assert pytest.approx(right) == box.max.X
        assert pytest.approx(card_width()) == box.size.X
        assert pytest.approx(outline.size.Y) == box.size.Y
        # Elles se suivent vers l'arrière, depuis le plan avant du présentoir
        assert (
            pytest.approx(rank * (outline.size.Y + c.assembly.positions.y_gap)) == box.min.Y
        )
