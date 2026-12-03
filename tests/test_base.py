"""Vérifie la forme du présentoir : jambe, rabat, tenons et dents."""

from datetime import date
from math import acos, asin, atan2, cos, degrees, hypot, pi, radians, sin, sqrt, tan

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.base import (
    Strip,
    back_engraving,
    back_marks,
    back_strokes,
    back_text,
    base,
    strips,
    top_arc_radius,
    wrap_arc_end,
    wrap_arc_start,
    wrap_lines,
    wrap_slits,
    wrap_tab_hinge,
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
    """Retourne l'ordonnée de la face avant du rabat, le panneau avant."""
    return 0


def test_front_panel_is_the_wrap(body: Solid) -> None:
    """Le panneau avant est le rabat : sous la découpe en V, sans tranche à droite."""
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
    # Le rabat part du bord droit et va vers la gauche. Le disque déborde au-delà de son
    # bord haut, et le disque ou le tenon, le long du bord à 45°, au-delà de son bout.
    tab = min(x for x, _ in wrap_tab_hinge())
    tip = half - c.base_wrap_length
    assert pytest.approx(min(tip, -disc, tab), abs=TOLERANCE) == box.min.X
    assert pytest.approx(half, abs=TOLERANCE) == box.max.X
    assert pytest.approx(-half, abs=TOLERANCE) == box.min.Z
    assert pytest.approx(disc, abs=TOLERANCE) == box.max.Z
    # Il n'y a plus de tranche : le bord droit du présentoir est celui des panneaux
    assert pytest.approx(half, abs=TOLERANCE) == body.bounding_box().max.X


def test_front_panel_is_folded_at_the_bottom(body: Solid) -> None:
    """Le panneau avant est plié par le bas, comme le panneau arrière : une seule tôle."""
    bottom = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.CYLINDER and -c.base_size / 2 > f.center().Z
    ]
    # Deux plis, sur toute la largeur du panneau arrière
    assert len(bottom) >= 2  # noqa: PLR2004
    widths = [f.bounding_box().size.X for f in bottom]
    assert max(widths) == pytest.approx(c.base_size, abs=TOLERANCE)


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


def corner_fillet_centers() -> list[tuple[float, float]]:
    """Retourne les centres des arrondis du coin haut droit du rabat et du haut de l'arc."""
    half = c.base_size / 2
    along = u.polar_point(1, u.travel_margin)

    # Le coin haut droit : le centre est à `r` du bord de la découpe et du bord droit,
    # vertical, sur la bissectrice des 2 bords, à `r / sin(angle / 2)` du coin
    first, second = (-along[0], -along[1]), (0, -1)
    bisector = first[0] + second[0], first[1] + second[1]
    angle = acos(first[0] * second[0] + first[1] * second[1]) / 2
    reach = c.fillet / sin(angle) / hypot(*bisector)
    corner = half + reach * bisector[0], u.cut_height(half) + reach * bisector[1]

    # Le haut de l'arc : le bord de la découpe, qui part du rivet, rejoint le cercle à angle
    # droit. Le centre est à `r` sous le bord, et à `rayon - r` du rivet : ses abscisses le
    # long du bord et en dessous de lui forment un triangle rectangle.
    radius = u.tab_base_radius
    near = sqrt((radius - c.fillet) ** 2 - c.fillet**2)
    angle = radians(u.travel_margin)
    arc = (
        -near * cos(angle) - c.fillet * sin(angle),
        near * sin(angle) - c.fillet * cos(angle),
    )
    return [corner, arc]


def strip_arcs(body: Solid) -> list[Edge]:
    """Retourne les mini arrondis du bord de l'échancrure du tenon de droite."""
    (strip,) = strips()
    reach = u.notch_half(strip.width) + c.light_fillet * 2
    return [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(c.light_fillet, abs=TOLERANCE) == e.radius
        and hypot(e.arc_center.X - strip.center[0], e.arc_center.Z - strip.center[1])
        < reach + abs(strip.depth) + c.light_fillet
    ]


def test_strip_notch_mouth_is_rounded(body: Solid) -> None:
    """Les 2 coins du rabat qui bordent l'entrée de l'échancrure du tenon sont arrondis."""
    assert len(strip_arcs(body)) == 2  # noqa: PLR2004


def wrap_arcs(body: Solid) -> list[Edge]:
    """Retourne les arcs d'arrondi du rabat, sans le rivet ni l'échancrure du tenon."""
    notch = strip_arcs(body)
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
        and e not in notch
    ]


def test_wrap_has_five_rounded_corners(body: Solid) -> None:
    """Le coin haut droit, le haut de l'arc, son bas et le disque sont arrondis."""
    centers = sorted((e.arc_center.X, e.arc_center.Z) for e in wrap_arcs(body))
    # Le coin rentrant est au bas de l'arc, au-dessus du tenon : son arrondi touche le
    # cercle en dehors, et le bord qui rejoint le tenon, au-dessus
    radius, small = u.tab_base_radius, c.light_fillet
    height = wrap_tab_hinge()[0][1] + small
    inner = -sqrt((radius + small) ** 2 - height**2), height
    # Les coins rentrants du disque : à `light_fillet` au-dessus des bords de la découpe
    small = c.light_fillet
    gap = degrees(asin(small / (u.disc_radius + small)))
    disc = [
        u.polar_point(u.disc_radius + small, angle)
        for angle in (u.travel_margin + gap, 180 - u.travel_margin - gap)
    ]
    expected = sorted([inner, *disc, *corner_fillet_centers()])
    assert len(centers) == len(expected)
    for center, target in zip(centers, expected, strict=True):
        assert center == pytest.approx(target, abs=TOLERANCE)


def test_wrap_left_edge_follows_the_dial_engraving_circle(body: Solid) -> None:
    """La découpe rejoint le cercle de la gravure des cadrans, puis l'arc descend."""
    radius = u.tab_base_radius
    (x1, z1), (x2, z2) = wrap_arc_start(), wrap_arc_end()
    assert hypot(x1, z1) == pytest.approx(radius)
    assert hypot(x2, z2) == pytest.approx(radius)
    assert z1 == pytest.approx(u.cut_height(x1))  # sur le bord de la découpe en V
    assert z2 == pytest.approx(wrap_tab_hinge()[0][1])  # à la hauteur du pied du tenon

    # L'arc est centré sur le rivet, comme la gravure : le rabat ne s'en écarte jamais
    arcs = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(radius, abs=TOLERANCE) == e.radius
    ]
    assert len(arcs) == 1
    assert hypot(arcs[0].arc_center.X, arcs[0].arc_center.Z) < TOLERANCE
    # Il passe par la gauche du cercle, entre ses 2 bouts arrondis
    box = arcs[0].bounding_box()
    assert pytest.approx(-radius, abs=TOLERANCE) == box.min.X
    assert box.max.Z > 0 > box.min.Z
    assert z1 > box.max.Z
    assert z2 - radius < box.min.Z

    # Le bord de la découpe va du disque à l'arc : l'arrondi raccourcit son bout
    edges = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and e.center().X < 0
        and e.center().Z > 0
        and pytest.approx(u.cut_height(e.center().X), abs=TOLERANCE) == e.center().Z
    ]
    assert len(edges) == 1
    far = max(hypot(p.X, p.Z) for p in (edges[0].position_at(0), edges[0].position_at(1)))
    assert far == pytest.approx(sqrt((radius - c.fillet) ** 2 - c.fillet**2), abs=TOLERANCE)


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
    # Ce sont des traits de découpe, à leur style
    assert lines.label == c.cut_line[0]
    assert lines.color is not None
    assert tuple(lines.color) == tuple(Color(*c.cut_line[1]))
    ys = {round(v.Y, 3) for v in lines.vertices()}
    assert ys == {0, round(c.cardboard_thickness, 3)}


def test_wrap_vertical_slits_are_a_single_open_line() -> None:
    """Les fentes sont de simples traits : un fil ouvert, sans épaisseur."""
    for slit in wrap_slits():
        assert not slit.is_closed
        assert len(slit.edges()) == 5  # noqa: PLR2004 - trait, 2 arcs, 2 queues


def test_wrap_inner_corner_above_the_tab_is_rounded(body: Solid) -> None:
    """Le coin rentrant, où le bas de l'arc rejoint le bord du tenon, est arrondi."""
    radius, small = u.tab_base_radius, c.light_fillet
    top = wrap_tab_hinge()[0][1]
    center = -sqrt((radius + small) ** 2 - (top + small) ** 2), top + small
    arcs = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(small, abs=TOLERANCE) == e.radius
        and hypot(e.arc_center.X - center[0], e.arc_center.Z - center[1]) < TOLERANCE
    ]
    assert len(arcs) == 1
    # L'arc est tangent au bord du tenon, en bas, et au cercle de l'arc, au-dessus
    ends = sorted(((v.X, v.Z) for v in arcs[0].vertices()), key=lambda p: p[1])
    scale = radius / (radius + small)
    assert ends[0] == pytest.approx((center[0], top), abs=TOLERANCE)
    assert ends[1] == pytest.approx((center[0] * scale, center[1] * scale), abs=TOLERANCE)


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
        # Hors du bout des tenons, qui dépassent derrière le panneau
        and f.area > support_area() / 2
        # Hors du panneau arrière lui-même : à côté de lui, ou derrière lui
        and (-c.base_size / 2 - TOLERANCE > f.center().X or back_y + 0.2 < f.center().Y)
    ]
    assert len(walls) == 1, "face extérieure de la jambe introuvable"
    assert pytest.approx(support_area(), abs=0.1) == walls[0].area


def test_tab_hinge_is_at_45_degrees_to_the_left_side(body: Solid) -> None:
    """Le bord du rabat où se plie le tenon gauche va à 45°, vers la gauche."""
    (x1, z1), (x2, z2) = wrap_tab_hinge()
    edges = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and hypot(e.center().X - (x1 + x2) / 2, e.center().Z - (z1 + z2) / 2) < TOLERANCE
    ]
    assert edges, "charnière du tenon introuvable"
    assert edges[0].length == pytest.approx(c.base_left_strip_width, abs=TOLERANCE)
    direction = edges[0].position_at(1) - edges[0].position_at(0)
    assert abs(degrees(atan2(direction.Z, direction.X))) % 180 == pytest.approx(
        45,
        abs=0.01,
    )


def test_wrap_edge_goes_down_vertically_from_the_tab_to_the_bottom(body: Solid) -> None:
    """Sous le tenon, le bord du rabat descend à la verticale jusqu'au pli du bas."""
    x = wrap_tab_hinge()[1][0]
    verticals = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and abs(e.position_at(0).X - x) < TOLERANCE
        and abs(e.position_at(1).X - x) < TOLERANCE
        and min(e.position_at(0).Z, e.position_at(1).Z) == pytest.approx(-c.base_size / 2)
    ]
    assert verticals, "bord vertical du rabat introuvable jusqu'au bas du présentoir"


def test_base_has_a_single_strip() -> None:
    """Le tenon de droite épouse la fin de course des cadrans : l'autre est à 45°."""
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
    """Le tenon gauche longe le bord à 45° du rabat et traverse le panneau arrière."""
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
    # Le mur va du rabat jusqu'au bout du bec, qui dépasse derrière le panneau arrière, à un
    # jeu symbolique près
    tip = u.base_back + c.base_strip_overhang - u.min_gap
    assert max(f.bounding_box().max.Y for f in walls) == pytest.approx(tip, abs=TOLERANCE)
    assert min(f.bounding_box().min.Y for f in walls) == pytest.approx(0, abs=TOLERANCE)


def strip_width_at(body: Solid, strip: Strip, depth: float) -> float:
    """Retourne la largeur du bec du tenon de droite à la profondeur `depth` (y)."""
    angle = radians(strip.angle)
    reach = c.bend_radius + c.cardboard_thickness / 2
    center = (
        strip.center[0] - sin(angle) * reach,
        strip.center[1] + cos(angle) * reach,
    )
    # Une tranche fine du présentoir, autour du tenon : sa largeur est celle du bec
    slab = Pos(center[0], depth, center[1]) * Box(2 * c.base_right_strip_width, 0.002, 40)
    near = [
        v
        for solid in (body & slab).solids()
        for v in solid.vertices()
        if hypot(v.X - center[0], v.Z - center[1]) < c.base_right_strip_width
    ]
    along = [(v.X - center[0]) * cos(angle) + (v.Z - center[1]) * sin(angle) for v in near]
    return max(along) - min(along)


def test_strip_head_widens_in_the_window_then_narrows_behind_the_panel(body: Solid) -> None:
    """Le bec s'élargit en traversant la fenêtre, puis rétrécit derrière le panneau."""
    (strip,) = strips()
    window = strip.width - 2 * c.base_strip_stop
    barb, panel = c.base_strip_barb, u.back_front
    # Contre la face avant du panneau arrière, il a la largeur de la fenêtre
    assert strip_width_at(body, strip, panel + 0.01) == pytest.approx(window, abs=0.05)
    # Il s'élargit, à mesure qu'il avance, de `barb` sur l'épaisseur du panneau
    middle = strip_width_at(body, strip, panel + c.cardboard_thickness / 2)
    assert middle == pytest.approx(window + barb / 2, abs=0.05)
    # Il est le plus large sur la face arrière
    rear = u.base_back - 0.01
    assert strip_width_at(body, strip, rear) == pytest.approx(window + barb, abs=0.05)
    # Derrière, il rétrécit de nouveau, jusqu'à la largeur de la fenêtre au bout
    behind = u.base_back + c.base_strip_overhang / 2
    assert strip_width_at(body, strip, behind) == pytest.approx(window + barb / 2, abs=0.05)
    tip = u.base_back + c.base_strip_overhang - 0.01
    assert strip_width_at(body, strip, tip) == pytest.approx(window, abs=0.05)


def test_back_text_gathers_the_project_values_and_the_date() -> None:
    """Le texte du dos suit le format : nom, version, date, description, adresse."""
    version = u.project_info().version
    expected = f"Kijuma v{version} (01/12/26) - Kit de jugement majoritaire - "
    assert back_text(date(2026, 12, 1)) == expected + "codeberg.org/lipwig/kijuma"


def test_back_engraving_is_on_the_back_of_the_back_panel() -> None:
    """Le texte est gravé sur le dos du panneau arrière, centré et dans sa largeur."""
    box = back_engraving().bounding_box()
    half = c.base_size / 2
    assert pytest.approx(u.base_back, abs=TOLERANCE) == box.min.Y
    assert pytest.approx(u.base_back, abs=TOLERANCE) == box.max.Y
    assert -half < box.min.X
    assert half > box.max.X
    assert pytest.approx(0, abs=TOLERANCE) == (box.min.X + box.max.X) / 2
    # Il est lu depuis l'arrière, à la hauteur voulue au-dessus du bas
    middle = (box.min.Z + box.max.Z) / 2
    assert middle == pytest.approx(
        -half + c.base_back_text_height,
        abs=c.base_back_text_size,
    )
    assert -half < box.min.Z


def test_back_text_reads_from_behind_and_marks_are_mirrored() -> None:
    """Dans la tôle, le texte du dos est retourné : l'axe x de la tôle va vers la gauche."""
    strokes, marks = back_strokes(), back_marks()
    assert len(strokes) == len(marks)
    box, flipped = Compound(strokes).bounding_box(), Compound(marks).bounding_box()
    assert pytest.approx(box.size.X, abs=TOLERANCE) == flipped.size.X
    # Le premier trait, à gauche du texte lu, est à droite de la tôle
    first = strokes[0].bounding_box()
    assert (
        pytest.approx(-first.center().X, abs=TOLERANCE)
        == marks[0].bounding_box().center().X
    )


def back_face(body: Solid) -> Face:
    """Retourne la face arrière du panneau arrière, la plus grande vers l'arrière."""
    faces = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and f.normal_at().Y > FLAT_NORMAL
        and pytest.approx(u.base_back, abs=TOLERANCE) == f.center().Y
    ]
    return max(faces, key=lambda f: f.area)


def test_top_corners_follow_an_arc_around_the_rivet(body: Solid) -> None:
    """Les coins hauts du panneau arrière suivent un arc centré sur le rivet."""
    radius, half = top_arc_radius(), c.base_size / 2
    assert radius == pytest.approx(u.dial_radius + c.base_top_arc_margin)
    face = back_face(body)
    arcs = [
        e
        for e in face.edges()
        if e.geom_type == GeomType.CIRCLE and e.radius > c.base_size / 2
    ]
    assert len(arcs) == 2  # noqa: PLR2004 - un par coin haut
    for arc in arcs:
        assert arc.radius == pytest.approx(radius, abs=TOLERANCE)
        assert pytest.approx((0, 0), abs=TOLERANCE) == (arc.arc_center.X, arc.arc_center.Z)
    # Aucun point du haut du panneau n'est hors du cercle, et le bord haut est droit entre
    # les arcs : ils le quittent là où le cercle coupe la hauteur du panneau
    top = [v for v in face.vertices() if v.Z > 0]
    assert all(hypot(v.X, v.Z) <= radius + TOLERANCE for v in top)
    # Les congés écartent chaque jonction de l'arc d'au plus 2 `fillet` du coin vif
    reach = sqrt(radius**2 - half**2)
    sides = [v for v in top if pytest.approx(half, abs=TOLERANCE) == v.Z]
    assert reach - 2 * c.fillet <= max(v.X for v in sides) <= reach + TOLERANCE
    uprights = [v for v in top if abs(v.X) == pytest.approx(half, abs=TOLERANCE)]
    assert reach - 2 * c.fillet <= max(v.Z for v in uprights) <= reach + TOLERANCE
