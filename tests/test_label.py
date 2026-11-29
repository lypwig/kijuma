"""Vérifie le label en papier fin tenu par les fentes verticales du rabat."""

import pytest
from build123d import *

from kijuma import values as v
from kijuma.base import base
from kijuma.label import label_outline, label_text, proposal, stroke_face


def paper_part() -> Solid:
    """Retourne le papier du label, à sa place sur l'assemblage."""
    return max(proposal().solids(), key=lambda s: s.volume)


@pytest.fixture
def paper(monkeypatch: pytest.MonkeyPatch) -> Solid:
    """Le papier du label, avec le rabat replié."""
    monkeypatch.setattr(v, "base_wrap_angle", 180)
    return paper_part()


def test_label_has_its_paper_size() -> None:
    """Le label a la taille de son papier, indépendante de celle du rabat et des fentes."""
    size = label_outline().bounding_box().size
    assert pytest.approx(v.proposal_size[0]) == size.X
    assert pytest.approx(v.proposal_size[1]) == size.Y


def test_label_is_thin_paper(paper: Solid) -> None:
    """Le label a l'épaisseur du papier, et le texte tient dedans."""
    assert pytest.approx(v.paper_thickness) == paper.bounding_box().size.Y
    text = Compound(label_text()).bounding_box().size
    size = label_outline().bounding_box().size
    assert text.X < size.X
    assert text.Y < size.Y


def test_label_is_centered_on_slots(paper: Solid) -> None:
    """Le label est centré sur le rivet, entre les fentes verticales du rabat."""
    center = paper.bounding_box().center()
    assert pytest.approx(0) == center.X
    # En hauteur, il est centré sur les fentes verticales
    assert pytest.approx(-v.base_size / 2 + v.base_wrap_slot_v_height) == center.Z


def test_label_rests_against_wrap(paper: Solid) -> None:
    """Le label est plaqué contre la carte graduée, elle-même contre le rabat."""
    front = base().bounding_box().min.Y
    assert pytest.approx(front - v.paper_thickness) == paper.bounding_box().max.Y
    assert not paper.intersect(base())


@pytest.mark.parametrize("angle", [0, 45, 90, 135])
def test_label_follows_open_wrap(monkeypatch: pytest.MonkeyPatch, angle: float) -> None:
    """Le label suit le rabat ouvert : il reste contre lui, sans traverser le socle."""
    monkeypatch.setattr(v, "base_wrap_angle", angle)
    paper = paper_part()
    assert not paper.intersect(base())
    # Contre le rabat : à l'épaisseur de la carte près
    assert paper.distance_to(base()) < v.paper_thickness + v.paper_thickness


def test_label_stays_on_wrap(paper: Solid) -> None:
    """Le label ne déborde du rabat ni côté tranche ni côté bout."""
    box = paper.bounding_box()
    assert v.base_size / 2 - v.base_wrap_length <= box.min.X
    assert v.base_size / 2 >= box.max.X


def test_closed_letters_are_not_filled() -> None:
    """Un trait fermé, comme le « o », reste un anneau, au lieu d'être rempli."""
    closed = [s for s in label_text() if s.is_closed]
    assert closed
    for stroke in closed:
        assert len(stroke_face(stroke).inner_wires()) == 1


def test_text_curves_are_smooth_but_corners_stay_sharp() -> None:
    """Les courbes du texte sont lissées, et les angles marqués séparent des courbes."""
    strokes = label_text()
    kinds = {e.geom_type for s in strokes for e in s.edges()}
    assert GeomType.BSPLINE in kinds
    assert GeomType.LINE in kinds
    # Un trait à angle vif (le « P », le « t ») est fait de plusieurs courbes
    assert any(len(s.edges()) > 1 for s in strokes)


@pytest.mark.parametrize("text", ["Proposition", "abcdefghijklmnopqrstuvwxyz", "ABC 0123"])
def test_every_letter_can_be_thickened(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    """Tous les traits du texte, y compris ceux qui bouclent (le « e »), s'épaississent."""
    monkeypatch.setattr(v, "proposal_text_content", text)
    for stroke in label_text():
        assert stroke_face(stroke).is_valid


def test_long_straight_segments_stay_straight(monkeypatch: pytest.MonkeyPatch) -> None:
    """La barre verticale du « t » reste droite, et n'est pas courbée avec son crochet."""
    monkeypatch.setattr(v, "proposal_text_content", "t")
    stem = max(label_text(), key=lambda s: s.length).edges()[0]
    assert stem.geom_type == GeomType.LINE
