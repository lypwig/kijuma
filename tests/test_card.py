"""Vérifie la carte graduée, en papier fin, plaquée contre le rabat."""

from itertools import pairwise
from math import atan2, degrees, pi, radians

import pytest
from build123d import *

from kijuma import utils as u
from kijuma import values as v
from kijuma.base import base
from kijuma.card import (
    card,
    card_digits,
    card_outline,
    card_ticks,
    digit_groups,
    digit_step,
    tick_angles,
    tick_step,
)
from kijuma.label import proposal


def card_paper() -> Solid:
    """Retourne le papier de la carte, sans sa graduation, à sa place sur l'assemblage."""
    return max(card().solids(), key=lambda s: s.volume)


def notch_edges(shape: Face | Solid) -> list[Edge]:
    """Retourne les arcs de l'encoche du centre de la carte, du rayon de la tige."""
    return [
        e
        for e in shape.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(v.rivet_diam / 2) == e.radius
        # Les congés des angles ont le même rayon, mais pas le même centre
        and Vector(e.arc_center.X, 0, e.arc_center.Z).length == pytest.approx(0, abs=1e-6)
    ]


@pytest.fixture
def folded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Écrit un rabat replié dans les valeurs."""
    monkeypatch.setattr(v, "base_wrap_angle", 180)


def test_card_is_an_arc_of_the_dials_disc() -> None:
    """La carte est un secteur du rayon du disque des cadrans, centré vers le haut."""
    outline = card_outline()
    box = outline.bounding_box()
    assert pytest.approx(u.disc_radius) == box.max.Y
    assert pytest.approx(0, abs=1e-6) == box.center().X
    # Le secteur de l'angle de la fente circulaire, moins l'encoche centrale
    sector = u.disc_radius**2 * radians(v.base_wrap_slot_arc_angle) / 2
    notch = pi * (v.rivet_diam / 2) ** 2 * v.base_wrap_slot_arc_angle / 360
    # Les congés des angles ôtent un peu de papier
    assert sector - notch - 50 < outline.area < sector - notch


def test_card_center_is_cut_for_the_rivet_stem() -> None:
    """Le centre de l'arc est entaillé au diamètre de la tige du rivet."""
    # Le centre est un sommet du secteur : le trou y est une encoche, et non un trou fermé
    notch = notch_edges(card_outline())
    assert len(notch) == 1
    assert pytest.approx(v.rivet_diam / 2) == notch[0].radius


@pytest.mark.usefixtures("folded")
def test_card_notch_is_centered_on_the_rivet() -> None:
    """Une fois en place, le centre de l'arc de la carte est sur l'axe du rivet."""
    notch = notch_edges(card_paper())
    assert notch
    for edge in notch:
        assert pytest.approx(0, abs=1e-6) == edge.arc_center.X
        assert pytest.approx(0, abs=1e-6) == edge.arc_center.Z


@pytest.mark.usefixtures("folded")
def test_card_rests_against_wrap_without_crossing_it() -> None:
    """La carte est plaquée contre la face avant du rabat, et le label devant elle."""
    part, wrap = card_paper(), base()
    assert pytest.approx(wrap.bounding_box().min.Y) == part.bounding_box().max.Y
    assert not part.intersect(wrap)
    paper = max(proposal().solids(), key=lambda s: s.volume)
    assert not paper.intersect(part)


@pytest.mark.parametrize("angle", [0, 90])
def test_card_follows_open_wrap(monkeypatch: pytest.MonkeyPatch, angle: float) -> None:
    """La carte suit le rabat ouvert, sans traverser le socle."""
    monkeypatch.setattr(v, "base_wrap_angle", angle)
    part = card_paper()
    assert not part.intersect(base())
    assert part.distance_to(base()) < v.paper_thickness


def test_ticks_are_radial_on_the_upper_half() -> None:
    """La graduation est faite de traits radiaux, depuis le rivet, sur la carte."""
    ticks = card_ticks()
    assert len(ticks) == v.participants_amount + 1
    center = Vector(0, 0)
    for tick in ticks:
        inner, outer = sorted(
            (tick.position_at(0), tick.position_at(1)),
            key=lambda p: abs(p - center),
        )
        assert pytest.approx(v.card_tick_length) == tick.length
        assert pytest.approx(u.disc_radius - v.card_tick_margin) == abs(outer - center)
        # Les traits sont dans le prolongement du rayon
        assert (outer - inner).cross(outer - center).length == pytest.approx(0, abs=1e-6)
    # Ils sont aux angles de la graduation, comptés depuis la verticale
    outers = [max((t.position_at(0), t.position_at(1)), key=abs) for t in ticks]
    tilts = sorted(degrees(atan2(-p.X, p.Y)) for p in outers)
    assert tilts == pytest.approx([angle - 90 for angle in tick_angles()], abs=1e-6)


def test_digits_are_engraved_inside_the_card_at_the_inner_end_of_ticks() -> None:
    """Chaque trait a son chiffre, entre le rivet et son bout intérieur, sur la carte."""
    digits = card_digits()
    assert digits
    inner = u.disc_radius - v.card_tick_margin - v.card_tick_length
    outline = card_outline()
    for wire in digits:
        for point in (wire.position_at(0), wire.position_at(1)):
            assert abs(point) < inner
            assert outline.is_inside(Vector(point.X, point.Y))


def test_digits_are_read_from_left_to_right() -> None:
    """Le dernier chiffre est à droite, et le 0 à gauche, au bout du trait de gauche."""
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
    monkeypatch.setattr(v, "participants_amount", count)
    monkeypatch.setattr(v, "card_digit_step_from", 21)
    assert digit_step() == step
    groups = digit_groups()
    assert len(groups) == shown
    assert len(card_ticks()) == count + 1
    # Les traits de deux chiffres voisins ne se touchent pas, même avec 40 participants
    for a, b in pairwise(groups):
        assert Compound(a).distance_to(Compound(b)) > v.line_width


@pytest.mark.parametrize("participants", range(3, 41))
def test_ticks_fall_on_the_notches(
    monkeypatch: pytest.MonkeyPatch,
    participants: int,
) -> None:
    """Chaque trait est sur un cran du disque, le 0 à 180°, et le maximum au-dessus."""
    monkeypatch.setattr(v, "participants_amount", participants)
    angles = tick_angles()
    assert len(angles) == participants + 1
    assert angles[-1] == pytest.approx(180)
    assert angles[0] >= 0
    for angle in angles:
        assert angle / u.notch_step == pytest.approx(round(angle / u.notch_step), abs=1e-6)
    # Le pas est le plus grand nombre entier de crans qui tient dans les 180°
    assert tick_step() == pytest.approx(u.notch_step * (v.notch_count // participants))
    assert angles[0] == pytest.approx(180 - participants * tick_step())


def test_odd_maximum_is_engraved_where_the_next_even_number_would_be(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avec un chiffre sur 2 et un maximum impair, celui-ci est gravé un pas plus loin."""
    monkeypatch.setattr(v, "participants_amount", 25)
    monkeypatch.setattr(v, "card_digit_step_from", 21)
    first = Compound(digit_groups()[0]).center()
    # Le nombre maximal est à droite de tous les autres, un pas après son trait
    angle = degrees(atan2(first.Y, first.X))
    assert angle == pytest.approx(tick_angles()[0] - tick_step(), abs=3)
    assert len(digit_groups()) == 13 + 1
    assert abs(first) < u.disc_radius
