"""Vérifie la carte graduée, en papier fin, plaquée contre le rabat."""

import pytest
from build123d import *

from kijuma import utils as u
from kijuma import values as v
from kijuma.base import base
from kijuma.card import card, card_centers_gap, card_outline, card_ticks
from kijuma.label import proposal


def card_paper() -> Solid:
    """Retourne le papier de la carte, sans sa graduation, à sa place sur l'assemblage."""
    return max(card().solids(), key=lambda s: s.volume)


@pytest.fixture
def folded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Écrit un rabat replié dans les valeurs."""
    monkeypatch.setattr(v, "base_wrap_angle", 180)


def test_card_is_a_slot_as_wide_as_the_dials_disc() -> None:
    """La carte est un rectangle aux bouts arrondis, de la largeur du disque des cadrans."""
    size = card_outline().bounding_box().size
    assert pytest.approx(2 * u.disc_radius) == size.X
    assert pytest.approx(card_centers_gap() + 2 * u.disc_radius) == size.Y


def test_card_centers_reach_lowest_slot() -> None:
    """Les centres des bouts sont du rivet à la fente horizontale du bas du rabat."""
    assert card_centers_gap() == pytest.approx(
        v.base_wrap_slot_drop + v.base_wrap_slot_step,
    )


@pytest.mark.usefixtures("folded")
def test_card_top_matches_the_disc() -> None:
    """Le haut de la carte est centré sur le rivet, avec le rayon du disque."""
    box = card_paper().bounding_box()
    assert pytest.approx(u.disc_radius) == box.max.Z
    assert pytest.approx(0) == box.center().X


@pytest.mark.usefixtures("folded")
def test_card_rests_against_wrap_without_crossing_it() -> None:
    """La carte est plaquée contre la face avant du rabat, et le label contre la carte."""
    part, wrap = card_paper(), base()
    assert pytest.approx(wrap.bounding_box().min.Y) == part.bounding_box().max.Y
    assert not part.intersect(wrap)
    paper = max(proposal().solids(), key=lambda s: s.volume)
    assert not paper.intersect(part)
    assert paper.distance_to(part) == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("angle", [0, 90])
def test_card_follows_open_wrap(monkeypatch: pytest.MonkeyPatch, angle: float) -> None:
    """La carte suit le rabat ouvert, sans traverser le socle."""
    monkeypatch.setattr(v, "base_wrap_angle", angle)
    part = card_paper()
    assert not part.intersect(base())
    assert part.distance_to(base()) < v.paper_thickness


def test_ticks_are_radial_on_the_upper_half() -> None:
    """La graduation est faite de traits radiaux, depuis le rivet, sur les 180° du haut."""
    ticks = card_ticks()
    assert len(ticks) == v.card_tick_count
    center = Vector(0, card_centers_gap() / 2)
    for tick in ticks:
        inner, outer = sorted(
            (tick.position_at(0), tick.position_at(1)),
            key=lambda p: abs(p - center),
        )
        assert pytest.approx(v.card_tick_length) == tick.length
        assert pytest.approx(u.disc_radius - v.card_tick_margin) == abs(outer - center)
        # Les traits sont dans le prolongement du rayon, au-dessus de l'axe horizontal
        assert (outer - inner).cross(outer - center).length == pytest.approx(0, abs=1e-6)
        assert outer.Y >= center.Y - 1e-6
