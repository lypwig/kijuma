"""Vérifie le livret : ses feuilles, son rivet et sa place sur l'axe du socle."""

from itertools import combinations, pairwise
from math import pi

import pytest
from build123d import *
from build123d.topology import Shape

from kijuma import config as c
from kijuma import utils as u
from kijuma.assembly import assembly
from kijuma.booklet import booklet, rivet_position, stack_thickness

TOLERANCE = 0.01  # mm
VOLUME_TOLERANCE = 0.05  # mm³, bruit de calcul d'un cylindre confondu avec son trou


@pytest.fixture(scope="module")
def leaves() -> list[Shape]:
    """Retourne les couvertures et les pages du livret, de l'arrière à l'avant."""
    return [p for p in booklet().children if p.label != c.booklet_rivet[0]]


@pytest.fixture(scope="module")
def pin() -> Shape:
    """Retourne le rivet du livret."""
    return next(p for p in booklet().children if p.label == c.booklet_rivet[0])


def test_booklet_has_two_covers_around_the_pages(leaves: list[Shape]) -> None:
    """Le livret a deux couvertures en carton, et `booklet_pages` pages en papier."""
    assert len(leaves) == c.booklet_pages + 2
    thicknesses = [round(p.bounding_box().size.Y, 3) for p in leaves]
    cover, page = c.cardboard_thickness, c.paper_thickness
    assert thicknesses == [cover, *[page] * c.booklet_pages, cover]


def test_leaves_are_square_with_rounded_corners(leaves: list[Shape]) -> None:
    """Chaque feuille est un carré de `booklet_size`, dont les 4 coins sont arrondis."""
    corner = (1 - pi / 4) * c.fillet**2 * 4
    hole = pi * (c.rivet_diam / 2) ** 2
    for leaf in leaves:
        box = leaf.bounding_box()
        assert pytest.approx(c.booklet_size, abs=TOLERANCE) == box.size.X
        assert pytest.approx(c.booklet_size, abs=TOLERANCE) == box.size.Z
        area = c.booklet_size**2 - corner - hole
        volume = sum(solid.volume for solid in leaf.solids())
        assert volume / box.size.Y == pytest.approx(area, abs=0.1)


def test_leaves_are_stacked_without_gap(leaves: list[Shape]) -> None:
    """Les feuilles se touchent, la couverture arrière étant la plus proche du socle."""
    boxes = [p.bounding_box() for p in leaves]
    for behind, front in pairwise(boxes):
        assert pytest.approx(behind.min.Y, abs=TOLERANCE) == front.max.Y
    assert (
        pytest.approx(
            -(u.rivet_seat + c.booklet_distance),
            abs=TOLERANCE,
        )
        == boxes[0].max.Y
    )
    total = boxes[0].max.Y - boxes[-1].min.Y
    assert total == pytest.approx(stack_thickness(), abs=TOLERANCE)


def test_booklet_is_on_the_axis_of_the_base(leaves: list[Shape]) -> None:
    """Le livret est centré sur l'axe des cadrans, qui passe par l'origine."""
    box = Compound(leaves).bounding_box()
    assert pytest.approx(0, abs=TOLERANCE) == box.center().X
    assert pytest.approx(0, abs=TOLERANCE) == box.center().Z


def test_rivet_is_in_the_top_left_corner(pin: Shape) -> None:
    """Le rivet est en haut à gauche, à `booklet_rivet_inset` des bords de la feuille."""
    center = pin.bounding_box().center()
    half = c.booklet_size / 2
    assert pytest.approx(-half + c.booklet_rivet_inset, abs=TOLERANCE) == center.X
    assert pytest.approx(half - c.booklet_rivet_inset, abs=TOLERANCE) == center.Z
    assert rivet_position() == pytest.approx((center.X, center.Z), abs=TOLERANCE)


def test_rivet_heads_rest_against_the_covers(leaves: list[Shape], pin: Shape) -> None:
    """Chaque tête du rivet est contre la face extérieure d'une couverture."""
    head = c.rivet_head[1]
    box, stack = pin.bounding_box(), Compound(leaves).bounding_box()
    assert box.max.Y - head == pytest.approx(stack.max.Y, abs=TOLERANCE)
    assert box.min.Y + head == pytest.approx(stack.min.Y, abs=TOLERANCE)


def test_booklet_parts_do_not_intersect(leaves: list[Shape], pin: Shape) -> None:
    """Aucune feuille ne traverse une autre, ni le rivet."""
    for first, second in combinations([*leaves, pin], 2):
        volume = sum(s.volume for s in (first & second).solids())
        assert volume < VOLUME_TOLERANCE, f"{first.label} / {second.label}"


def test_booklet_does_not_touch_the_rest_of_the_assembly() -> None:
    """Le livret est à `booklet_distance` du socle, sans rien du profil devant lui."""
    children = {p.label: p for p in assembly().children}
    gap = children[c.booklet_group_label].distance_to(children[c.merit_profile_label])
    # Le plus proche est la tête avant du rivet du socle, qui dépasse du siège
    expected = c.booklet_distance - c.rivet_head[1]
    assert gap == pytest.approx(expected, abs=TOLERANCE)


def test_assembly_groups_the_merit_profile_and_the_booklet_side_by_side() -> None:
    """Le profil de mérite et le livret sont deux groupes au même niveau."""
    root = assembly()
    assert root.label == c.assembly_label
    assert [p.label for p in root.children] == [
        c.merit_profile_label,
        c.booklet_group_label,
    ]
    profile = next(p for p in root.children if p.label == c.merit_profile_label)
    labels = [p.label for p in profile.children]
    assert c.base[0] in labels
    assert c.dials_group_label in labels
    assert c.booklet_group_label not in labels
