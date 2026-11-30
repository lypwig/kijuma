"""Vérifie les smileys gravés sur les onglets des cadrans, la bouche vers le rivet."""

from itertools import combinations
from math import atan2, degrees, hypot

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.assembly import merit_profile
from kijuma.dial import smileys

TOLERANCE = 1e-3
VOLUME_TOLERANCE = 1e-3  # mm³
EYES_AND_MOUTH = 3
TAB_RADII = u.dial_radius - c.dial_tab_height, u.dial_radius


def tab_angle(rank: int) -> float:
    """Retourne l'angle polaire du centre du smiley du cadran n° `rank`, en °."""
    return 180 + (rank + 0.5) * c.dial_tab_step


def polar_of(shape: Solid | Part) -> tuple[float, float]:
    """Retourne le rayon et l'angle (en °) du centre de la forme, dans le plan XZ."""
    center = shape.center()
    return hypot(center.X, center.Z), degrees(atan2(center.Z, center.X)) % 360


def mouth_and_eyes(rank: int) -> tuple[Solid, list[Solid]]:
    """Retourne la bouche, le plus large des solides, et les yeux du smiley n° `rank`."""
    solids = sorted(smileys(rank).solids(), key=lambda s: s.bounding_box().size.X)
    return solids[-1], solids[:-1]


@pytest.mark.parametrize("rank", range(len(c.dials)))
def test_smiley_has_two_eyes_and_a_mouth(rank: int) -> None:
    """Chaque smiley est fait de 2 yeux et d'une bouche."""
    assert len(smileys(rank).solids()) == EYES_AND_MOUTH


@pytest.mark.parametrize("rank", range(len(c.dials)))
def test_smiley_is_inside_the_visible_tab(rank: int) -> None:
    """Le smiley est sur l'onglet : entre ses rayons, et dans le pas angulaire visible."""
    box_points = [(v.X, v.Z) for v in smileys(rank).vertices()]
    radii = [hypot(x, z) for x, z in box_points]
    angles = [degrees(atan2(z, x)) % 360 for x, z in box_points]
    assert TAB_RADII[0] < min(radii)
    assert max(radii) < TAB_RADII[1]
    assert 180 + rank * c.dial_tab_step < min(angles)
    assert max(angles) < 180 + (rank + 1) * c.dial_tab_step
    # Centré sur le pas, au rayon médian de l'onglet, à l'épaisseur des traits près
    _, angle = polar_of(smileys(rank))
    assert pytest.approx(tab_angle(rank), abs=0.5) == angle


@pytest.mark.parametrize("rank", range(len(c.dials)))
def test_mouth_faces_the_rivet(rank: int) -> None:
    """Les yeux sont plus loin du rivet que la bouche : la bouche regarde le centre."""
    mouth, eyes = mouth_and_eyes(rank)
    mouth_radius, _ = polar_of(mouth)
    for eye in eyes:
        eye_radius, _ = polar_of(eye)
        assert eye_radius > mouth_radius
    # Les yeux sont à égale distance du rivet : le smiley est orienté vers lui
    first, second = (polar_of(eye)[0] for eye in eyes)
    assert pytest.approx(first, abs=0.05) == second


def test_smiley_moods_go_from_big_smile_to_big_frown() -> None:
    """Du premier au dernier cadran, la bouche passe du grand sourire à la grande moue."""
    # Un sourire bombe vers le rivet : son centre de gravité est plus près de lui que le
    # milieu de sa corde (entre ses bouts, les sommets les plus éloignés), et inversement
    # pour une moue
    bends = []
    for rank in range(len(c.dials)):
        mouth, _ = mouth_and_eyes(rank)
        points = [v.center() for v in mouth.vertices()]
        first, second = max(
            combinations(points, 2),
            key=lambda pair: (pair[0] - pair[1]).length,
        )
        middle = (first + second) * 0.5
        bends.append(hypot(middle.X, middle.Z) - polar_of(mouth)[0])
    assert bends == sorted(bends, reverse=True)
    assert bends[0] > 0 > bends[-1]


def test_smileys_follow_their_dial_and_rest_on_its_front_face() -> None:
    """Chaque smiley est dans le groupe de son cadran, en relief sur sa face avant."""
    group = next(p for p in merit_profile().children if p.label == c.dials_group_label)
    assert [g.label for g in group.children] == [label for label, _ in c.dials]
    for dial_group in group.children:
        dial_part, engraving = dial_group.children
        assert dial_part.label == c.dial_cardboard_label
        assert engraving.label == c.dial_smileys[0]
        # Le cadran n° i est à la profondeur du pivot n° (nombre de cadrans - i)
        rank = [label for label, _ in c.dials].index(dial_group.label)
        face = (len(c.dials) - rank) * c.cardboard_thickness
        box = engraving.bounding_box()
        assert pytest.approx(face, abs=TOLERANCE) == box.max.Y
        assert pytest.approx(face - c.cardboard_thickness / 10, abs=TOLERANCE) == box.min.Y


def test_smileys_do_not_cut_into_the_dials_at_rest() -> None:
    """Au repos, les smileys, en relief, ne pénètrent aucun cadran ni le présentoir."""
    children = {p.label: p for p in merit_profile().children}
    parts = [
        children[c.base_group_label],
        *(d for g in children[c.dials_group_label].children for d in g.children[:1]),
    ]
    for group in children[c.dials_group_label].children:
        engraving = group.children[1]
        for part in parts:
            common = part.intersect(engraving)
            volume = sum(s.volume for s in common.solids()) if common else 0
            assert volume < VOLUME_TOLERANCE


def test_smileys_have_their_label_and_color() -> None:
    """Les smileys ont le label et la couleur configurés."""
    part = smileys(0)
    assert part.label == c.dial_smileys[0]
    assert part.color is not None
    assert tuple(part.color) == tuple(Color(*c.dial_smileys[1]))
