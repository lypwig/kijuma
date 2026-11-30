"""Vérifie le libellé en papier fin tenu par les fentes verticales du rabat."""

import pytest
from build123d import *

from kijuma import config as c
from kijuma.base import base
from kijuma.label import label_outline, label_text, proposal


def paper_part() -> Solid:
    """Retourne le papier du libellé, à sa place sur l'assemblage."""
    return max(proposal().solids(), key=lambda s: s.volume)


@pytest.fixture
def paper(monkeypatch: pytest.MonkeyPatch) -> Solid:
    """Le papier du libellé, avec le rabat replié."""
    monkeypatch.setattr(c, "base_wrap_angle", 180)
    return paper_part()


def test_label_has_its_paper_size() -> None:
    """Le libellé a la taille de son papier, sans dépendre du rabat ni des fentes."""
    size = label_outline().bounding_box().size
    assert pytest.approx(c.proposal_size[0]) == size.X
    assert pytest.approx(c.proposal_size[1]) == size.Y


def test_label_is_thin_paper(paper: Solid) -> None:
    """Le libellé a l'épaisseur du papier, et le texte tient dedans."""
    assert pytest.approx(c.paper_thickness) == paper.bounding_box().size.Y
    text = Compound(label_text()).bounding_box().size
    size = label_outline().bounding_box().size
    assert text.X < size.X
    assert text.Y < size.Y


def test_label_is_centered_on_slots(paper: Solid) -> None:
    """Le libellé est centré sur le rivet, entre les fentes verticales du rabat."""
    center = paper.bounding_box().center()
    assert pytest.approx(0) == center.X
    # En hauteur, il est centré sur les fentes verticales
    assert pytest.approx(-c.base_size / 2 + c.base_wrap_slot_v_height) == center.Z


def test_label_rests_against_wrap(paper: Solid) -> None:
    """Le libellé est plaqué contre la face avant du rabat, sans espace entre eux."""
    front = base().bounding_box().min.Y
    assert pytest.approx(front) == paper.bounding_box().max.Y
    assert pytest.approx(0, abs=1e-6) == paper.distance_to(base())
    assert not paper.intersect(base())


@pytest.mark.parametrize("angle", [0, 45, 90, 135])
def test_label_follows_open_wrap(monkeypatch: pytest.MonkeyPatch, angle: float) -> None:
    """Le libellé suit le rabat ouvert, contre lui, sans traverser le présentoir."""
    monkeypatch.setattr(c, "base_wrap_angle", angle)
    paper = paper_part()
    assert not paper.intersect(base())
    # Contre le rabat, sans espace
    assert pytest.approx(0, abs=1e-6) == paper.distance_to(base())


def test_label_stays_on_wrap(paper: Solid) -> None:
    """Le libellé ne déborde du rabat ni côté tranche ni côté bout."""
    box = paper.bounding_box()
    assert c.base_size / 2 - c.base_wrap_length <= box.min.X
    assert c.base_size / 2 >= box.max.X
