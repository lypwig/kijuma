"""Vérifie la forme du présentoir : jambe, rabat, tenons et dents."""

from datetime import date
from math import acos, asin, atan2, cos, degrees, hypot, pi, radians, sin, sqrt, tan

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.base import (
    base,
    edge_engraving,
    edge_text,
    strips,
    view_radii,
    window_bottom,
    wrap_chamfer,
    wrap_lines,
    wrap_slits,
    wrap_tab_edge,
    wrap_tab_hinge,
    wrap_tab_out,
    wrap_wall_length,
)

TOLERANCE = 0.01  # mm ou degrés
FLAT_NORMAL = 0.99  # composante minimale de la normale d'une face orientée selon X


@pytest.fixture(scope="module")
def body() -> Solid:
    """Retourne le corps du présentoir, construit une fois avec la configuration."""
    return max(base().solids(), key=lambda s: s.volume)


@pytest.fixture(scope="module")
def outline() -> list[Edge]:
    """Retourne les arêtes de la face extérieure de la jambe, pliée à 90°."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(c, "base_support_angle", 90)
        body = max(base().solids(), key=lambda s: s.volume)
    outer_x = -(c.base_size / 2 + c.cardboard_thickness / 2)  # au-delà du panneau arrière
    faces = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and f.normal_at().X < -FLAT_NORMAL
        and outer_x > f.center().X
    ]
    assert len(faces) == 1, "face extérieure de la jambe introuvable"
    return list(faces[0].edges())


@pytest.fixture(scope="module")
def open_wrap() -> Solid:
    """Retourne le corps du présentoir, avec le rabat de la tranche déplié à plat (0°)."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(c, "base_wrap_angle", 0)
        return max(base().solids(), key=lambda s: s.volume)


def direction(edge: Edge) -> tuple[float, float]:
    """Retourne la direction (y, z) d'une arête droite, orientée vers l'arrière."""
    delta = edge.end_point() - edge.start_point()
    sign = 1 if delta.Y > 0 else -1
    return sign * delta.Y / edge.length, sign * delta.Z / edge.length


def lines(outline: list[Edge]) -> tuple[Edge, Edge, Edge, Edge]:
    """Retourne les côtés droits : panneau, bas, haut, bout."""
    straight = [e for e in outline if e.geom_type == GeomType.LINE]
    near = min(straight, key=lambda e: abs(direction(e)[0]))
    others = [e for e in straight if e is not near]
    end = min(others, key=lambda e: e.length)
    sides = sorted((e for e in others if e is not end), key=lambda e: e.center().Z)
    return near, sides[0], sides[1], end


def test_support_has_two_rounded_corners(outline: list[Edge]) -> None:
    """Seuls les deux coins du bout sont arrondis, avec le rayon des angles."""
    arcs = [e for e in outline if e.geom_type == GeomType.CIRCLE]
    assert len(arcs) == 2  # noqa: PLR2004
    for arc in arcs:
        assert arc.radius == pytest.approx(c.fillet, abs=TOLERANCE)


def test_support_panel_side_is_vertical(outline: list[Edge]) -> None:
    """Le côté du panneau est vertical, et plus long que la largeur de la jambe."""
    near = lines(outline)[0]
    assert direction(near)[0] == pytest.approx(0, abs=TOLERANCE)
    width = c.base_support_height / cos(radians(c.base_support_tilt))
    assert near.length == pytest.approx(width, abs=TOLERANCE)


def test_support_width(outline: list[Edge]) -> None:
    """Le bout mesure la largeur voulue, moins les deux arrondis."""
    end = lines(outline)[3]
    expected = c.base_support_height - 2 * c.fillet
    assert end.length == pytest.approx(expected, abs=TOLERANCE)


def test_support_bottom_rises_by_tilt(outline: list[Edge]) -> None:
    """Le bas et le haut de la jambe montent vers l'arrière selon l'inclinaison."""
    _, bottom, top, _ = lines(outline)
    for edge in (bottom, top):
        dy, dz = direction(edge)
        assert degrees(atan2(dz, dy)) == pytest.approx(c.base_support_tilt, abs=TOLERANCE)


def test_support_end_is_square(outline: list[Edge]) -> None:
    """Le bout est à angle droit avec le bas et le haut."""
    _, bottom, _, end = lines(outline)
    (by, bz), (ey, ez) = direction(bottom), direction(end)
    assert by * ey + bz * ez == pytest.approx(0, abs=TOLERANCE)


def test_support_length(outline: list[Edge]) -> None:
    """Le bas de la jambe s'étend de la longueur voulue derrière le panneau arrière."""
    near, bottom, _, _ = lines(outline)
    back = u.base_back + c.bend_radius  # fin du pli
    # L'arrondi retire `fillet` de chaque côté du coin vif (angle droit)
    reach = (bottom.length + c.fillet) * cos(radians(c.base_support_tilt))
    assert near.center().Y + reach == pytest.approx(
        back + c.base_support_length,
        abs=TOLERANCE,
    )


def wrap_outer_y() -> float:
    """Retourne l'ordonnée de la face avant du rabat, replié devant le panneau avant."""
    # Le rabat est contre la face avant du panneau avant, à un jeu symbolique près
    return -(u.wrap_offset + c.cardboard_thickness)


def test_wrap_is_folded_over_front_face(body: Solid) -> None:
    """Le rabat contourne la tranche et recouvre le panneau avant, du bas à mi-hauteur."""
    wraps = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and f.normal_at().Y < -FLAT_NORMAL
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == f.center().Y
    ]
    assert len(wraps) == 1, "face extérieure du rabat introuvable"
    box = wraps[0].bounding_box()
    half, disc = c.base_size / 2, c.dial_disc_diam / 2
    # Replié, le rabat part de la tranche et va vers la gauche. Le disque déborde au-delà
    # de son bord haut, et le disque ou le tenon, le long de la découpe à 45°, au-delà
    # de son bout.
    tab = min(x for x, _ in wrap_tab_hinge())
    tip = half - c.base_wrap_length
    assert pytest.approx(min(tip, -disc, tab), abs=TOLERANCE) == box.min.X
    assert pytest.approx(-half, abs=TOLERANCE) == box.min.Z
    assert pytest.approx(disc, abs=TOLERANCE) == box.max.Z
    # La tranche contourne le bord, avec le même rayon de pli que les autres plis
    edge = body.bounding_box().max.X
    expected = half + c.bend_radius + c.cardboard_thickness
    assert pytest.approx(expected, abs=TOLERANCE) == edge
    walls = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and f.normal_at().X > FLAT_NORMAL
        and pytest.approx(expected, abs=TOLERANCE) == f.center().X
    ]
    assert len(walls) == 1, "face extérieure de la tranche introuvable"
    wall = walls[0].bounding_box()
    assert pytest.approx(wrap_wall_length(), abs=TOLERANCE) == wall.max.Y - wall.min.Y


def test_wrap_has_disc_and_rivet_hole(body: Solid) -> None:
    """Le rabat a le disque des cadrans, et un trou pour la tige du rivet en son centre."""
    circles = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
    ]
    holes = [
        e
        for e in circles
        if c.rivet_diam / 2 == pytest.approx(e.radius)
        and hypot(e.arc_center.X, e.arc_center.Z) < TOLERANCE
    ]
    assert len(holes) == 1
    assert pytest.approx(0, abs=TOLERANCE) == holes[0].arc_center.X
    assert pytest.approx(0, abs=TOLERANCE) == holes[0].arc_center.Z
    assert any(pytest.approx(c.dial_disc_diam / 2) == e.radius for e in circles)


def chamfer_fillet_centers() -> list[tuple[float, float]]:
    """Retourne les centres des arrondis des 2 angles du chanfrein du rabat."""
    (x1, z1), (x2, z2) = wrap_chamfer()
    root = sqrt(0.5)
    # Chaque centre est à `r` du chanfrein à 45° et à `r` du bord qui le rejoint, dans la
    # matière : sur la bissectrice des 2 bords, à `r / sin(angle / 2)` du coin. Les bords
    # sont, à gauche, le bout du rabat, vertical, et à droite, le bord de la découpe.
    corners = [
        ((x1, z1), (root, root), (0, -1)),
        ((x2, z2), (-root, -root), (1, -u.cut_slope)),
    ]
    centers = []
    for (x, z), first, direction in corners:
        norm = hypot(*direction)
        second = direction[0] / norm, direction[1] / norm
        bisector = first[0] + second[0], first[1] + second[1]
        half = acos(first[0] * second[0] + first[1] * second[1]) / 2
        reach = c.fillet / sin(half) / hypot(*bisector)
        centers.append((x + reach * bisector[0], z + reach * bisector[1]))
    return centers


def wrap_arcs(body: Solid) -> list[Edge]:
    """Retourne les arcs d'arrondi, grands ou mini, du rabat, sans le trou du rivet."""
    return [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and any(
            pytest.approx(r, abs=TOLERANCE) == e.radius for r in (c.fillet, c.light_fillet)
        )
        # Le trou du rivet, au centre, peut avoir le même rayon que les angles
        and hypot(e.arc_center.X, e.arc_center.Z) > c.rivet_diam
    ]


def test_wrap_has_six_rounded_corners(body: Solid) -> None:
    """Les coins du tenon, le chanfrein et les 2 côtés du disque, en mini, sont arrondis."""
    centers = sorted((e.arc_center.X, e.arc_center.Z) for e in wrap_arcs(body))
    # Le coin bas est celui du prolongement du tenon, qui descend à la verticale
    low = wrap_tab_hinge()[1][0] + c.fillet, -c.base_size / 2 + c.fillet
    # Le coin rentrant est au bord gauche du rabat, au-dessus du tenon
    left = c.base_size / 2 - c.base_wrap_length
    inner = left - c.fillet, wrap_tab_hinge()[0][1] + c.fillet
    # Les coins rentrants du disque : à `light_fillet` au-dessus des bords de la découpe
    small = c.light_fillet
    gap = degrees(asin(small / (u.disc_radius + small)))
    disc = [
        u.polar_point(u.disc_radius + small, angle)
        for angle in (u.travel_margin + gap, 180 - u.travel_margin - gap)
    ]
    expected = sorted([low, inner, *disc, *chamfer_fillet_centers()])
    assert len(centers) == len(expected)
    for center, target in zip(centers, expected, strict=True):
        assert center == pytest.approx(target, abs=TOLERANCE)


def test_wrap_top_left_corner_is_chamfered_at_45_degrees(body: Solid) -> None:
    """Le coin haut gauche du rabat est coupé à 45°, sur `base_wrap_chamfer` de côté."""
    (x1, z1), (x2, z2) = wrap_chamfer()
    # Le coin du rabat est à (x1, hauteur du bord) : le chanfrein descend de
    # `base_wrap_chamfer` sous lui, puis monte à 45°, sur la droite z - x = z1 - x1,
    # jusqu'au bord de la découpe en V
    assert u.cut_height(x1) - z1 == pytest.approx(c.base_wrap_chamfer)
    assert x2 - x1 == pytest.approx(z2 - z1)
    assert z2 == pytest.approx(u.cut_height(x2))
    slopes = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and all(
            pytest.approx(z1 - x1, abs=TOLERANCE) == p.Z - p.X
            for p in (e.position_at(0), e.position_at(1))
        )
    ]
    assert len(slopes) == 1
    # Les arrondis des 2 bouts raccourcissent la droite de leur longueur de tangente
    # (à gauche, le coin de 135° ; à droite, celui du chanfrein et du bord de la découpe)
    right = 135 - u.travel_margin
    tangent = c.fillet * tan(radians(22.5)) + c.fillet / tan(radians(right) / 2)
    expected = (x2 - x1) * sqrt(2) - tangent
    assert slopes[0].length == pytest.approx(expected, abs=TOLERANCE)
    # Le coin d'origine est coupé : le point juste à l'intérieur n'a plus de matière
    corner = Vector(
        x1 + 1,
        wrap_outer_y() + c.cardboard_thickness / 2,
        u.cut_height(x1) - 1,
    )
    assert not body.is_inside(corner)


def test_wrap_has_only_the_circular_slot_as_a_hole(body: Solid) -> None:
    """Les fentes verticales n'ont pas d'épaisseur : seule la circulaire est évidée."""
    radius = c.base_wrap_slot_width / 2
    arcs = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(radius, abs=TOLERANCE) == e.radius
    ]
    # Les bouts de la fente circulaire sont aux deux bouts de son arc, symétriques
    ring = c.base_wrap_slot_arc_diam / 2
    ends = 90 - c.base_wrap_slot_arc_angle / 2, 90 + c.base_wrap_slot_arc_angle / 2
    expected = [(ring * cos(radians(a)), ring * sin(radians(a))) for a in ends]
    centers = sorted((e.arc_center.X, e.arc_center.Z) for e in arcs)
    assert len(centers) == len(expected)
    for center, target in zip(centers, sorted(expected), strict=True):
        assert center == pytest.approx(target, abs=TOLERANCE)


def test_wrap_vertical_slits_are_as_high_as_the_proposal_sheet() -> None:
    """Chaque fente verticale a la hauteur du libellé, arrondis compris."""
    middle = -c.base_size / 2 + c.base_wrap_slot_v_height
    for slit in wrap_slits():
        box = slit.bounding_box()
        assert pytest.approx(c.proposal_size[1], abs=TOLERANCE) == box.size.Y
        assert pytest.approx(middle, abs=TOLERANCE) == (box.min.Y + box.max.Y) / 2
        # Le trait vertical est sur l'axe, et les queues vont vers le centre
        outer = max(abs(box.min.X), abs(box.max.X))
        assert pytest.approx(c.base_wrap_slot_spacing / 2, abs=TOLERANCE) == outer
        tail = c.fillet + c.base_wrap_slot_v_tail
        assert pytest.approx(tail, abs=TOLERANCE) == box.size.X


def test_wrap_vertical_slits_end_with_a_fillet_and_a_horizontal_tail() -> None:
    """Chaque bout est un quart de cercle de rayon `fillet`, puis une queue horizontale."""
    for slit, side in zip(wrap_slits(), (-1, 1), strict=True):
        arcs = [e for e in slit.edges() if e.geom_type == GeomType.CIRCLE]
        lines = [e for e in slit.edges() if e.geom_type == GeomType.LINE]
        assert len(arcs) == 2  # noqa: PLR2004 - un par bout
        assert all(a.radius == pytest.approx(c.fillet) for a in arcs)
        assert all(a.arc_center.X * side < c.base_wrap_slot_spacing / 2 for a in arcs)

        tails = [e for e in lines if e.length == pytest.approx(c.base_wrap_slot_v_tail)]
        assert len(tails) == 2  # noqa: PLR2004
        for tail in tails:
            # Horizontale, et menant vers le centre du rabat
            xs = sorted(abs(v.X) for v in (tail.start_point(), tail.end_point()))
            assert pytest.approx(tail.end_point().Y) == tail.start_point().Y
            assert pytest.approx(c.base_wrap_slot_spacing / 2 - c.fillet) == xs[1]
            assert pytest.approx(xs[1] - c.base_wrap_slot_v_tail) == xs[0]


def test_wrap_lines_lie_on_both_faces_of_the_wrap(body: Solid) -> None:
    """Les fentes sont visibles en traits fins, sur les 2 faces du rabat."""
    lines = wrap_lines()
    assert len(lines.wires()) == 4  # noqa: PLR2004 - 2 fentes, 2 faces
    for wire in lines.wires():
        assert all(v.distance_to(body) < TOLERANCE for v in wire.vertices())
    # Ce sont des traits de découpe noirs
    assert lines.label == "Trait de découpe"
    assert lines.color is not None
    assert tuple(lines.color)[:3] == (0, 0, 0)
    ys = {round(v.Y, 3) for v in lines.vertices()}
    assert ys == {
        round(-u.wrap_offset, 3),
        round(-(u.wrap_offset + c.cardboard_thickness), 3),
    }


def test_wrap_vertical_slits_are_a_single_open_line() -> None:
    """Les fentes sont de simples traits : un fil ouvert, sans épaisseur."""
    for slit in wrap_slits():
        assert not slit.is_closed
        assert len(slit.edges()) == 5  # noqa: PLR2004 - trait, 2 arcs, 2 queues


def test_wrap_inner_corner_above_the_tab_is_rounded(body: Solid) -> None:
    """Le coin rentrant, où le bord gauche du rabat rejoint le tenon, est arrondi."""
    left = c.base_size / 2 - c.base_wrap_length
    top = wrap_tab_hinge()[0][1]
    arcs = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(c.fillet, abs=TOLERANCE) == e.radius
        and abs(e.arc_center.Z - top) < c.fillet + TOLERANCE
        and left > e.arc_center.X
    ]
    assert len(arcs) == 1
    # L'arc est tangent au bord gauche du rabat, en haut, et au haut du tenon, en bas
    ends = sorted(((v.X, v.Z) for v in arcs[0].vertices()), key=lambda p: p[1])
    assert ends[1] == pytest.approx((left, top + c.fillet), abs=TOLERANCE)
    assert ends[0] == pytest.approx((left - c.fillet, top), abs=TOLERANCE)


def test_panel_corner_right_of_the_disc_is_rounded(body: Solid) -> None:
    """Le coin à droite du disque, entre son arc et le bord de la découpe, est arrondi."""
    inner = u.slot_radii[1]
    gap = degrees(asin(c.fillet / (inner + c.fillet)))
    expected = u.polar_point(inner + c.fillet, u.travel_margin + gap)
    arcs = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(c.fillet, abs=TOLERANCE) == e.radius
        and abs(e.center().Y - c.cardboard_thickness / 2) < c.cardboard_thickness
        and pytest.approx(expected, abs=TOLERANCE) == (e.arc_center.X, e.arc_center.Z)
    ]
    assert arcs


def test_window_start_corner_is_rounded(body: Solid) -> None:
    """Le coin entre l'arc intérieur de la fenêtre et le bord de la découpe est arrondi."""
    inner = view_radii()[1]
    # Le centre est à `fillet` du bord, qui part du rivet à `rest_angle`, et à
    # `rayon - fillet` du rivet
    gap = degrees(asin(c.fillet / (inner - c.fillet)))
    expected = u.polar_point(inner - c.fillet, u.rest_angle + gap)
    arcs = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(c.fillet, abs=TOLERANCE) == e.radius
        and abs(e.center().Y - c.cardboard_thickness / 2) < c.cardboard_thickness
        and pytest.approx(expected, abs=TOLERANCE) == (e.arc_center.X, e.arc_center.Z)
    ]
    assert arcs


def test_wrap_unfolds_to_its_angle(open_wrap: Solid) -> None:
    """Déplié à 0°, la tranche et le rabat prolongent à plat le panneau arrière."""
    box = open_wrap.bounding_box()
    # Les deux plis sont dépliés : le rabat part vers la droite, à plat
    reach = c.base_size / 2 + wrap_wall_length() + c.base_wrap_length
    # Le tenon prolonge le bout du rabat, jusqu'à sa charnière
    reach += c.base_size / 2 - c.base_wrap_length - min(x for x, _ in wrap_tab_hinge())
    # À 0,1 mm près, car le pli ne peut pas être nul (0,01°), ce qui dévie le bout du
    # rabat. Le tenon, plié à la charnière, dépasse encore d'au plus son pli.
    assert reach - 0.1 <= box.max.X <= reach + c.bend_radius + c.cardboard_thickness
    # Seul le pli du tenon dépasse devant le panneau avant, de l'épaisseur du pli
    fold = c.bend_radius + c.cardboard_thickness
    assert -fold - 0.1 <= box.min.Y <= u.wrap_offset + 0.1
    # Le trou du rivet suit le rabat : il est dans son plan, au bout de la tranche
    center = c.base_size + wrap_wall_length()
    holes = [
        e
        for e in open_wrap.edges()
        if e.geom_type == GeomType.CIRCLE
        and c.rivet_diam / 2 == pytest.approx(e.radius)
        and abs(e.arc_center.X - center) < TOLERANCE
        and abs(e.arc_center.Z) < TOLERANCE
    ]
    assert len(holes) == 2  # noqa: PLR2004
    assert pytest.approx(center, abs=0.1) == holes[0].arc_center.X
    # La fente circulaire aussi : 2 bouts arrondis, sur chacune des 2 faces
    slot_ends = [
        e
        for e in open_wrap.edges()
        if e.geom_type == GeomType.CIRCLE
        and c.base_wrap_slot_width / 2 == pytest.approx(e.radius)
    ]
    assert len(slot_ends) == 4  # noqa: PLR2004


def support_area() -> float:
    """Retourne l'aire attendue de la face extérieure de la jambe, quel que soit son pli."""
    # Dans le plan de la jambe : x le long de la jambe depuis la fin du pli, y vertical
    width, length = c.base_support_height, c.base_support_length
    tilt = radians(c.base_support_tilt)
    far = length, length * tan(tilt)
    top = far[0] - width * sin(tilt), far[1] + width * cos(tilt)
    points = [(0, 0), far, top, (0, width / cos(tilt))]
    shifted = [*points[1:], points[0]]
    pairs = zip(points, shifted, strict=True)
    double = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in pairs)
    # Chacun des deux coins du bout, à angle droit, perd `r² (1 - pi/4)`
    return abs(double) / 2 - 2 * c.fillet**2 * (1 - pi / 4)


@pytest.mark.parametrize("angle", [0, 45, 90, 175, 180])
def test_support_angle_is_configurable(
    angle: float,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La jambe garde le même contour dans son plan, quel que soit l'angle de pli."""
    monkeypatch.setattr(c, "base_support_angle", angle)
    part = base()
    assert part.is_valid
    body = max(part.solids(), key=lambda s: s.volume)
    rad = radians(max(angle, 0.01))
    normal = -sin(rad), -cos(rad)  # normale extérieure de la jambe
    back_y = u.base_back
    walls = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and pytest.approx(0, abs=TOLERANCE) == f.normal_at().Z
        and f.normal_at().X * normal[0] + f.normal_at().Y * normal[1] > FLAT_NORMAL
        # Hors du panneau arrière lui-même : à côté de lui, ou derrière lui
        and (-c.base_size / 2 - TOLERANCE > f.center().X or back_y + 0.2 < f.center().Y)
    ]
    assert len(walls) == 1, "face extérieure de la jambe introuvable"
    assert pytest.approx(support_area(), abs=0.1) == walls[0].area


def test_view_edge_leaves_the_window_at_45_degrees_to_the_left_side(body: Solid) -> None:
    """Du point bas de la fenêtre, le bord part à 45° vers la gauche, jusqu'au côté."""
    x, z = window_bottom()
    edges = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and hypot(e.position_at(0).X - x, e.position_at(0).Z - z) < TOLERANCE
    ]
    assert edges, "bord à 45° introuvable au point bas de la fenêtre"
    edge = edges[0]
    direction = edge.position_at(1) - edge.position_at(0)
    assert degrees(atan2(direction.Z, direction.X)) == pytest.approx(-135, abs=0.01)


def test_wrap_cut_goes_down_vertically_from_the_tab_to_the_bottom(body: Solid) -> None:
    """Sous le tenon, le bord du rabat descend à la verticale jusqu'à l'arrondi du bas."""
    x = wrap_tab_hinge()[1][0]
    verticals = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and abs(e.position_at(0).X - x) < TOLERANCE
        and abs(e.position_at(1).X - x) < TOLERANCE
        and min(e.position_at(0).Z, e.position_at(1).Z)
        == pytest.approx(-c.base_size / 2 + c.fillet)
    ]
    assert verticals, "bord vertical du rabat introuvable jusqu'au bas du présentoir"


def test_cut_has_a_slot_for_the_wrap_tab(body: Solid) -> None:
    """Le bord à 45° a une fente, aussi large que le tenon, profonde d'un carton."""
    (x1, z1), _ = wrap_tab_edge()
    nx, nz = wrap_tab_out()
    depth = c.cardboard_thickness
    # Le fond de la fente est à l'épaisseur du carton derrière le bord, de la largeur de
    # le tenon
    bottoms = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and abs(e.length - c.base_left_strip_width) < TOLERANCE
        and abs((e.center().X - x1) * nx + (e.center().Z - z1) * nz + depth) < TOLERANCE
    ]
    assert bottoms, "fond de la fente introuvable"


def test_base_has_a_single_strip() -> None:
    """Le présentoir n'a que le tenon de droite, qui épouse la fin de course des cadrans."""
    (strip,) = strips()
    assert strip.angle == pytest.approx(u.travel_margin)
    assert strip.width == c.base_right_strip_width
    # Son bord libre est sous le bord de la découpe en V, à `drop` perpendiculairement, à la
    # distance du rivet voulue le long de ce bord
    x, z = strip.center
    along = u.polar_point(1, u.travel_margin)
    across = -along[1], along[0]
    assert x * along[0] + z * along[1] == pytest.approx(u.base_right_strip_pos)
    assert x * across[0] + z * across[1] == pytest.approx(-u.base_right_strip_drop)


def test_wrap_tab_follows_the_cut_and_reaches_the_back_panel(body: Solid) -> None:
    """Un tenon du rabat longe la découpe à 45° et traverse le panneau arrière."""
    (x1, z1), (x2, z2) = wrap_tab_hinge()
    assert hypot(x2 - x1, z2 - z1) == pytest.approx(c.base_left_strip_width)
    middle = Vector((x1 + x2) / 2, 0, (z1 + z2) / 2)
    # Faces planes à 45° (normale dans le plan XZ) qui bordent la charnière, côté vide
    walls = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and abs(f.normal_at().Y) < TOLERANCE
        and abs(abs(f.normal_at().X) - abs(f.normal_at().Z)) < TOLERANCE
        and hypot(f.center().X - middle.X, f.center().Z - middle.Z)
        < c.base_left_strip_width
    ]
    assert walls, "mur du tenon introuvable"
    # Le mur va du rabat jusqu'à la face arrière du panneau arrière
    back_face = u.base_back
    assert max(f.bounding_box().max.Y for f in walls) == pytest.approx(back_face)
    assert min(f.bounding_box().min.Y for f in walls) < 0


def test_edge_text_gathers_the_project_values_and_the_date() -> None:
    """Le texte de la tranche suit le format : nom, version, date, description, adresse."""
    version = u.project_info().version
    expected = f"Kijuma v{version} (01/12/26) - Kit de jugement majoritaire - "
    assert edge_text(date(2026, 12, 1)) == expected + "codeberg.org/lipwig/kijuma"


def test_edge_engraving_is_on_the_outer_face_of_the_edge() -> None:
    """Le texte est en relief sur la face extérieure de la tranche, et tient dessus."""
    part = base()
    face = part.faces().filter_by(Plane.YZ).sort_by(Axis.X)[-1]
    wall = face.bounding_box()
    box = edge_engraving(part).bounding_box()
    assert abs(box.min.X - wall.max.X) < TOLERANCE
    assert box.max.X > wall.max.X
    # La tranche est large de l'épaisseur du présentoir, et longue de sa demi-hauteur
    assert wall.min.Y - TOLERANCE <= box.min.Y
    assert box.max.Y <= wall.max.Y + TOLERANCE
    assert wall.min.Z - TOLERANCE <= box.min.Z
    assert box.max.Z <= wall.max.Z + TOLERANCE
