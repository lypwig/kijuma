"""Vérifie les smileys gravés sur la face avant du présentoir, sous les onglets."""

from math import atan2, degrees, hypot

import pytest
from build123d import *
from build123d.topology import Shape

from kijuma import config as c
from kijuma.assembly import merit_profile
from kijuma.base import smileys, view_radii

TOLERANCE = 1e-3
VOLUME_TOLERANCE = 1e-3  # mm³
EYES_AND_MOUTH = 3


@pytest.fixture(scope="module")
def engraving() -> Shape:
    """Retourne les smileys du présentoir."""
    return smileys()


def tab_angle(rank: int) -> float:
    """Retourne l'angle polaire du centre du smiley n° `rank`, en °."""
    return 180 + (rank + 0.5) * c.dial_tab_step


def smiley_solids(engraving: Shape, rank: int) -> list[Solid]:
    """Retourne les solides (2 yeux, la bouche) du smiley n° `rank`, par angle polaire."""
    angle = tab_angle(rank)
    half = c.dial_tab_step / 4

    def polar(solid: Solid) -> float:
        center = solid.center()
        return degrees(atan2(center.Z, center.X)) % 360

    return [s for s in engraving.solids() if abs(polar(s) - angle) < half]


def test_smileys_are_engraved_on_the_front_face_of_the_display() -> None:
    """Les smileys ressortent vers l'avant de la face avant du présentoir (y = 0)."""
    box = smileys().bounding_box()
    assert pytest.approx(0, abs=TOLERANCE) == box.max.Y
    assert pytest.approx(-c.cardboard_thickness / 10, abs=TOLERANCE) == box.min.Y


def test_there_is_one_smiley_per_dial(engraving: Shape) -> None:
    """Chaque cadran a un smiley : 2 yeux et une bouche."""
    assert len(engraving.solids()) == EYES_AND_MOUTH * len(c.dials)
    for rank in range(len(c.dials)):
        assert len(smiley_solids(engraving, rank)) == EYES_AND_MOUTH


def test_each_smiley_is_inside_and_centered_on_its_tab(engraving: Shape) -> None:
    """Chaque smiley est centré sur son onglet, sous la fenêtre."""
    inner = view_radii()[1]
    for rank in range(len(c.dials)):
        box = Compound(smiley_solids(engraving, rank)).bounding_box()
        center = box.center()
        angle = degrees(atan2(center.Z, center.X)) % 360
        assert pytest.approx(tab_angle(rank), abs=0.5) == angle
        corners = [
            Vector(x, 0, z) for x in (box.min.X, box.max.X) for z in (box.min.Z, box.max.Z)
        ]
        farthest = max(hypot(p.X, p.Z) for p in corners)
        assert farthest <= inner - c.base_smiley_gap + c.base_smiley_size
        assert hypot(center.X, center.Z) < inner - c.base_smiley_gap


def test_smiley_moods_go_from_big_smile_to_big_frown(engraving: Shape) -> None:
    """Du premier au dernier cadran, la bouche passe du grand sourire à la grande moue."""
    bends = []
    for rank in range(len(c.dials)):
        mouth = max(smiley_solids(engraving, rank), key=lambda s: s.bounding_box().size.X)
        bends.append(mouth.bounding_box().center().Z - mouth.center().Z)
    assert bends == sorted(bends, reverse=True)
    assert bends[0] > 0 > bends[-1]


def test_smileys_do_not_cut_into_the_display_or_the_dials() -> None:
    """Les smileys, en relief, ne pénètrent ni le présentoir ni les cadrans."""
    children = {p.label: p for p in merit_profile().children}
    group = {p.label: p for p in children[c.base_group_label].children}
    engraving = group[c.base_smileys[0]]
    for part in (group[c.base[0]], *children[c.dials_group_label].children):
        common = part.intersect(engraving)
        assert sum(s.volume for s in common.solids()) < VOLUME_TOLERANCE if common else True


def test_smileys_have_their_label_and_color() -> None:
    """Les smileys ont le label et la couleur configurés."""
    part = smileys()
    assert part.label == c.base_smileys[0]
    assert part.color is not None
    assert tuple(part.color) == tuple(Color(*c.base_smileys[1]))
