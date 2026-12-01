"""Vérifie la jauge, en papier fin, plaquée contre le rabat."""

from itertools import pairwise
from math import atan2, degrees, pi, radians

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.base import base
from kijuma.card import (
    card,
    card_digits,
    card_ears,
    card_outline,
    card_ticks,
    digit_groups,
    digit_step,
    long_angles,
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
        and pytest.approx(c.rivet_diam / 2) == e.radius
        # Les arrondis des angles ont le même rayon, mais pas le même centre
        and Vector(e.arc_center.X, 0, e.arc_center.Z).length == pytest.approx(0, abs=1e-6)
    ]


@pytest.fixture
def folded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Écrit un rabat replié dans la configuration."""
    monkeypatch.setattr(c, "base_wrap_angle", 180)


def ears_area() -> float:
    """Retourne l'aire des triangles des excroissances, avant leurs arrondis."""
    total = 0.0
    for (x0, y0), (x1, y1), (x2, y2) in card_ears():
        total += abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)) / 2
    return total


def test_card_is_an_arc_of_the_dials_disc() -> None:
    """La jauge est un secteur du rayon du disque des cadrans, centré vers le haut."""
    outline = card_outline()
    box = outline.bounding_box()
    assert pytest.approx(u.disc_radius) == box.max.Y
    assert pytest.approx(0, abs=1e-6) == box.center().X
    # Le secteur de l'angle de la fente circulaire, moins l'encoche centrale
    sector = u.disc_radius**2 * radians(c.base_wrap_slot_arc_angle) / 2
    notch = pi * (c.rivet_diam / 2) ** 2 * c.base_wrap_slot_arc_angle / 360
    # Les arrondis des angles ôtent un peu de papier, les excroissances en ajoutent
    assert sector - notch - 50 < outline.area < sector - notch + ears_area()


def test_card_center_is_cut_for_the_rivet_stem() -> None:
    """Le centre de l'arc est entaillé au diamètre de la tige du rivet."""
    # Le centre est un sommet du secteur : le trou y est une encoche, et non un trou fermé
    notch = notch_edges(card_outline())
    assert len(notch) == 1
    assert pytest.approx(c.rivet_diam / 2) == notch[0].radius


@pytest.mark.usefixtures("folded")
def test_card_notch_is_centered_on_the_rivet() -> None:
    """Une fois en place, le centre de l'arc de la jauge est sur l'axe du rivet."""
    notch = notch_edges(card_paper())
    assert notch
    for edge in notch:
        assert pytest.approx(0, abs=1e-6) == edge.arc_center.X
        assert pytest.approx(0, abs=1e-6) == edge.arc_center.Z


@pytest.mark.usefixtures("folded")
def test_card_rests_against_wrap_without_crossing_it() -> None:
    """La jauge est plaquée contre la face avant du rabat, et le libellé devant elle."""
    part, wrap = card_paper(), base()
    assert pytest.approx(wrap.bounding_box().min.Y) == part.bounding_box().max.Y
    assert not part.intersect(wrap)
    paper = max(proposal().solids(), key=lambda s: s.volume)
    assert not paper.intersect(part)


@pytest.mark.parametrize("angle", [0, 90])
def test_card_follows_open_wrap(monkeypatch: pytest.MonkeyPatch, angle: float) -> None:
    """La jauge suit le rabat ouvert, sans traverser le présentoir."""
    monkeypatch.setattr(c, "base_wrap_angle", angle)
    part = card_paper()
    assert not part.intersect(base())
    assert part.distance_to(base()) < c.paper_thickness


ANGLE_TOLERANCE = 1e-6  # °


def tilt_of(wire: Wire) -> float:
    """Retourne l'angle, en °, de la droite radiale de `wire`, depuis l'horizontale."""
    outer = max((wire.position_at(0), wire.position_at(1)), key=abs)
    return degrees(atan2(outer.Y, outer.X))


def test_ticks_are_radial_on_the_upper_half() -> None:
    """La graduation est faite de traits radiaux, depuis le rivet, aux angles des crans."""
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
    assert len(ordinary) == c.participants_amount - 1 - on_tick
    for angle in ordinary:
        found = [t for t in ticks if abs(tilt_of(t) - angle) < ANGLE_TOLERANCE]
        assert len(found) == 1
        assert pytest.approx(c.card_tick_length) == found[0].length
        outer = max((found[0].position_at(0), found[0].position_at(1)), key=abs)
        assert pytest.approx(u.disc_radius - c.card_tick_margin) == abs(outer)


@pytest.mark.parametrize("participants", [10, 24, 25, 40])
def test_maximum_and_median_lines_run_to_the_circular_slot(
    monkeypatch: pytest.MonkeyPatch,
    participants: int,
) -> None:
    """Le maximum, la médiane et le minimum ont un grand trait, du bord à la fente."""
    monkeypatch.setattr(c, "participants_amount", participants)
    angles = tick_angles()
    maximum, median, minimum = long_angles()
    assert maximum == pytest.approx(angles[0])
    assert median == pytest.approx((angles[0] + angles[-1]) / 2)
    assert minimum == pytest.approx(angles[-1])
    slot = (c.base_wrap_slot_arc_diam + c.base_wrap_slot_width) / 2
    for angle in (maximum, median, minimum):
        pieces = [t for t in card_ticks() if abs(tilt_of(t) - angle) < ANGLE_TOLERANCE]
        radii = [abs(p) for t in pieces for p in (t.position_at(0), t.position_at(1))]
        assert max(radii) == pytest.approx(u.disc_radius - c.card_tick_margin)
        assert min(radii) == pytest.approx(slot)


@pytest.mark.parametrize("participants", [10, 24, 25, 40])
def test_long_lines_stop_around_digits_instead_of_crossing_them(
    monkeypatch: pytest.MonkeyPatch,
    participants: int,
) -> None:
    """Les grands traits s'interrompent autour des chiffres, avec le jeu des chiffres."""
    monkeypatch.setattr(c, "participants_amount", participants)
    digits = Compound(card_digits())
    for angle in long_angles():
        pieces = [t for t in card_ticks() if abs(tilt_of(t) - angle) < ANGLE_TOLERANCE]
        for piece in pieces:
            assert piece.distance_to(digits) > 0


def test_long_line_is_interrupted_where_it_passes_over_a_digit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le grand trait du maximum passe sur son chiffre : il s'interrompt, en 2 morceaux."""
    monkeypatch.setattr(c, "participants_amount", 24)
    pieces = [
        t for t in card_ticks() if abs(tilt_of(t) - long_angles()[0]) < ANGLE_TOLERANCE
    ]
    assert len(pieces) == 2  # noqa: PLR2004
    # Le vide entre les morceaux englobe le chiffre, avec le jeu autour
    first = Compound(digit_groups()[0])
    assert max(p.distance_to(first) for p in pieces) > c.card_digit_gap - 1e-6
    assert min(p.distance_to(first) for p in pieces) >= c.card_digit_gap - 1e-6


def test_digits_are_engraved_inside_the_card_at_the_inner_end_of_ticks() -> None:
    """Chaque trait a son chiffre, entre le rivet et son bout intérieur, sur la jauge."""
    digits = card_digits()
    assert digits
    inner = u.disc_radius - c.card_tick_margin - c.card_tick_length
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
    monkeypatch.setattr(c, "participants_amount", count)
    monkeypatch.setattr(c, "card_digit_step_from", 21)
    assert digit_step() == step
    groups = digit_groups()
    assert len(groups) == shown
    # Les traits de deux chiffres voisins ne se touchent pas, même avec 40 participants
    for a, b in pairwise(groups):
        assert Compound(a).distance_to(Compound(b)) > c.line_width


@pytest.mark.parametrize("participants", range(3, 41))
def test_ticks_fall_on_the_notches(
    monkeypatch: pytest.MonkeyPatch,
    participants: int,
) -> None:
    """Chaque trait est sur un cran du disque, le 0 à 180°, et le maximum au-dessus."""
    monkeypatch.setattr(c, "participants_amount", participants)
    angles = tick_angles()
    assert len(angles) == participants + 1
    assert angles[-1] == pytest.approx(180)
    assert angles[0] >= 0
    for angle in angles:
        assert angle / u.notch_step == pytest.approx(round(angle / u.notch_step), abs=1e-6)
    # Le pas est le plus grand nombre entier de crans qui tient dans les 180°
    assert tick_step() == pytest.approx(u.notch_step * (c.teeth_count // participants))
    assert angles[0] == pytest.approx(180 - participants * tick_step())


def test_odd_maximum_is_engraved_where_the_next_even_number_would_be(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avec un chiffre sur 2 et un maximum impair, celui-ci est gravé un pas plus loin."""
    monkeypatch.setattr(c, "participants_amount", 25)
    monkeypatch.setattr(c, "card_digit_step_from", 21)
    first = Compound(digit_groups()[0]).center()
    # Le nombre maximal est à droite de tous les autres, un pas après son trait
    angle = degrees(atan2(first.Y, first.X))
    assert angle == pytest.approx(tick_angles()[0] - tick_step(), abs=3)
    assert len(digit_groups()) == 13 + 1
    assert abs(first) < u.disc_radius


def test_card_has_an_ear_on_each_side() -> None:
    """La jauge a une excroissance à 0° et 180°, qui avance vers l'extérieur."""
    box = card_outline().bounding_box()
    # Les arrondis rognent le bout : l'avancée est un peu en dessous de `card_ear_length`
    assert (
        u.disc_radius + c.card_ear_length - 1
        < box.max.X
        < u.disc_radius + c.card_ear_length
    )
    assert pytest.approx(-box.min.X, abs=1e-6) == box.max.X
    for ear in card_ears():
        start, out, corner = ear
        assert start[1] == 0 == out[1]
        assert abs(out[0]) - abs(start[0]) == pytest.approx(c.card_ear_length)
        # Elle rejoint le coin bas, au bout de l'arc : sous le niveau de 0°, du même côté
        assert corner[1] < 0
        assert corner[0] * start[0] > 0
