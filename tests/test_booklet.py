"""Vérifie le livret : ses feuilles, son rivet et sa place sur l'axe du socle."""

from itertools import combinations, pairwise
from math import pi

import pytest
from build123d import *
from build123d.topology import Shape

from kijuma import config as c
from kijuma import utils as u
from kijuma.assembly import assembly
from kijuma.base import base
from kijuma.booklet import booklet, center_x, center_z, rivet_position, stack_thickness

TOLERANCE = 0.01  # mm
FLAT = 0.99  # composante minimale de la normale d'une face parallèle au plan XZ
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
    """Le livret a deux couvertures en carton, et une page en papier par cadran."""
    assert len(leaves) == len(c.dials) + 2
    thicknesses = [round(p.bounding_box().size.Y, 3) for p in leaves]
    cover, page = c.cardboard_thickness, c.paper_thickness
    assert thicknesses == [cover, *[page] * len(c.dials), cover]


def test_leaves_are_square_with_rounded_corners(leaves: list[Shape]) -> None:
    """Chaque feuille est un carré de `booklet_size` aux coins arrondis, percé du rivet."""
    corner = (1 - pi / 4) * c.fillet**2
    hole = pi * (c.rivet_diam / 2) ** 2
    big = (1 - pi / 4) * c.booklet_rivet_inset**2
    notch = c.booklet_notch_height * (c.booklet_size - c.booklet_notch_inset)
    for leaf in leaves:
        box = leaf.bounding_box()
        assert pytest.approx(c.booklet_size, abs=TOLERANCE) == box.size.X
        assert pytest.approx(c.booklet_size, abs=TOLERANCE) == box.size.Z
        covered = leaf in (leaves[0], leaves[-1])
        # 4 coins arrondis : avec l'encoche, 5 convexes et 1 concave, soit 4 en tout
        area = c.booklet_size**2 - hole - 3 * corner - big - (notch if covered else 0)
        volume = sum(solid.volume for solid in leaf.solids())
        assert volume / box.size.Y == pytest.approx(area, abs=0.1)


def inside(leaf: Shape, x: float, z: float) -> bool:
    """Retourne si la matière de la feuille contient le point (x, z), à mi-épaisseur."""
    return leaf.solids()[0].is_inside(Vector(x, leaf.bounding_box().center().Y, z))


def test_covers_are_notched_to_show_the_pages(leaves: list[Shape]) -> None:
    """Les couvertures ont une encoche en haut à droite, qui laisse voir les pages."""
    box = leaves[0].bounding_box()
    # Au milieu de l'encoche, à égale distance de ses côtés
    x = box.max.X - (c.booklet_size - c.booklet_notch_inset) / 2
    z = box.max.Z - c.booklet_notch_height / 2
    for leaf in leaves:
        assert inside(leaf, x, z) == (leaf not in (leaves[0], leaves[-1]))
    # L'encoche s'arrête à `booklet_notch_inset` du bord gauche, et à sa hauteur du haut
    for cover in (leaves[0], leaves[-1]):
        assert inside(cover, box.min.X + c.booklet_notch_inset / 2, box.max.Z - 1)
        assert inside(cover, x, box.max.Z - c.booklet_notch_height - 1)


def test_leaves_are_stacked_without_gap(leaves: list[Shape]) -> None:
    """Les feuilles se touchent, la couverture arrière étant la plus proche du socle."""
    boxes = [p.bounding_box() for p in leaves]
    for behind, front in pairwise(boxes):
        assert pytest.approx(behind.min.Y, abs=TOLERANCE) == front.max.Y
    assert pytest.approx(u.base_back, abs=TOLERANCE) == boxes[0].max.Y  # dos du socle
    total = boxes[0].max.Y - boxes[-1].min.Y
    assert total == pytest.approx(stack_thickness(), abs=TOLERANCE)


def test_booklet_is_beside_the_base_and_aligned_with_it(leaves: list[Shape]) -> None:
    """Le livret est à droite du socle, son bas et son dos alignés sur ceux du socle."""
    box = Compound(leaves).bounding_box()
    assert pytest.approx(u.base_half_width + c.booklet_distance, abs=TOLERANCE) == box.min.X
    assert pytest.approx(-u.base_half_width, abs=TOLERANCE) == box.min.Z
    assert pytest.approx(u.base_back, abs=TOLERANCE) == box.max.Y


def test_rivet_is_in_the_top_left_corner(pin: Shape) -> None:
    """Le rivet est en haut à gauche, à `booklet_rivet_inset` des bords de la feuille."""
    center = pin.bounding_box().center()
    half = c.booklet_size / 2
    left = center_x() - half
    assert pytest.approx(left + c.booklet_rivet_inset, abs=TOLERANCE) == center.X
    bottom = center_z() - half
    assert (
        pytest.approx(bottom + c.booklet_size - c.booklet_rivet_inset, abs=TOLERANCE)
        == center.Z
    )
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


def test_booklet_is_apart_from_the_base_by_the_distance() -> None:
    """Le livret est à `booklet_distance` du socle, la pièce la plus large du profil."""
    children = {p.label: p for p in assembly().children}
    gap = children[c.booklet_group_label].distance_to(children[c.merit_profile_label])
    assert gap == pytest.approx(c.booklet_distance, abs=TOLERANCE)


def box_faces(part: Shape) -> list[Face]:
    """Retourne les faces d'une pièce tournées vers l'arrière (+Y)."""
    return [f for f in part.faces() if f.normal_at().Y > FLAT]


def test_base_edges_match_the_derived_values() -> None:
    """Le bord droit, le bas et le dos du socle valent les valeurs données par `utils`."""
    box = base().bounding_box()
    assert pytest.approx(u.base_half_width, abs=TOLERANCE) == box.max.X
    assert pytest.approx(-u.base_half_width, abs=TOLERANCE) == box.min.Z
    # Le dos est celui du panneau arrière, seule face tournée vers l'arrière aussi grande
    # (la patte du support dépasse derrière, plus petite)
    panel = [f for f in box_faces(base()) if f.area > 0.9 * c.base_size**2]
    assert max(f.center().Y for f in panel) == pytest.approx(u.base_back, abs=TOLERANCE)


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


def rgba(part: Shape) -> tuple[float, ...]:
    """Retourne la couleur d'une pièce, qui doit en avoir une."""
    assert part.color is not None
    return tuple(part.color)


def test_covers_are_cardboard_colored_and_pages_have_the_dial_colors(
    leaves: list[Shape],
) -> None:
    """Les couvertures ont la couleur du socle, et les pages celles des cadrans."""
    cardboard = tuple(Color(*c.cardboard_color))
    assert rgba(leaves[0]) == cardboard == rgba(leaves[-1])
    assert c.base[1] == c.cardboard_color
    pages = leaves[1:-1]
    expected = [tuple(Color(*color)) for _, color in c.dials]
    assert [rgba(p) for p in pages] == expected[: len(pages)]


def test_pages_are_named_like_the_dials(leaves: list[Shape]) -> None:
    """Chaque page porte le label du cadran de même rang, de l'arrière à l'avant."""
    assert [p.label for p in leaves[1:-1]] == [label for label, _ in c.dials]


def test_pages_pivot_around_the_rivet(leaves: list[Shape], pin: Shape) -> None:
    """L'origine de chaque feuille est sur l'axe du rivet, autour duquel elle s'anime."""
    x, z = rivet_position()
    axis = pin.bounding_box().center()
    for leaf in leaves:
        position = leaf.location.position
        assert position.X == pytest.approx(x, abs=TOLERANCE) == pytest.approx(axis.X)
        assert position.Z == pytest.approx(z, abs=TOLERANCE) == pytest.approx(axis.Z)


def test_top_left_corner_is_rounded_around_the_rivet(
    leaves: list[Shape],
    pin: Shape,
) -> None:
    """Le coin haut gauche est un arc de rayon `booklet_rivet_inset` centré sur le rivet."""
    center = pin.bounding_box().center()
    for leaf in leaves:
        arcs = [
            e
            for e in leaf.edges()
            if e.geom_type == GeomType.CIRCLE
            and e.radius == pytest.approx(c.booklet_rivet_inset, abs=TOLERANCE)
        ]
        assert len(arcs) == 2  # noqa: PLR2004 - une par face
        assert pytest.approx(center.X, abs=TOLERANCE) == arcs[0].arc_center.X
        assert pytest.approx(center.Z, abs=TOLERANCE) == arcs[0].arc_center.Z
