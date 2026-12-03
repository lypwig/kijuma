"""Vérifie la gravure des cadrans : smiley, bouche vers le rivet, et arc de la base."""

from itertools import combinations
from math import asin, atan2, degrees, hypot

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.assembly import merit_profile
from kijuma.dial import engraving, engraving_outlines

TOLERANCE = 1e-3
VOLUME_TOLERANCE = 1e-3  # mm³
EYES_AND_MOUTH = 3
TAB_RADII = u.tab_base_radius, u.dial_radius


def tab_angle(rank: int) -> float:
    """Retourne l'angle polaire du centre du smiley du cadran n° `rank`, en °."""
    return 180 + (rank + 0.5) * c.dial_tab_step


def polar_of(shape: Solid | Compound) -> tuple[float, float]:
    """Retourne le rayon et l'angle (en °) du centre de la forme, dans le plan XZ."""
    center = shape.center()
    return hypot(center.X, center.Z), degrees(atan2(center.Z, center.X)) % 360


def arc_and_smiley(rank: int) -> tuple[Solid, list[Solid]]:
    """Retourne l'arc, dernier solide, et ceux du smiley du cadran n° `rank`."""
    # Les solides sont dans l'ordre des gravures : smiley, trait de largeur, arc
    solids = list(engraving(rank).solids())
    return solids[-1], solids[:-2]


def width_mark_solid(rank: int) -> Solid:
    """Retourne le solide du trait de largeur de l'onglet du cadran n° `rank`."""
    return list(engraving(rank).solids())[-2]


def smiley_solids(rank: int) -> list[Solid]:
    """Retourne les solides du smiley du cadran n° `rank` : deux yeux et la bouche."""
    return arc_and_smiley(rank)[1]


def mouth_and_eyes(rank: int) -> tuple[Solid, list[Solid]]:
    """Retourne la bouche, le plus gros des solides du smiley, et ses yeux."""
    solids = sorted(smiley_solids(rank), key=lambda s: s.volume)
    return solids[-1], solids[:-1]


@pytest.mark.parametrize("rank", range(len(c.dials)))
def test_engraving_has_a_smiley_a_width_mark_and_an_arc(rank: int) -> None:
    """La gravure est faite d'un smiley, d'un trait de largeur et d'un arc."""
    assert len(engraving(rank).solids()) == EYES_AND_MOUTH + 2
    assert len(engraving_outlines(rank)) == EYES_AND_MOUTH + 2


@pytest.mark.parametrize("rank", range(len(c.dials)))
def test_smiley_is_inside_the_visible_tab(rank: int) -> None:
    """Le smiley est sur l'onglet : entre ses rayons, et dans le pas angulaire visible."""
    box_points = [(v.X, v.Z) for s in smiley_solids(rank) for v in s.vertices()]
    radii = [hypot(x, z) for x, z in box_points]
    angles = [degrees(atan2(z, x)) % 360 for x, z in box_points]
    assert TAB_RADII[0] < min(radii)
    assert max(radii) < TAB_RADII[1]
    assert 180 + rank * c.dial_tab_step < min(angles)
    assert max(angles) < 180 + (rank + 1) * c.dial_tab_step
    # Centré sur le pas, au rayon médian de l'onglet, à l'épaisseur des traits près
    _, angle = polar_of(Compound(smiley_solids(rank)))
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


@pytest.mark.parametrize("rank", range(len(c.dials)))
def test_arc_is_centered_on_the_rivet_at_the_base_of_the_tabs(rank: int) -> None:
    """L'arc est un trait centré sur le rivet, au rayon de la base des onglets."""
    arc, _ = arc_and_smiley(rank)
    base = u.tab_base_radius
    radii = [hypot(v.X, v.Z) for v in arc.vertices()]
    assert pytest.approx(base, abs=c.line_width) == sum(radii) / len(radii)
    assert max(radii) - min(radii) <= c.line_width + TOLERANCE
    # Il va du pied arrondi de l'onglet, avant son bord, au bout du cadran, à 360°
    foot = degrees(asin(c.fillet / (base + c.fillet))) if rank else 0
    angles = [(degrees(atan2(v.Z, v.X)) - 180) % 360 for v in arc.vertices()]
    assert pytest.approx(rank * c.dial_tab_step - foot, abs=0.1) == min(angles)
    assert max(angles) > 179  # noqa: PLR2004


def test_smileys_follow_their_dial_and_rest_on_its_front_face() -> None:
    """Chaque gravure est dans le groupe de son cadran, en relief sur sa face avant."""
    group = next(p for p in merit_profile().children if p.label == c.dials_group_label)
    assert [g.label for g in group.children] == [label for label, _ in c.dials]
    for dial_group in group.children:
        dial_part, engraved = dial_group.children
        assert dial_part.label == c.paper[0]
        assert engraved.label == c.engraving[0]
        # Le cadran n° i est à la profondeur du pivot n° (nombre de cadrans - i)
        rank = [label for label, _ in c.dials].index(dial_group.label)
        face = c.cardboard_thickness + (len(c.dials) - 1 - rank) * u.dial_thickness
        box = engraved.bounding_box()
        assert pytest.approx(face, abs=TOLERANCE) == box.max.Y
        assert pytest.approx(face - u.dial_thickness / 10, abs=TOLERANCE) == box.min.Y


def test_smileys_do_not_cut_into_the_dials_at_rest() -> None:
    """
    Au repos, les smileys, en relief, ne pénètrent aucun cadran ni le présentoir.

    L'arc, à la limite des onglets, est à demi sur le cadran placé devant, et le trait de
    largeur est sous les onglets des autres cadrans : ils en sont exclus.
    """
    children = {p.label: p for p in merit_profile().children}
    # Les cadrans et leurs gravures sont décalés de la marge de la course, comme leur groupe
    rest = Rotation(0, u.travel_margin, 0)
    parts = [
        children[c.base_group_label],
        *(rest * d for g in children[c.dials_group_label].children for d in g.children[:1]),
    ]
    for group in children[c.dials_group_label].children:
        # Les solides du smiley, placés comme la gravure du cadran
        # (dans l'ordre des gravures : smiley, trait de largeur, arc)
        smiley = [rest * s for s in list(group.children[1].solids())[:-2]]
        for part in parts:
            common = part.intersect(Compound(smiley))
            volume = sum(s.volume for s in common.solids()) if common else 0
            assert volume < VOLUME_TOLERANCE


def test_engraving_has_its_label_and_color() -> None:
    """La gravure a le label et la couleur configurés."""
    part = engraving(0)
    assert part.label == c.engraving[0]
    assert part.color is not None
    assert tuple(part.color) == tuple(Color(*c.engraving[1]))


@pytest.mark.parametrize("rank", range(len(c.dials)))
def test_width_mark_is_a_radial_stroke_on_the_tab_at_one_tab_step(rank: int) -> None:
    """Le trait va vers le rivet, sur l'onglet, à un pas d'onglet de son début."""
    mark = width_mark_solid(rank)
    points = [(v.X, v.Z) for v in mark.vertices()]
    base = u.tab_base_radius
    radii = [hypot(x, z) for x, z in points]
    # Il couvre la hauteur de l'onglet, de l'arc gravé au bord du cadran
    assert min(radii) == pytest.approx(base, abs=TOLERANCE)
    assert max(radii) == pytest.approx(u.dial_radius, abs=TOLERANCE)
    # Radial : tous ses points sont sur le même angle, à l'épaisseur du trait près
    expected = 180 + (rank + 1) * c.dial_tab_step
    for (x, z), radius in zip(points, radii, strict=True):
        angle = degrees(atan2(z, x)) % 360
        assert abs(angle - expected) <= degrees(c.line_width / radius)
    # Il est du même côté du smiley que la suite de l'onglet
    assert expected > tab_angle(rank)
