"""Vérifie le libellé en papier fin tenu par les fentes verticales du rabat."""

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.base import base
from kijuma.label import (
    floor_proposal,
    label_outline,
    label_text,
    proposal,
    proposal_texts,
)
from kijuma.wrap import wrap_slits

TOLERANCE = 1e-6  # écart toléré sur les positions, en mm


def paper_part() -> Solid:
    """Retourne le papier du libellé, à sa place sur l'assemblage."""
    return max(proposal().solids(), key=lambda s: s.volume)


@pytest.fixture
def paper() -> Solid:
    """Le papier du libellé, à sa place sur l'assemblage."""
    return paper_part()


def test_label_has_its_paper_size() -> None:
    """Le libellé a la taille de son papier, sans dépendre du rabat ni des fentes."""
    size = label_outline().bounding_box().size
    assert pytest.approx(c.accessories.proposal_sheets.width) == size.X
    assert pytest.approx(c.accessories.proposal_sheets.height) == size.Y


def test_label_is_thin_paper(paper: Solid) -> None:
    """Le libellé a l'épaisseur du papier, et le texte tient dedans."""
    assert pytest.approx(u.PAPER_THICKNESS) == paper.bounding_box().size.Y
    text = Compound(label_text()).bounding_box().size
    size = label_outline().bounding_box().size
    assert text.X < size.X
    assert text.Y < size.Y


def test_label_is_centered_on_slots(paper: Solid) -> None:
    """Le libellé est centré sur le rivet, entre les fentes verticales du rabat."""
    center = paper.bounding_box().center()
    assert pytest.approx(0) == center.X
    # En hauteur, il est centré sur les fentes verticales
    assert (
        pytest.approx(
            -c.merit_profile.display_stand.width / 2 + c.merit_profile.proposal_slots.y,
        )
        == center.Z
    )


def test_label_rests_against_wrap(paper: Solid) -> None:
    """Le libellé est plaqué contre la face avant du rabat, sans espace entre eux."""
    # Le plan avant est celui du rabat (Y=0) : les languettes du bas dépassent devant
    assert pytest.approx(0, abs=1e-6) == paper.bounding_box().max.Y
    assert pytest.approx(0, abs=1e-6) == paper.distance_to(base())
    # Le papier se glisse sous les languettes du bas, qui dépassent devant le rabat : il
    # n'intersecte que celles-là, aux 2 coins du bas, et jamais le rabat lui-même
    behind = Pos(0, 50, 0) * Box(1000, 100, 1000)
    assert not paper.intersect(base() & behind)
    tabs = paper.intersect(base()).solids()
    assert len(tabs) == 2  # noqa: PLR2004
    assert all(t.center().Z < paper.center().Z for t in tabs)


def test_label_stays_on_wrap(paper: Solid) -> None:
    """Le libellé ne déborde du rabat ni côté droit ni côté gauche."""
    box = paper.bounding_box()
    half = c.merit_profile.display_stand.width / 2
    assert -half <= box.min.X
    assert half >= box.max.X


def test_label_is_engraved_with_its_text_only() -> None:
    """Les fentes sont des découpes du carton : le papier ne grave que son texte."""
    engraving = proposal("Pierre").children[1]
    assert len(engraving.wires()) == len(label_text("Pierre"))


def test_slit_width_is_independent_of_the_proposal_sheet_width(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Changer la largeur des feuilles ne change pas celle des fentes, et inversement."""
    slits = Compound(wrap_slits()).bounding_box().size.X
    monkeypatch.setattr(c.accessories.proposal_sheets, "width", 120)
    assert pytest.approx(slits) == Compound(wrap_slits()).bounding_box().size.X
    assert pytest.approx(120) == label_outline().bounding_box().size.X
    monkeypatch.setattr(c.merit_profile.proposal_slots, "width", 100)
    assert pytest.approx(100) == Compound(wrap_slits()).bounding_box().size.X


def test_proposal_texts_come_from_the_tuple_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`proposal_sheets.propositions` accepte plusieurs propositions, en tuple."""
    monkeypatch.setattr(
        c.accessories.proposal_sheets,
        "propositions",
        (" Pierre", " Paul ", "", "Jacques"),
    )
    assert proposal_texts() == ["Pierre", "Paul", "Jacques"]
    # Le libellé du rabat, sans texte donné, porte la 1ère proposition
    assert len(label_text()) == len(label_text("Pierre"))
    monkeypatch.setattr(c.accessories.proposal_sheets, "propositions", (" ", ""))
    assert proposal_texts() == [""]


def test_other_proposals_lie_flat_on_the_floor_left_of_the_display() -> None:
    """Un libellé au sol est à plat, sur le niveau du bas du présentoir, à gauche."""
    width, height = (
        c.accessories.proposal_sheets.width,
        c.accessories.proposal_sheets.height,
    )
    floor = -u.base_half_width
    right = -u.base_right - c.assembly.positions.x_gap
    for rank in range(3):
        group = floor_proposal("B", rank, right)
        assert group.label == f"{c.accessories.proposal_sheets.group_label} B"
        # On mesure le papier : les traits des fentes gravés dessus dépassent de ses bords,
        # car `proposal_slots.spacing` peut être plus grand que la hauteur de la feuille
        box = max(group.solids(), key=lambda s: s.volume).bounding_box()
        # À plat : posé sur le sol, aussi épais que le papier, et à gauche du présentoir
        assert pytest.approx(floor, abs=TOLERANCE) == box.min.Z
        assert pytest.approx(floor + u.PAPER_THICKNESS, abs=TOLERANCE) == box.max.Z
        assert pytest.approx(right) == box.max.X
        assert pytest.approx(width) == box.size.X
        assert pytest.approx(height) == box.size.Y
        # Ils se suivent vers l'arrière, à `assembly.positions.y_gap`, depuis le plan
        # avant
        assert pytest.approx(rank * (height + c.assembly.positions.y_gap)) == box.min.Y
        # Sa gravure est sur la face du dessus, lisible d'en haut
        engraving = group.children[1].moved(group.location)
        assert pytest.approx(box.max.Z) == engraving.bounding_box().max.Z
        assert pytest.approx(box.max.Z) == engraving.bounding_box().min.Z
