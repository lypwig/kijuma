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
    back_gap,
    booklet,
    center_x,
    center_z,
    fold_height,
    leaf,
    leaf_height,
    mouth_radius,
    notch_radius,
    rivet_position,
    spine_width,
    stack_thickness,
    tab_pitch,
)
from kijuma.booklet import (
    width as booklet_width,
)

TOLERANCE = 0.01  # mm
EYE_MIN_HEIGHT = 0.4  # mm, hauteur minimale de l'œil d'un smiley
PAGE_FACES = ("avant", "arrière")  # un feuillet a deux faces, et un arc par face
FLAT = 0.99  # composante minimale de la normale d'une face parallèle au plan XZ
VOLUME_TOLERANCE = 0.05  # mm³, bruit de calcul d'un cylindre confondu avec son trou


def cover_group() -> Shape:
    """Retourne le groupe de la couverture : son carton."""
    return next(p for p in booklet().children if p.label == c.booklet.cover.group_label)


@pytest.fixture(scope="module")
def cover() -> Shape:
    """Retourne la couverture du livret."""
    return next(p for p in cover_group().children if p.label == c.materials.cardboard.label)


@pytest.fixture(scope="module")
def pages() -> list[Shape]:
    """Retourne les pages du livret, de l'arrière à l'avant."""
    return [group.children[0].moved(group.location) for group in page_groups()]


def page_groups() -> list[Shape]:
    """Retourne les groupes des pages : chacune avec son smiley."""
    group = next(p for p in booklet().children if p.label == c.booklet.pages.group_label)
    return list(group.children)


@pytest.fixture(scope="module")
def engraving() -> Shape:
    """Retourne les smileys gravés sur les pages, réunis."""
    return Compound([g.children[1].moved(g.location) for g in page_groups()])


@pytest.fixture(scope="module")
def pin() -> Shape:
    """Retourne le rivet du livret."""
    return next(p for p in booklet().children if p.label == c.materials.rivets.label)


def fold_top() -> float:
    """Retourne la hauteur de la couverture ou d'une page, au-dessus du pli."""
    return fold_height() - center_z() + c.booklet.general.height / 2


def volume(part: Shape) -> float:
    """Retourne le volume de la matière d'une pièce."""
    return sum(s.volume for s in part.solids())


def tabs_top() -> float:
    """Retourne la hauteur du haut du 1er onglet, sur le bord gauche du livret."""
    return center_z() + c.booklet.general.height / 2 - c.booklet.tabs.position


def tab_z(rank: int) -> float:
    """Retourne la hauteur du milieu de l'onglet n° `rank`, sur le bord gauche du livret."""
    return tabs_top() - (rank + 0.5) * tab_pitch()


def swing_sliver(reach: float) -> float:
    """
    Retourne l'aire du bas gauche d'une page, coupé sous l'arc du rivet, sur `reach`.

    L'arc, de rayon `swing` centré sur le rivet, touche le bas de la page sous le rivet : on
    mesure ce qui est entre eux, jusqu'à `reach` de là, le long du bas de la page.
    """
    swing = rivet_position()[1] - fold_height()
    return reach * swing - (
        reach / 2 * sqrt(swing**2 - reach**2) + swing**2 / 2 * asin(reach / swing)
    )


def foot_corner_area(reach: float) -> float:
    """Retourne l'aire que retire à une page le congé du coin du bord et de l'arc du bas."""
    swing = rivet_position()[1] - fold_height()
    angle = pi / 2 + asin(reach / swing)  # l'angle est obtus
    return c.construction.fillet.light**2 * (1 / tan(angle / 2) - (pi - angle) / 2)


def rivet_disc_area() -> float:
    """
    Retourne l'aire du disque du rivet qu'épargne la coupe au-dessus d'un onglet.

    La coupe, sur la profondeur des onglets depuis le bord gauche, monte jusqu'au niveau du
    rivet, où finit l'arrondi du coin. Elle n'entame pas le disque de rayon `rivet_inset`
    autour du rivet.
    """
    inset = c.booklet.general.rivet_inset
    reach = c.booklet.tabs.height
    cut = Pos(-inset, 0) * Rectangle(
        reach,
        2 * inset,
        align=(Align.MIN, Align.MAX),
    )
    return (Circle(inset) & cut).area


def corners(radius: float) -> float:
    """Retourne l'aire que retire un arrondi de ce rayon à un angle droit."""
    return (1 - pi / 4) * radius**2


def test_booklet_has_a_single_cover_around_the_pages(
    cover: Shape,
    pages: list[Shape],
) -> None:
    """Le livret a une couverture en carton d'un seul morceau, et une page par cadran."""
    assert len(cover.solids()) == 1
    assert len(pages) == len(c.materials.colored_paper.labels)
    thicknesses = [p.bounding_box().size.Y for p in pages]
    assert thicknesses == pytest.approx(
        [u.PAPER_THICKNESS] * len(c.materials.colored_paper.labels),
        abs=TOLERANCE,
    )
    assert pytest.approx(stack_thickness(), abs=TOLERANCE) == cover.bounding_box().size.Y


def test_pages_are_squarish_with_rounded_corners(pages: list[Shape]) -> None:
    """Les pages sont à coins ronds, de la `size` du livret, et reposent sur le pli."""
    height = c.booklet.general.height - fold_top()
    hole = pi * (c.materials.rivets.diam / 2) ** 2
    light = c.construction.fillet.light
    # Les coins haut droit et bas droit sont arrondis, et le haut gauche autour du rivet.
    # Les autres coins de l'onglet se compensent, convexes comme concaves
    area = booklet_width() * height - hole - 2 * corners(c.construction.fillet.large)
    area -= corners(c.booklet.general.rivet_inset)
    # Sur la longueur des onglets, il ne reste que l'onglet sur leur profondeur
    area -= (
        (len(c.materials.colored_paper.labels) - 1) * tab_pitch() * c.booklet.tabs.height
    )
    for slot, page in enumerate(pages):
        box = page.bounding_box()
        assert pytest.approx(booklet_width(), abs=TOLERANCE) == box.size.X
        assert pytest.approx(height, abs=TOLERANCE) == box.size.Z
        # Le bas gauche est coupé sous l'arc du rivet, à `reach` du rivet. Il est déjà
        # coupé, sur la profondeur des onglets, sauf pour la dernière page : son onglet est
        # en bas, le long de l'arc
        reach = c.booklet.general.rivet_inset
        if slot != len(pages) - 1:
            reach -= c.booklet.tabs.height
        expected = area - swing_sliver(reach) - foot_corner_area(reach)
        # Au-dessus de son onglet, la coupe épargne le disque du rivet, sauf pour la 1ère
        if slot:
            expected += rivet_disc_area()
            # La coupe monte de la hauteur du haut de l'onglet à celle du rivet
            rise = c.booklet.tabs.position - c.booklet.general.rivet_inset
            expected -= rise * c.booklet.tabs.height
        # Les coins concaves de la base de l'onglet, large et non plus léger, ajoutent de la
        # matière : un coin de chaque côté, sauf au-dessus du 1er onglet et sous le dernier
        bases = (slot > 0) + (slot < len(pages) - 1)
        expected += bases * (corners(c.construction.fillet.large) - corners(light))
        assert volume(page) / box.size.Y == pytest.approx(expected, abs=1), f"page {slot}"


def test_pages_turn_without_touching_the_cover(cover: Shape, pages: list[Shape]) -> None:
    """Une page qui pivote autour du rivet, sur toute sa course, épargne la couverture."""
    x, z = rivet_position()
    axis = Axis((x, 0, z), (0, 1, 0))
    steps = 9
    for page in (pages[0], pages[-1]):
        for step in range(steps + 1):
            angle = -c.viewer.animation.booklet_pages_travel_angle * step / steps
            turned = page.rotate(axis, angle)
            assert volume(turned & cover) < VOLUME_TOLERANCE, f"{page.label} à {angle}°"


def test_cover_is_two_flaps_joined_by_a_fold(cover: Shape) -> None:
    """La couverture est de la hauteur `size` et de la largeur du livret, pli en tube."""
    box = cover.bounding_box()
    assert pytest.approx(booklet_width(), abs=TOLERANCE) == box.size.X
    assert pytest.approx(c.booklet.general.height, abs=TOLERANCE) == box.size.Z
    hole = pi * (c.materials.rivets.diam / 2) ** 2
    # Les deux côtés ont les coins haut gauche et droit arrondis, et leur bas se prolonge
    # par le pli. Chacun a une encoche en demi-cercle par onglet
    notch = pi * notch_radius() ** 2 / 2
    back = booklet_width() * (c.booklet.general.height - fold_top()) - hole
    back -= corners(c.construction.fillet.large) + corners(c.booklet.general.rivet_inset)
    # Les entrées des encoches sont arrondies, 2 par encoche
    flap = back - len(c.materials.colored_paper.labels) * (
        notch + 2 * corners(mouth_radius())
    )
    reach = c.construction.bend.radius + c.materials.cardboard.thickness
    bends = pi / 2 * (reach**2 - c.construction.bend.radius**2)  # 2 quarts de tube
    fold = (bends + spine_width() * c.materials.cardboard.thickness) * booklet_width()
    expected = c.materials.cardboard.thickness * 2 * flap + fold
    # Les arrondis des encoches sont comptés par leur aire : écart de l'ordre de 1e-4
    assert volume(cover) == pytest.approx(expected, rel=1e-3)


def test_fold_is_at_the_bottom_of_the_booklet(cover: Shape) -> None:
    """Le pli est au bas de la couverture, sous les pages, qu'il relie aux deux côtés."""
    box, middle = cover.bounding_box(), cover.bounding_box().center().Y
    x = box.center().X
    # Sous les pages, la matière est continue d'un côté à l'autre
    assert inside(cover, x, middle, box.min.Z + c.materials.cardboard.thickness / 2)
    # Au-dessus du pli, les deux côtés sont séparés par les pages
    assert not inside(cover, x, middle, fold_height() + 1)
    for flap in (
        box.max.Y - c.materials.cardboard.thickness / 2,
        box.min.Y + c.materials.cardboard.thickness / 2,
    ):
        assert inside(cover, x, flap, fold_height() + 1)


def test_fold_is_bent_like_the_base(cover: Shape) -> None:
    """Les plis ont le rayon de courbure du présentoir, et la tranche est plane."""
    arcs = [
        e
        for e in cover.edges()
        if e.geom_type == GeomType.CIRCLE
        and e.radius == pytest.approx(c.construction.bend.radius, abs=TOLERANCE)
    ]
    assert len(arcs) == 4  # noqa: PLR2004 - 2 plis, vus de chaque bout de la couverture
    assert {round(a.arc_center.Z, 3) for a in arcs} == {round(fold_height(), 3)}
    assert spine_width() > 0
    box = cover.bounding_box()
    # Les encoches ont aussi des faces tournées vers le bas : on garde celle du bas
    spine = [
        f
        for f in cover.faces()
        if f.normal_at().Z < -FLAT and f.center().Z < box.min.Z + TOLERANCE
    ]
    assert len(spine) == 1
    assert spine[0].area == pytest.approx(
        spine_width() * booklet_width(),
        abs=TOLERANCE,
    )
    assert pytest.approx(box.min.Z, abs=TOLERANCE) == spine[0].center().Z


def inside(part: Shape, x: float, y: float, z: float) -> bool:
    """Retourne si la matière de la pièce contient le point (x, y, z)."""
    return part.solids()[0].is_inside(Vector(x, y, z))


def test_flaps_are_notched_on_the_left_to_show_the_pages(
    cover: Shape,
    pages: list[Shape],
) -> None:
    """Les deux côtés de la couverture ont une encoche à gauche devant chaque onglet."""
    box = cover.bounding_box()
    x = box.min.X + notch_radius() / 2
    flaps = (
        box.max.Y - c.materials.cardboard.thickness / 2,
        box.min.Y + c.materials.cardboard.thickness / 2,
    )
    for rank in range(len(c.materials.colored_paper.labels)):
        for y in flaps:
            assert not inside(cover, x, y, tab_z(rank)), f"encoche {rank}"
            # Plus profond que l'encoche, la couverture est entière
            assert inside(cover, box.min.X + notch_radius() + 1, y, tab_z(rank))
            # Entre deux encoches, le carton est entier à peine plus loin que le bord
            assert inside(cover, box.min.X + 1, y, tab_z(rank) + tab_pitch() / 2)
        # Les pages se voient par l'encoche : seul l'onglet de la page du rang y arrive
        seen = [p for p in pages if inside(p, x, p.bounding_box().center().Y, tab_z(rank))]
        assert len(seen) == 1
    # Au-dessus du 1er onglet, et au bout du dernier, le bord gauche est entier
    for y in flaps:
        assert inside(cover, x, y, tabs_top() + 1)
        assert inside(cover, x, y, fold_height() + 0.1)


def test_notches_are_only_arcs_down_to_the_fold(cover: Shape) -> None:
    """Entre les encoches, et jusqu'au pli, il ne reste aucune ligne droite sur le bord."""
    box = cover.bounding_box()
    edge_lines = [
        e
        for e in cover.edges()
        if e.geom_type == GeomType.LINE
        and abs(e.tangent_at(0.5).Z) > 0.5  # noqa: PLR2004 - plutôt vertical que horizontal
        and e.center().X < box.min.X + 1
        and fold_height() < e.center().Z < tabs_top()
    ]
    assert not edge_lines
    # Chaque entrée d'encoche a son arrondi, sur chaque face des deux côtés
    mouths = [
        e
        for e in cover.edges()
        if e.geom_type == GeomType.CIRCLE
        and e.radius == pytest.approx(mouth_radius(), abs=TOLERANCE)
        and e.center().X < box.min.X + 1
        and fold_height() < e.center().Z
    ]
    # 2 côtés, 2 faces : un arc entre deux encoches (ses deux arrondis se touchent), et un
    # à chaque bout, sous le 1er onglet et au pli
    assert len(mouths) == 4 * (len(c.materials.colored_paper.labels) + 1)


def test_pages_have_tabs_spread_over_the_left_edge(
    pages: list[Shape],
    cover: Shape,
) -> None:
    """Chaque page a un onglet sur le bord gauche, à égale hauteur : toutes se voient."""
    x = cover.bounding_box().min.X + c.booklet.tabs.height / 2
    for rank, page in enumerate(pages):
        y = page.bounding_box().center().Y
        for slot in range(len(pages)):
            assert inside(page, x, y, tab_z(slot)) == (slot == rank), (
                f"{page.label} / {slot}"
            )
        # Au-dessus du 1er onglet, la page est entière, et sa hauteur d'onglet est celle de
        # la répartition
        assert inside(page, x, y, tabs_top() + 1)
        assert inside(page, x, y, tab_z(rank) + tab_pitch() / 2 - 1)
        if rank:
            assert not inside(page, x, y, tab_z(rank) + tab_pitch() / 2 + 1)


def test_pages_fill_the_cover(
    cover: Shape,
    pages: list[Shape],
) -> None:
    """Les pages se touchent et touchent les deux côtés de la couverture, sans jeu."""
    boxes = [p.bounding_box() for p in pages]
    for behind, front in pairwise(boxes):
        assert pytest.approx(behind.min.Y, abs=TOLERANCE) == front.max.Y
    outer = cover.bounding_box()
    assert pytest.approx(u.base_back, abs=TOLERANCE) == outer.max.Y  # dos du présentoir
    thickness = c.materials.cardboard.thickness
    assert pytest.approx(outer.max.Y - thickness, abs=TOLERANCE) == boxes[0].max.Y
    assert pytest.approx(outer.min.Y + thickness, abs=TOLERANCE) == boxes[-1].min.Y
    assert pytest.approx(stack_thickness(), abs=TOLERANCE) == outer.size.Y


def test_rivet_length_leaves_a_gap_behind_the_cover(cover: Shape, pin: Shape) -> None:
    """La tête arrière du rivet est à `back_gap` du dos de la couverture."""
    head = c.materials.rivets.head_thickness
    assert pin.bounding_box().max.Y - head == pytest.approx(
        cover.bounding_box().max.Y + back_gap(),
        abs=TOLERANCE,
    )
    assert back_gap() == pytest.approx(c.booklet.general.rivet_length - stack_thickness())


def test_too_short_rivet_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un rivet plus court que la couverture et les pages est refusé."""
    monkeypatch.setattr(c.booklet.general, "rivet_length", 1)
    with pytest.raises(ValueError, match="rivet_length"):
        back_gap()


def test_booklet_is_beside_the_base_and_aligned_with_it(cover: Shape) -> None:
    """Le livret est à droite du présentoir, son bas et son dos alignés sur les siens."""
    box = cover.bounding_box()
    assert (
        pytest.approx(u.base_right + c.assembly.positions.x_gap, abs=TOLERANCE) == box.min.X
    )
    assert pytest.approx(-u.base_half_width, abs=TOLERANCE) == box.min.Z
    assert pytest.approx(u.base_back, abs=TOLERANCE) == box.max.Y


def test_rivet_is_in_the_top_left_corner(pin: Shape) -> None:
    """Le rivet est en haut à gauche, à `rivet_inset` des bords du feuillet."""
    center = pin.bounding_box().center()
    left = center_x() - booklet_width() / 2
    assert pytest.approx(left + c.booklet.general.rivet_inset, abs=TOLERANCE) == center.X
    bottom = center_z() - c.booklet.general.height / 2
    assert (
        pytest.approx(
            bottom + c.booklet.general.height - c.booklet.general.rivet_inset,
            abs=TOLERANCE,
        )
        == center.Z
    )
    assert rivet_position() == pytest.approx((center.X, center.Z), abs=TOLERANCE)


def test_rivet_front_head_rests_against_the_cover(cover: Shape, pin: Shape) -> None:
    """La tête avant du rivet est contre la face extérieure de la couverture avant."""
    head = c.materials.rivets.head_thickness
    box, stack = pin.bounding_box(), cover.bounding_box()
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
    """Le livret est à `x_gap` du présentoir, pièce la plus large du profil."""
    children = {p.label: p for p in assembly().children}
    # La distance se mesure au carton : le texte du pied est dessiné sur sa face intérieure
    profile = {p.label: p for p in children[c.merit_profile.general.group_label].children}
    gap = children[c.booklet.general.group_label].distance_to(
        profile[c.merit_profile.display_stand.group_label].children[0],
    )
    assert gap == pytest.approx(c.assembly.positions.x_gap, abs=TOLERANCE)


def box_faces(part: Shape) -> list[Face]:
    """Retourne les faces d'une pièce tournées vers l'arrière (+Y)."""
    return [f for f in part.faces() if f.normal_at().Y > FLAT]


def test_base_edges_match_the_derived_values() -> None:
    """Le bord droit, le bas et le dos du présentoir suivent les valeurs de `utils`."""
    box = base().bounding_box()
    assert pytest.approx(u.base_right, abs=TOLERANCE) == box.max.X
    assert pytest.approx(-u.base_half_width, abs=TOLERANCE) == box.min.Z
    # Le dos est celui du panneau arrière, seule face tournée vers l'arrière aussi grande
    # (le pied dépasse derrière, plus petit)
    panel = [
        f
        for f in box_faces(base())
        if f.area > 0.7 * c.merit_profile.display_stand.width**2
    ]
    assert max(f.center().Y for f in panel) == pytest.approx(u.base_back, abs=TOLERANCE)


def test_assembly_groups_the_merit_profile_the_booklet_and_the_accessories() -> None:
    """Le profil de mérite, le livret et les accessoires sont des groupes de même niveau."""
    root = assembly()
    assert root.label == c.assembly.general.group_label
    assert [p.label for p in root.children] == [
        c.merit_profile.general.group_label,
        c.booklet.general.group_label,
        c.accessories.general.group_label,
    ]
    profile = next(
        p for p in root.children if p.label == c.merit_profile.general.group_label
    )
    labels = [p.label for p in profile.children]
    assert c.merit_profile.display_stand.group_label in labels
    assert c.merit_profile.dials.group_label in labels
    assert c.booklet.general.group_label not in labels
    # Le carton, la gravure et les fentes du présentoir sont dans leur propre groupe
    assert c.materials.cardboard.label not in labels
    assert c.assembly.engraving.label not in labels
    assert c.assembly.cut.label not in labels
    stand = next(
        p for p in profile.children if p.label == c.merit_profile.display_stand.group_label
    )
    assert [p.label for p in stand.children] == [
        c.materials.cardboard.label,
        c.assembly.engraving.label,
        c.assembly.cut.label,
    ]


def rgba(part: Shape) -> tuple[float, ...]:
    """Retourne la couleur d'une pièce, qui doit en avoir une."""
    assert part.color is not None
    return tuple(part.color)


def test_cover_is_cardboard_colored_and_pages_have_the_dial_colors(
    cover: Shape,
    pages: list[Shape],
) -> None:
    """La couverture a la couleur du présentoir, et les pages celles des cadrans."""
    assert rgba(cover) == tuple(u.rgb(c.materials.cardboard.color))
    assert [rgba(p) for p in pages] == [
        tuple(u.rgb(color)) for color in c.materials.colored_paper.colors
    ]


def test_pages_are_in_their_own_group() -> None:
    """Le livret a le groupe de la couverture, celui des pages et le rivet."""
    children = booklet().children
    assert [p.label for p in children] == [
        c.booklet.cover.group_label,
        c.booklet.pages.group_label,
        c.materials.rivets.label,
    ]
    assert [p.label for p in children[0].children] == [c.materials.cardboard.label]
    assert len(children[1].children) == len(c.materials.colored_paper.labels)
    # Chaque page est un groupe : son papier, puis son smiley
    for group in children[1].children:
        assert [p.label for p in group.children] == [
            c.materials.paper.label,
            c.assembly.engraving.label,
        ]


def test_page_groups_are_named_like_the_dials_and_the_paper_is_not(
    pages: list[Shape],
) -> None:
    """Chaque groupe porte le label du cadran de même rang, sa feuille celui du papier."""
    assert [g.label for g in page_groups()] == list(c.materials.colored_paper.labels)
    assert {p.label for p in pages} == {c.materials.paper.label}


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
    """Le coin haut gauche est un arc de rayon `rivet_inset` centré sur le rivet."""
    center = pin.bounding_box().center()
    for part, faces in [(cover, 4), *((page, 2) for page in pages)]:
        arcs = [
            e
            for e in part.edges()
            if e.geom_type == GeomType.CIRCLE
            and e.radius == pytest.approx(c.booklet.general.rivet_inset, abs=TOLERANCE)
        ]
        # Un arc par face de feuillet : au-dessus de son onglet, la coupe de la page épargne
        # le disque du rivet, dont l'arc prolonge l'arrondi du coin sans ressaut
        assert len(arcs) == faces
        for arc in arcs:
            assert pytest.approx(center.X, abs=TOLERANCE) == arc.arc_center.X
            assert pytest.approx(center.Z, abs=TOLERANCE) == arc.arc_center.Z


def smiley_wires(engraving: Shape, rank: int) -> list[Wire]:
    """Retourne les 3 lignes (2 yeux, la bouche) du smiley n° `rank`, à côté de l'onglet."""
    half = tab_pitch() / 2
    return [w for w in engraving.wires() if abs(w.center().Z - tab_z(rank)) < half]


def test_smileys_are_engraved_on_the_front_of_their_page() -> None:
    """Chaque smiley est gravé sur la face avant de sa page, contre elle."""
    for group in page_groups():
        page, mark = (child.moved(group.location) for child in group.children)
        assert (
            pytest.approx(page.bounding_box().min.Y, abs=TOLERANCE)
            == mark.bounding_box().max.Y
        )
        assert pytest.approx(0, abs=TOLERANCE) == mark.bounding_box().size.Y
        assert len(mark.wires()) == 3  # noqa: PLR2004 - 2 yeux, 1 bouche


def test_each_smiley_is_on_the_tab_seen_through_its_notch(engraving: Shape) -> None:
    """Chaque smiley est sur son onglet, à `smiley_gap` du bord, dans l'encoche."""
    left = center_x() - booklet_width() / 2
    for rank in range(len(c.materials.colored_paper.labels)):
        wires = smiley_wires(engraving, rank)
        assert len(wires) == 3  # noqa: PLR2004 - 2 yeux, 1 bouche
        box = Compound(wires).bounding_box()
        assert left + c.booklet.pages.smiley_gap - TOLERANCE <= box.min.X
        assert (
            pytest.approx(tab_z(rank), abs=c.booklet.pages.smiley_size / 2)
            == box.center().Z
        )
        # Tout le smiley est dans le demi-cercle de l'encoche, où l'onglet se voit
        for wire in wires:
            for vertex in wire.vertices():
                reach = sqrt((vertex.X - left) ** 2 + (vertex.Z - tab_z(rank)) ** 2)
                assert reach <= notch_radius() + TOLERANCE


def test_smiley_moods_go_from_big_smile_to_big_frown(engraving: Shape) -> None:
    """La bouche passe du grand sourire à la grande moue, en étant droite au milieu."""
    bends = []
    for rank in range(len(c.materials.colored_paper.labels)):
        mouth = max(smiley_wires(engraving, rank), key=lambda w: w.bounding_box().size.X)
        # Le milieu d'un sourire est plus bas que les bouts, donc sa masse aussi
        bends.append(mouth.bounding_box().center().Z - mouth.center().Z)
    assert bends == sorted(bends, reverse=True)
    assert bends[0] > 0 > bends[-1]
    assert bends[0] == pytest.approx(-bends[-1], abs=TOLERANCE)
    assert abs(bends[len(bends) // 2]) < TOLERANCE


def test_smiley_mouths_are_aligned_in_a_column(engraving: Shape) -> None:
    """Les bouches sont centrées sur la même abscisse, quelle que soit leur courbure."""
    abscissas = []
    for rank in range(len(c.materials.colored_paper.labels)):
        mouth = max(smiley_wires(engraving, rank), key=lambda w: w.bounding_box().size.X)
        abscissas.append(mouth.bounding_box().center().X)
    assert abscissas == pytest.approx([abscissas[0]] * len(abscissas), abs=TOLERANCE)


def test_smiley_eyes_are_vertical_lines_and_symmetric(engraving: Shape) -> None:
    """Les deux yeux sont de petits traits verticaux, à la même hauteur, symétriques."""
    for rank in range(len(c.materials.colored_paper.labels)):
        wires = smiley_wires(engraving, rank)
        eyes = sorted(wires, key=lambda w: w.length)[:2]
        left, right = sorted(eyes, key=lambda w: w.center().X)
        assert pytest.approx(right.center().Z, abs=TOLERANCE) == left.center().Z
        for eye in eyes:
            box = eye.bounding_box()
            assert pytest.approx(0, abs=TOLERANCE) == box.size.X
            assert EYE_MIN_HEIGHT < box.size.Z
        middle = (left.center().X + right.center().X) / 2
        assert middle == pytest.approx(Compound(wires).bounding_box().center().X, abs=0.01)


def test_page_groups_are_placed_on_the_rivet_axis() -> None:
    """Le groupe d'une page est sur l'axe du rivet : l'animation tourne autour de lui."""
    x, z = rivet_position()
    for group in page_groups():
        # Le groupe est placé sur l'axe du rivet, parallèle à Y
        assert pytest.approx(x, abs=TOLERANCE) == group.location.position.X
        assert pytest.approx(z, abs=TOLERANCE) == group.location.position.Z
        # Dans son repère, le trou du rivet de la page est sur l'origine
        page = group.children[0]
        holes = [
            e
            for e in page.edges()
            if e.geom_type == GeomType.CIRCLE
            and pytest.approx(pi * c.materials.rivets.diam, abs=TOLERANCE) == e.length
        ]
        assert holes
        for hole in holes:
            assert pytest.approx(0, abs=TOLERANCE) == hole.arc_center.X
            assert pytest.approx(0, abs=TOLERANCE) == hole.arc_center.Z


def test_unfolded_leaf_sticks_out_above_the_booklet(pages: list[Shape]) -> None:
    """Déplié à 90°, un feuillet dépasse du haut du livret : large de sa hauteur."""
    x, z = rivet_position()
    axis = Axis((x, 0, z), (0, 1, 0))
    top = center_z() + c.booklet.general.height / 2
    for page in (pages[0], pages[-1]):
        turned = page.rotate(axis, -c.viewer.animation.booklet_pages_travel_angle)
        above = turned & Pos(0, 0, top + 50) * Box(1000, 1000, 100)
        box = above.bounding_box()
        # La partie visible est haute de la largeur du livret, moins deux retraits du
        # rivet, et large de la hauteur du feuillet
        assert (
            pytest.approx(
                booklet_width() - 2 * c.booklet.general.rivet_inset,
            )
            == box.size.Z
        )
        assert pytest.approx(leaf_height(), abs=TOLERANCE) == box.size.X


def is_hole(edge: Edge) -> bool:
    """Indique si l'arête est le bord du trou du rivet."""
    return edge.geom_type == GeomType.CIRCLE and edge.radius == pytest.approx(
        c.materials.rivets.diam / 2,
        abs=TOLERANCE,
    )


def test_page_has_no_step_where_the_cut_meets_the_rivet_arc() -> None:
    """Au-dessus de l'onglet, le bord de la page suit l'arc du rivet, sans excroissance."""
    inset = c.booklet.general.rivet_inset
    rivet_x, rivet_z = rivet_position()
    rise = (
        c.booklet.tabs.position - inset
    )  # entre le niveau du rivet et le haut de la coupe
    for slot in range(1, len(c.materials.colored_paper.labels)):
        page = leaf(0, u.PAPER_THICKNESS, slot=slot)
        for edge in (e for e in page.edges() if not is_hole(e)):
            for i in range(11):
                point = edge @ (i / 10)
                if rivet_x > point.X and rivet_z - rise < point.Z < rivet_z:
                    gap = hypot(point.X - rivet_x, point.Z - rivet_z)
                    assert gap == pytest.approx(inset, abs=TOLERANCE)


def large_fillets_near(page: Shape, x: float, z: float) -> list[Edge]:
    """Retourne les arcs de congé large du feuillet, près du point (x, z)."""
    reach = c.construction.fillet.large
    return [
        e
        for e in page.edges()
        if e.geom_type == GeomType.CIRCLE
        and e.radius == pytest.approx(c.construction.fillet.large, abs=TOLERANCE)
        and abs((e @ 0.5).X - x) < reach
        and abs((e @ 0.5).Z - z) < reach
    ]


def test_rivet_arc_meets_the_cut_with_a_large_fillet() -> None:
    """Le coin où l'arc du rivet rejoint le bord de la coupe a un congé large."""
    rivet_x, rivet_z = rivet_position()
    tabs_end = c.booklet.tabs.height - c.booklet.general.rivet_inset
    corner_z = rivet_z - sqrt(c.booklet.general.rivet_inset**2 - tabs_end**2)
    for slot in range(1, len(c.materials.colored_paper.labels)):
        page = leaf(0, u.PAPER_THICKNESS, slot=slot)
        fillets = large_fillets_near(page, rivet_x + tabs_end, corner_z)
        assert len(fillets) == len(PAGE_FACES)


def test_tab_base_has_large_fillets_on_each_side() -> None:
    """La base de l'onglet a un congé large où elle rejoint le bord de la coupe."""
    rivet_x, rivet_z = rivet_position()
    tabs_end = c.booklet.tabs.height - c.booklet.general.rivet_inset
    top = rivet_z + c.booklet.general.rivet_inset - c.booklet.tabs.position
    last = len(c.materials.colored_paper.labels) - 1
    for slot in range(last + 1):
        page = leaf(0, u.PAPER_THICKNESS, slot=slot)
        # L'onglet du haut n'a pas de bord au-dessus, celui du bas n'en a pas dessous
        ranks = [slot] * bool(slot) + [slot + 1] * (slot != last)
        for rank in ranks:
            fillets = large_fillets_near(
                page,
                rivet_x + tabs_end,
                top - rank * tab_pitch(),
            )
            assert len(fillets) == len(PAGE_FACES), (slot, rank)
