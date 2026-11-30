"""Vérifie le livret : ses feuillets, son rivet et sa place sur l'axe du présentoir."""

from itertools import combinations, pairwise
from math import asin, hypot, pi, sqrt, tan

import pytest
from build123d import *
from build123d.topology import Shape

from kijuma import config as c
from kijuma import utils as u
from kijuma.assembly import assembly
from kijuma.base import base
from kijuma.booklet import (
    booklet,
    center_x,
    center_z,
    fold_height,
    foot_corner,
    notch_width,
    rivet_position,
    spine_width,
    stack_thickness,
)

TOLERANCE = 0.01  # mm
PAGE_FACES = ("avant", "arrière")  # un feuillet a deux faces, et un arc par face
FLAT = 0.99  # composante minimale de la normale d'une face parallèle au plan XZ
VOLUME_TOLERANCE = 0.05  # mm³, bruit de calcul d'un cylindre confondu avec son trou


def cover_group() -> Shape:
    """Retourne le groupe de la couverture : son carton et ses smileys."""
    return next(p for p in booklet().children if p.label == c.booklet_cover_group_label)


@pytest.fixture(scope="module")
def cover() -> Shape:
    """Retourne la couverture du livret."""
    return next(p for p in cover_group().children if p.label == c.booklet_cover[0])


@pytest.fixture(scope="module")
def pages() -> list[Shape]:
    """Retourne les pages du livret, de l'arrière à l'avant."""
    group = next(p for p in booklet().children if p.label == c.booklet_pages_group_label)
    return list(group.children)


@pytest.fixture(scope="module")
def engraving() -> Shape:
    """Retourne les smileys gravés sur la couverture avant."""
    return next(p for p in cover_group().children if p.label == c.booklet_smileys[0])


@pytest.fixture(scope="module")
def pin() -> Shape:
    """Retourne le rivet du livret."""
    return next(p for p in booklet().children if p.label == c.booklet_rivet[0])


def fold_top() -> float:
    """Retourne la hauteur de la couverture ou d'une page, au-dessus du pli."""
    return fold_height() - center_z() + c.booklet_size / 2


def volume(part: Shape) -> float:
    """Retourne le volume de la matière d'une pièce."""
    return sum(s.volume for s in part.solids())


def arc_extension(fillet: float = c.fillet) -> float:
    """
    Retourne l'aire que retire à un feuillet encoché le prolongement de l'arc du rivet.

    L'arc descend jusqu'au bas de l'encoche, au lieu de rejoindre le haut du feuillet par
    un congé : on retire ce qui est hors du cercle, entre le haut et le bas de l'encoche,
    et on rend l'aire du congé de `fillet`, entre l'arc et le bas de l'encoche.
    """
    radius, height = c.booklet_rivet_inset, c.booklet_notch_height
    wall = notch_start_x()
    reach = sqrt(radius**2 - (radius - height) ** 2)  # où l'arc touche le bas de l'encoche
    inside = reach / 2 * (radius - height) + radius**2 / 2 * asin(reach / radius)
    inside -= (radius - height) * reach
    angle = pi / 2 + asin((radius - height) / radius)
    return wall * height - inside - fillet**2 * (1 / tan(angle / 2) - (pi - angle) / 2)


def notch_start_x() -> float:
    """Retourne le début de l'encoche, depuis le rivet."""
    return c.booklet_size - c.booklet_rivet_inset - notch_width()


def foot_fillet_area(steps: int = 2000) -> float:
    """
    Retourne l'aire que le congé du pied de l'onglet n° 0 ajoute, hors du cercle du rivet.

    Le congé remplit le coin entre l'onglet et le bas de l'encoche, sous un disque de
    `fillet` de rayon. Ce qui est dans le cercle du rivet existe déjà : on intègre le reste.
    """
    radius, wall = c.fillet, notch_start_x()
    center_x_, center_z_ = (
        wall - radius,
        c.booklet_rivet_inset - c.booklet_notch_height + radius,
    )
    bottom = center_z_ - radius
    total, width = 0.0, radius / steps
    for i in range(steps):
        x = center_x_ + (i + 0.5) * width
        top = center_z_ - sqrt(radius**2 - (x - center_x_) ** 2)  # bas du disque
        circle = sqrt(max(c.booklet_rivet_inset**2 - x**2, 0))  # haut du cercle du rivet
        total += max(0, top - max(bottom, circle)) * width
    return total


def corners(radius: float) -> float:
    """Retourne l'aire que retire un arrondi de ce rayon à un angle droit."""
    return (1 - pi / 4) * radius**2


def test_booklet_has_a_single_cover_around_the_pages(
    cover: Shape,
    pages: list[Shape],
) -> None:
    """Le livret a une couverture en carton d'un seul morceau, et une page par cadran."""
    assert len(cover.solids()) == 1
    assert len(pages) == len(c.dials)
    thicknesses = [round(p.bounding_box().size.Y, 3) for p in pages]
    assert thicknesses == [c.paper_thickness] * len(c.dials)
    assert pytest.approx(stack_thickness(), abs=TOLERANCE) == cover.bounding_box().size.Y


def test_pages_are_squarish_with_rounded_corners(pages: list[Shape]) -> None:
    """Les pages sont à coins ronds, `booklet_size` de large, et reposent sur le pli."""
    height = c.booklet_size - fold_top()
    hole = pi * (c.rivet_diam / 2) ** 2
    area = c.booklet_size * height - hole - corners(c.fillet)  # coin bas droit
    area -= corners(c.booklet_rivet_inset)
    # Sous l'encoche, il ne reste que l'onglet. Les arrondis de ses coins (au plus 7 par
    # page, de moins de 0,6 mm² chacun) restent dans la tolérance
    area -= (len(c.dials) - 1) / len(c.dials) * notch_width() * c.booklet_notch_height
    # Le bas gauche est coupé sous l'arc centré sur le rivet, de rayon `swing`
    swing, side = rivet_position()[1] - fold_height(), c.booklet_rivet_inset
    area -= side * swing - (
        side / 2 * sqrt(swing**2 - side**2) + swing**2 / 2 * asin(side / swing)
    )
    # Le coin entre le bord gauche et l'arc, aigu, est arrondi lui aussi
    angle = pi / 2 - asin(side / swing)
    area -= c.fillet**2 * (1 / tan(angle / 2) - (pi - angle) / 2)
    for slot, page in enumerate(pages):
        box = page.bounding_box()
        assert pytest.approx(c.booklet_size, abs=TOLERANCE) == box.size.X
        assert pytest.approx(height, abs=TOLERANCE) == box.size.Z
        expected = area - arc_extension()
        if slot == 0:
            # Le coin haut gauche de l'onglet n° 0, qui n'est plus dans le haut de la page,
            # est arrondi lui aussi, et son pied l'est du côté de l'arc, comme de l'autre
            expected = area - arc_extension(0) + foot_fillet_area() - corners(c.fillet)
        assert volume(page) / box.size.Y == pytest.approx(expected, abs=1), f"page {slot}"


def test_pages_turn_without_touching_the_cover(cover: Shape, pages: list[Shape]) -> None:
    """Une page qui pivote autour du rivet, sur toute sa course, épargne la couverture."""
    x, z = rivet_position()
    axis = Axis((x, 0, z), (0, 1, 0))
    steps = 9
    for page in (pages[0], pages[-1]):
        for step in range(steps + 1):
            angle = c.animated_page_angle * step / steps
            turned = page.rotate(axis, angle)
            assert volume(turned & cover) < VOLUME_TOLERANCE, f"{page.label} à {angle}°"


def test_cover_is_two_flaps_joined_by_a_fold(cover: Shape) -> None:
    """La couverture est un carré de `booklet_size` : deux côtés et un pli en tube."""
    box = cover.bounding_box()
    assert pytest.approx(c.booklet_size, abs=TOLERANCE) == box.size.X
    assert pytest.approx(c.booklet_size, abs=TOLERANCE) == box.size.Z
    hole = pi * (c.rivet_diam / 2) ** 2
    notch = c.booklet_notch_height * (c.booklet_size - c.booklet_notch_inset)
    # La couverture arrière a un coin haut droit de plus. L'avant a l'encoche : avec
    # le haut gauche, 3 coins convexes et 1 concave, soit 1 petit net
    back = c.booklet_size * (c.booklet_size - fold_top()) - hole
    back -= corners(c.fillet) + corners(c.booklet_rivet_inset)
    flap = back - notch - arc_extension()
    reach = c.bend_radius + c.cardboard_thickness
    bends = pi / 2 * (reach**2 - c.bend_radius**2)  # 2 quarts de tube
    fold = (bends + spine_width() * c.cardboard_thickness) * c.booklet_size
    expected = c.cardboard_thickness * (back + flap) + fold
    assert volume(cover) == pytest.approx(expected, abs=1)


def test_fold_is_at_the_bottom_of_the_booklet(cover: Shape) -> None:
    """Le pli est au bas de la couverture, sous les pages, qu'il relie aux deux côtés."""
    box, middle = cover.bounding_box(), cover.bounding_box().center().Y
    x = box.center().X
    # Sous les pages, la matière est continue d'un côté à l'autre
    assert inside(cover, x, middle, box.min.Z + c.cardboard_thickness / 2)
    # Au-dessus du pli, les deux côtés sont séparés par les pages
    assert not inside(cover, x, middle, fold_height() + 1)
    for flap in (
        box.max.Y - c.cardboard_thickness / 2,
        box.min.Y + c.cardboard_thickness / 2,
    ):
        assert inside(cover, x, flap, fold_height() + 1)


def test_fold_is_bent_like_the_base(cover: Shape) -> None:
    """Les plis ont le rayon de courbure du présentoir, et la tranche est plane."""
    arcs = [
        e
        for e in cover.edges()
        if e.geom_type == GeomType.CIRCLE
        and e.radius == pytest.approx(c.bend_radius, abs=TOLERANCE)
    ]
    assert len(arcs) == 4  # noqa: PLR2004 - 2 plis, vus de chaque bout de la couverture
    assert {round(a.arc_center.Z, 3) for a in arcs} == {round(fold_height(), 3)}
    assert spine_width() > 0
    box = cover.bounding_box()
    spine = [f for f in cover.faces() if f.normal_at().Z < -FLAT]
    assert len(spine) == 1
    assert spine[0].area == pytest.approx(spine_width() * c.booklet_size, abs=TOLERANCE)
    assert pytest.approx(box.min.Z, abs=TOLERANCE) == spine[0].center().Z


def inside(part: Shape, x: float, y: float, z: float) -> bool:
    """Retourne si la matière de la pièce contient le point (x, y, z)."""
    return part.solids()[0].is_inside(Vector(x, y, z))


def test_front_flap_is_notched_to_show_the_pages(cover: Shape, pages: list[Shape]) -> None:
    """La couverture avant a une encoche en haut à droite, qui laisse voir les pages."""
    box = cover.bounding_box()
    # Au milieu de l'encoche, à égale distance de ses côtés
    x = box.max.X - (c.booklet_size - c.booklet_notch_inset) / 2
    z = box.max.Z - c.booklet_notch_height / 2
    back = box.max.Y - c.cardboard_thickness / 2
    front = box.min.Y + c.cardboard_thickness / 2
    assert inside(cover, x, back, z)  # la couverture arrière est entière
    assert not inside(cover, x, front, z)
    # L'encoche s'arrête à `booklet_notch_inset` du bord gauche, et à sa hauteur du haut
    assert inside(cover, box.min.X + c.booklet_notch_inset / 2, front, box.max.Z - 1)
    assert inside(cover, x, front, box.max.Z - c.booklet_notch_height - 1)
    # Les pages se voient par l'encoche : leurs onglets en occupent la largeur
    seen = [p for p in pages if inside(p, x, p.bounding_box().center().Y, z)]
    assert len(seen) == 1


def test_pages_have_tabs_spread_over_the_notch(cover: Shape, pages: list[Shape]) -> None:
    """Chaque page a un onglet sous l'encoche, à égale largeur : toutes se voient."""
    box = cover.bounding_box()
    width = notch_width() / len(pages)
    left = box.max.X - notch_width()
    z = box.max.Z - c.booklet_notch_height / 2
    for rank, page in enumerate(pages):
        y = page.bounding_box().center().Y
        for slot in range(len(pages)):
            x = left + (slot + 0.5) * width
            assert inside(page, x, y, z) == (slot == rank), f"{page.label} / onglet {slot}"
        # Sous l'encoche, la page est entière
        assert inside(page, left + width / 2, y, box.max.Z - c.booklet_notch_height - 1)
        # Sa largeur d'onglet est celle de la répartition
        assert inside(page, left + rank * width + 1, y, z)
        if rank:
            assert not inside(page, left + rank * width - 1, y, z)


def test_pages_are_stacked_inside_the_cover_with_a_clearance(
    cover: Shape,
    pages: list[Shape],
) -> None:
    """Les pages se touchent, avec un jeu de chaque côté de la couverture."""
    boxes = [p.bounding_box() for p in pages]
    for behind, front in pairwise(boxes):
        assert pytest.approx(behind.min.Y, abs=TOLERANCE) == front.max.Y
    outer = cover.bounding_box()
    assert pytest.approx(u.base_back, abs=TOLERANCE) == outer.max.Y  # dos du présentoir
    edge = c.cardboard_thickness + c.booklet_clearance
    assert pytest.approx(outer.max.Y - edge, abs=TOLERANCE) == boxes[0].max.Y
    assert pytest.approx(outer.min.Y + edge, abs=TOLERANCE) == boxes[-1].min.Y
    assert pytest.approx(stack_thickness(), abs=TOLERANCE) == outer.size.Y


def test_pages_are_apart_from_the_cover_by_the_clearance(
    cover: Shape,
    pages: list[Shape],
) -> None:
    """Les pages extrêmes sont à `booklet_clearance` de la couverture, sans la toucher."""
    for page in (pages[0], pages[-1]):
        gap = cover.distance_to(page)
        assert gap == pytest.approx(c.booklet_clearance, abs=TOLERANCE)


def test_booklet_is_beside_the_base_and_aligned_with_it(cover: Shape) -> None:
    """Le livret est à droite du présentoir, son bas et son dos alignés sur les siens."""
    box = cover.bounding_box()
    assert pytest.approx(u.base_half_width + c.booklet_distance, abs=TOLERANCE) == box.min.X
    assert pytest.approx(-u.base_half_width, abs=TOLERANCE) == box.min.Z
    assert pytest.approx(u.base_back, abs=TOLERANCE) == box.max.Y


def test_rivet_is_in_the_top_left_corner(pin: Shape) -> None:
    """Le rivet est en haut à gauche, à `booklet_rivet_inset` des bords du feuillet."""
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


def test_rivet_heads_rest_against_the_cover(cover: Shape, pin: Shape) -> None:
    """Chaque tête du rivet est contre la face extérieure d'un côté de la couverture."""
    head = c.rivet_head[1]
    box, stack = pin.bounding_box(), cover.bounding_box()
    assert box.max.Y - head == pytest.approx(stack.max.Y, abs=TOLERANCE)
    assert box.min.Y + head == pytest.approx(stack.min.Y, abs=TOLERANCE)


def test_booklet_parts_do_not_intersect(
    cover: Shape,
    pages: list[Shape],
    pin: Shape,
    engraving: Shape,
) -> None:
    """Aucune page ne traverse une autre, ni la couverture, ni les smileys, ni le rivet."""
    for first, second in combinations([cover, engraving, *pages, pin], 2):
        overlap = volume(first & second)
        assert overlap < VOLUME_TOLERANCE, f"{first.label} / {second.label}"


def test_booklet_is_apart_from_the_base_by_the_distance() -> None:
    """Le livret est à `booklet_distance` du présentoir, pièce la plus large du profil."""
    children = {p.label: p for p in assembly().children}
    gap = children[c.booklet_group_label].distance_to(children[c.merit_profile_label])
    assert gap == pytest.approx(c.booklet_distance, abs=TOLERANCE)


def box_faces(part: Shape) -> list[Face]:
    """Retourne les faces d'une pièce tournées vers l'arrière (+Y)."""
    return [f for f in part.faces() if f.normal_at().Y > FLAT]


def test_base_edges_match_the_derived_values() -> None:
    """Le bord droit, le bas et le dos du présentoir suivent les valeurs de `utils`."""
    box = base().bounding_box()
    assert pytest.approx(u.base_half_width, abs=TOLERANCE) == box.max.X
    assert pytest.approx(-u.base_half_width, abs=TOLERANCE) == box.min.Z
    # Le dos est celui du panneau arrière, seule face tournée vers l'arrière aussi grande
    # (la jambe dépasse derrière, plus petite)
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
    assert c.base_group_label in labels
    assert c.dials_group_label in labels
    assert c.booklet_group_label not in labels


def rgba(part: Shape) -> tuple[float, ...]:
    """Retourne la couleur d'une pièce, qui doit en avoir une."""
    assert part.color is not None
    return tuple(part.color)


def test_cover_is_cardboard_colored_and_pages_have_the_dial_colors(
    cover: Shape,
    pages: list[Shape],
) -> None:
    """La couverture a la couleur du présentoir, et les pages celles des cadrans."""
    assert rgba(cover) == tuple(Color(*c.cardboard_color))
    assert c.base[1] == c.cardboard_color
    assert [rgba(p) for p in pages] == [tuple(Color(*color)) for _, color in c.dials]


def test_pages_are_in_their_own_group() -> None:
    """Le livret a le groupe de la couverture, celui des pages et le rivet."""
    children = booklet().children
    assert [p.label for p in children] == [
        c.booklet_cover_group_label,
        c.booklet_pages_group_label,
        c.booklet_rivet[0],
    ]
    assert [p.label for p in children[0].children] == [
        c.booklet_cover[0],
        c.booklet_smileys[0],
    ]
    assert len(children[1].children) == len(c.dials)


def test_pages_are_named_like_the_dials(pages: list[Shape]) -> None:
    """Chaque page porte le label du cadran de même rang, de l'arrière à l'avant."""
    assert [p.label for p in pages] == [label for label, _ in c.dials]


def test_pages_pivot_around_the_rivet(pages: list[Shape], pin: Shape) -> None:
    """L'origine de chaque page est sur l'axe du rivet, autour duquel elle s'anime."""
    x, z = rivet_position()
    axis = pin.bounding_box().center()
    for page in pages:
        position = page.location.position
        assert position.X == pytest.approx(x, abs=TOLERANCE) == pytest.approx(axis.X)
        assert position.Z == pytest.approx(z, abs=TOLERANCE) == pytest.approx(axis.Z)


def test_top_left_corner_is_rounded_around_the_rivet(
    cover: Shape,
    pages: list[Shape],
    pin: Shape,
) -> None:
    """Le coin haut gauche est un arc de rayon `booklet_rivet_inset` centré sur le rivet."""
    center = pin.bounding_box().center()
    for part, faces in [(cover, 4), *((page, 2) for page in pages)]:
        arcs = [
            e
            for e in part.edges()
            if e.geom_type == GeomType.CIRCLE
            and e.radius == pytest.approx(c.booklet_rivet_inset, abs=TOLERANCE)
        ]
        assert len(arcs) == faces  # un arc par face de feuillet
        for arc in arcs:
            assert pytest.approx(center.X, abs=TOLERANCE) == arc.arc_center.X
            assert pytest.approx(center.Z, abs=TOLERANCE) == arc.arc_center.Z


def test_top_left_arc_goes_down_to_the_bottom_of_the_notch(
    cover: Shape,
    pages: list[Shape],
    pin: Shape,
) -> None:
    """Sous l'encoche, l'arc du coin haut gauche descend jusqu'au bas des onglets."""
    center = pin.bounding_box().center()
    notch_bottom = center.Z + c.booklet_rivet_inset - c.booklet_notch_height
    # La couverture arrière n'est pas encochée : son arc s'arrête au haut du livret
    for part, faces in [(cover, 2), *((page, 2) for page in pages)]:
        arcs = [
            e
            for e in part.edges()
            if e.geom_type == GeomType.CIRCLE
            and e.radius == pytest.approx(c.booklet_rivet_inset, abs=TOLERANCE)
            and pytest.approx(center.X, abs=TOLERANCE) == e.arc_center.X
        ]
        ends = [max(arc.vertices(), key=lambda v: v.X).Z for arc in arcs]
        # Un congé raccourcit un peu l'arc (sauf devant le 1er onglet)
        assert (
            sum(notch_bottom - TOLERANCE <= z < notch_bottom + c.fillet for z in ends)
            == faces
        )


def test_foot_of_first_tab_has_a_mini_fillet_against_the_arc(
    pages: list[Shape],
    pin: Shape,
) -> None:
    """L'angle entre l'arc et le congé de l'onglet n° 0 a un congé de `light_fillet`."""
    center = pin.bounding_box().center()
    meeting = foot_corner(notch_start_x(), c.booklet_rivet_inset - c.booklet_notch_height)
    minis = [
        e
        for e in pages[0].edges()
        if e.geom_type == GeomType.CIRCLE
        and e.radius == pytest.approx(c.light_fillet, abs=TOLERANCE)
    ]
    assert len(minis) == len(PAGE_FACES)
    for mini in minis:
        gap = hypot(
            mini.arc_center.X - center.X - meeting.X,
            mini.arc_center.Z - center.Z - meeting.Y,
        )
        assert gap < 3 * c.light_fillet


def smiley_solids(engraving: Shape, rank: int) -> list[Solid]:
    """Retourne les 3 solides (2 yeux, la bouche) du smiley n° `rank`, sous l'onglet."""
    width = notch_width() / len(c.dials)
    left = center_x() + c.booklet_size / 2 - notch_width() + rank * width
    return [s for s in engraving.solids() if left < s.center().X < left + width]


def test_smileys_are_engraved_on_the_front_of_the_cover(
    cover: Shape,
    engraving: Shape,
) -> None:
    """Les smileys sont gravés sur la face avant de la couverture, contre elle."""
    outer, box = cover.bounding_box(), engraving.bounding_box()
    assert pytest.approx(outer.min.Y, abs=TOLERANCE) == box.max.Y
    assert pytest.approx(c.cardboard_thickness / 10, abs=TOLERANCE) == box.size.Y
    assert len(engraving.solids()) == 3 * len(c.dials)


def test_each_smiley_is_below_its_tab(engraving: Shape) -> None:
    """Chaque smiley est centré sous son onglet, sous l'encoche, à `booklet_smiley_gap`."""
    width = notch_width() / len(c.dials)
    left = center_x() + c.booklet_size / 2 - notch_width()
    notch_bottom = center_z() + c.booklet_size / 2 - c.booklet_notch_height
    for rank in range(len(c.dials)):
        solids = smiley_solids(engraving, rank)
        assert len(solids) == 3  # noqa: PLR2004 - 2 yeux, 1 bouche
        box = Compound(solids).bounding_box()
        assert pytest.approx(left + (rank + 0.5) * width, abs=TOLERANCE) == box.center().X
        assert notch_bottom - c.booklet_smiley_gap + TOLERANCE >= box.max.Z
        assert min(width, c.booklet_smiley_size) + TOLERANCE >= box.size.X


def test_smiley_moods_go_from_big_smile_to_big_frown(engraving: Shape) -> None:
    """La bouche passe du grand sourire à la grande moue, en étant droite au milieu."""
    bends = []
    for rank in range(len(c.dials)):
        mouth = max(smiley_solids(engraving, rank), key=lambda s: s.bounding_box().size.X)
        # Le milieu d'un sourire est plus bas que les bouts, donc sa masse aussi
        bends.append(mouth.bounding_box().center().Z - mouth.center().Z)
    assert bends == sorted(bends, reverse=True)
    assert bends[0] > 0 > bends[-1]
    assert bends[0] == pytest.approx(-bends[-1], abs=TOLERANCE)
    assert abs(bends[len(bends) // 2]) < TOLERANCE


def test_smiley_mouths_are_aligned_vertically(engraving: Shape) -> None:
    """Les bouches sont centrées à la même hauteur, quelle que soit leur courbure."""
    heights = []
    for rank in range(len(c.dials)):
        mouth = max(smiley_solids(engraving, rank), key=lambda s: s.bounding_box().size.X)
        heights.append(mouth.bounding_box().center().Z)
    assert heights == pytest.approx([heights[0]] * len(heights), abs=TOLERANCE)


def test_smiley_eyes_are_round_and_symmetric(engraving: Shape) -> None:
    """Les deux yeux sont de petits ronds, à la même hauteur, de part et d'autre."""
    for rank in range(len(c.dials)):
        solids = smiley_solids(engraving, rank)
        eyes = sorted(solids, key=lambda s: s.bounding_box().size.X)[:2]
        left, right = sorted(eyes, key=lambda s: s.center().X)
        assert pytest.approx(right.center().Z, abs=TOLERANCE) == left.center().Z
        for eye in eyes:
            assert (
                pytest.approx(
                    2 * c.line_width,
                    abs=TOLERANCE,
                )
                == eye.bounding_box().size.X
            )
            assert (
                pytest.approx(
                    2 * c.line_width,
                    abs=TOLERANCE,
                )
                == eye.bounding_box().size.Z
            )
        middle = (left.center().X + right.center().X) / 2
        assert middle == pytest.approx(Compound(solids).bounding_box().center().X, abs=0.01)
