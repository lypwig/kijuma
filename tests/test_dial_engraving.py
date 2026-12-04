"""Vérifie la gravure des cadrans : smiley, bouche vers le rivet, et arc de la base."""

from math import asin, atan2, degrees, hypot

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.assembly import merit_profile
from kijuma.dial import engraving, engraving_marks

TOLERANCE = 1e-3
EYES_AND_MOUTH = 3
TAB_RADII = u.tab_base_radius, u.dial_radius
SAMPLES = 20  # points relevés sur chaque ligne


def tab_angle(rank: int) -> float:
    """Retourne l'angle polaire du centre du smiley du cadran n° `rank`, en °."""
    return 180 + (rank + 0.5) * u.tab_step_angle


def polar_of(shape: Wire | Compound) -> tuple[float, float]:
    """Retourne le rayon et l'angle (en °) du centre de la forme, dans le plan XZ."""
    center = shape.center()
    return hypot(center.X, center.Z), degrees(atan2(center.Z, center.X)) % 360


def points_of(wires: list[Wire]) -> list[tuple[float, float]]:
    """Retourne des points relevés le long des lignes, dans le plan XZ."""
    points = [wire @ (i / SAMPLES) for wire in wires for i in range(SAMPLES + 1)]
    return [(p.X, p.Z) for p in points]


def lines(rank: int) -> list[Wire]:
    """Retourne les lignes du cadran n° `rank` : smiley, trait de largeur, puis arc."""
    # Les lignes sont dans l'ordre des gravures
    return list(engraving(rank).wires())


def arc_and_smiley(rank: int) -> tuple[Wire, list[Wire]]:
    """Retourne l'arc, dernière ligne, et celles du smiley du cadran n° `rank`."""
    wires = lines(rank)
    return wires[-1], wires[:-2]


def smiley_wires(rank: int) -> list[Wire]:
    """Retourne les lignes du smiley du cadran n° `rank` : deux yeux et la bouche."""
    return arc_and_smiley(rank)[1]


def mouth_and_eyes(rank: int) -> tuple[Wire, list[Wire]]:
    """Retourne la bouche, la plus longue ligne du smiley, et ses yeux."""
    wires = sorted(smiley_wires(rank), key=lambda w: w.length)
    return wires[-1], wires[:-1]


@pytest.mark.parametrize("rank", range(len(c.merit_profile.dials.labels)))
def test_engraving_has_a_smiley_a_width_mark_and_an_arc(rank: int) -> None:
    """La gravure est faite d'un smiley, d'un trait de largeur et d'un arc, en lignes."""
    assert len(lines(rank)) == EYES_AND_MOUTH + 2
    assert len(engraving_marks(rank)) == EYES_AND_MOUTH + 2
    assert not engraving(rank).solids()


@pytest.mark.parametrize("rank", range(len(c.merit_profile.dials.labels)))
def test_smiley_is_inside_the_visible_tab(rank: int) -> None:
    """Le smiley est sur l'onglet : entre ses rayons, et dans le pas angulaire visible."""
    box_points = points_of(smiley_wires(rank))
    radii = [hypot(x, z) for x, z in box_points]
    angles = [degrees(atan2(z, x)) % 360 for x, z in box_points]
    assert TAB_RADII[0] < min(radii)
    assert max(radii) < TAB_RADII[1]
    assert 180 + rank * u.tab_step_angle < min(angles)
    assert max(angles) < 180 + (rank + 1) * u.tab_step_angle
    # Centré sur le pas, au rayon médian de l'onglet
    _, angle = polar_of(Compound(smiley_wires(rank)))
    assert pytest.approx(tab_angle(rank), abs=0.5) == angle


@pytest.mark.parametrize("rank", range(len(c.merit_profile.dials.labels)))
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
    # milieu de sa corde (entre ses bouts), et inversement pour une moue
    bends = []
    for rank in range(len(c.merit_profile.dials.labels)):
        mouth, _ = mouth_and_eyes(rank)
        middle = (mouth.start_point() + mouth.end_point()) * 0.5
        bends.append(hypot(middle.X, middle.Z) - polar_of(mouth)[0])
    assert bends == sorted(bends, reverse=True)
    assert bends[0] > 0 > bends[-1]


@pytest.mark.parametrize("rank", range(len(c.merit_profile.dials.labels)))
def test_arc_is_centered_on_the_rivet_at_the_base_of_the_tabs(rank: int) -> None:
    """L'arc est une ligne centrée sur le rivet, au rayon de la base des onglets."""
    arc, _ = arc_and_smiley(rank)
    base = u.tab_base_radius
    points = points_of([arc])
    for x, z in points:
        assert hypot(x, z) == pytest.approx(base, abs=TOLERANCE)
    # Il va du pied arrondi de l'onglet, avant son bord, au bout du cadran, à 360°
    foot = (
        degrees(asin(c.construction.fillet.large / (base + c.construction.fillet.large)))
        if rank
        else 0
    )
    angles = [(degrees(atan2(z, x)) - 180) % 360 for x, z in points]
    assert pytest.approx(rank * u.tab_step_angle - foot, abs=0.1) == min(angles)
    assert max(angles) > 179  # noqa: PLR2004


def test_smileys_follow_their_dial_and_rest_on_its_front_face() -> None:
    """Chaque gravure est dans le groupe de son cadran, sur sa face avant."""
    group = next(
        p for p in merit_profile().children if p.label == c.merit_profile.dials.group_label
    )
    assert [g.label for g in group.children] == list(c.merit_profile.dials.labels)
    for dial_group in group.children:
        dial_part, engraved = dial_group.children
        assert dial_part.label == c.materials.paper.label
        assert engraved.label == c.assembly.engraving.label
        # Le cadran n° i est à la profondeur du pivot n° (nombre de cadrans - i)
        rank = list(c.merit_profile.dials.labels).index(dial_group.label)
        face = (
            c.materials.cardboard.thickness
            + (len(c.merit_profile.dials.labels) - 1 - rank) * u.dial_thickness
        )
        box = engraved.bounding_box()
        assert pytest.approx(face, abs=TOLERANCE) == box.max.Y
        assert pytest.approx(face, abs=TOLERANCE) == box.min.Y


def test_engraving_has_its_label_and_color() -> None:
    """La gravure a le label et la couleur configurés."""
    part = engraving(0)
    assert part.label == c.assembly.engraving.label
    assert part.color is not None
    assert tuple(part.color) == tuple(u.rgb(c.assembly.engraving.color))


@pytest.mark.parametrize("rank", range(len(c.merit_profile.dials.labels)))
def test_width_mark_is_a_radial_line_on_the_tab_at_one_tab_step(rank: int) -> None:
    """Le trait va vers le rivet, sur l'onglet, à un pas d'onglet de son début."""
    points = points_of([lines(rank)[-2]])
    base = u.tab_base_radius
    radii = [hypot(x, z) for x, z in points]
    # Il couvre la hauteur de l'onglet, de l'arc gravé au bord du cadran
    assert min(radii) == pytest.approx(base, abs=TOLERANCE)
    assert max(radii) == pytest.approx(u.dial_radius, abs=TOLERANCE)
    # Radial : tous ses points sont sur le même angle
    expected = 180 + (rank + 1) * u.tab_step_angle
    for x, z in points:
        assert degrees(atan2(z, x)) % 360 == pytest.approx(expected, abs=TOLERANCE)
    # Il est du même côté du smiley que la suite de l'onglet
    assert expected > tab_angle(rank)
