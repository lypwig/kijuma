"""Vérifie le pied et le cale-pied du présentoir, et les découpes du panneau arrière."""

from math import atan2, cos, degrees, hypot, pi, radians, sin, sqrt, tan
from typing import cast

import pytest
from build123d import *

from kijuma import config as c
from kijuma import foot as foot_module
from kijuma import utils as u
from kijuma.base import base
from kijuma.foot import (
    EDGE_MARGIN,
    foot_allowance,
    foot_length,
    foot_plane,
    foot_points,
    foot_pose,
    foot_position,
    junction,
    notch_length,
    notch_round,
    window_corners,
    window_end_height,
    window_height,
    window_limit,
    window_reach,
)
from kijuma.layout import tab_line_end, top_arc_radius
from kijuma.wedge import (
    wedge_angle,
    wedge_hinge_z,
    wedge_length,
    wedge_plane,
)
from kijuma.wrap import (
    wrap_tab_direction,
)

from .helpers import (
    FLAT_NORMAL,
    TOLERANCE,
    corner_loss,
    leg_face,
    wrap_outer_y,
    wrap_tab_out,
)


def test_wedge_is_folded_by_its_angle() -> None:
    """Le cale-pied est plié de `wedge.angle`, réglable."""
    # À 0°, le cale-pied prolonge le panneau vers le haut ; à 90°, il part à l'horizontale
    direction = wedge_plane().x_dir
    angle = degrees(atan2(direction.Y, direction.Z))
    assert angle == pytest.approx(c.merit_profile.wedge.angle, abs=TOLERANCE)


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


def test_top_follows_a_single_arc_around_the_rivet(body: Solid) -> None:
    """Le haut du panneau arrière est un seul arc centré sur le rivet, sans bord droit."""
    radius, half = top_arc_radius(), c.merit_profile.display_stand.width / 2
    assert radius == pytest.approx(half)
    face = back_face(body)
    arcs = [
        e
        for e in face.edges()
        if e.geom_type == GeomType.CIRCLE
        and e.radius > c.merit_profile.display_stand.width / 2 - TOLERANCE
    ]
    assert len(arcs) == 1
    assert arcs[0].radius == pytest.approx(radius, abs=TOLERANCE)
    assert pytest.approx((0, 0), abs=TOLERANCE) == (
        arcs[0].arc_center.X,
        arcs[0].arc_center.Z,
    )

    # Le panneau monte jusqu'au sommet de l'arc, et aucun point n'est hors du cercle
    box = face.bounding_box()
    assert pytest.approx(radius, abs=TOLERANCE) == box.max.Z
    assert pytest.approx(2 * half, abs=TOLERANCE) == box.size.X
    top = [v for v in face.vertices() if v.Z > 0]
    assert all(hypot(v.X, v.Z) <= radius + TOLERANCE for v in top)

    # L'arc va d'un côté à l'autre, jusqu'à la hauteur du rivet : seuls les congés des coins
    # de la découpe, qui lui sont tangents, le raccourcissent de leur rayon au plus
    arc = arcs[0].bounding_box()
    large = c.construction.fillet.large
    assert pytest.approx(2 * half, abs=large) == arc.size.X
    assert 0 <= arc.min.Z < large


def notch_area() -> float:
    """Retourne l'aire attendue de l'encoche du cale-pied : un rectangle arrondi."""
    thickness = junction().thickness
    radius = notch_round(thickness)
    return notch_length() * thickness - 4 * corner_loss(radius)


def wedge_area() -> float:
    """Retourne l'aire attendue de la face du cale-pied : un rectangle, avec son encoche."""
    body = c.merit_profile.wedge.width * c.merit_profile.wedge.height
    return body - 2 * corner_loss(c.construction.fillet.large) - notch_area()


@pytest.fixture(scope="module")
def wedge(body: Solid) -> Face:
    """Retourne la face extérieure du cale-pied, dans son repère : x le long de lui."""
    return leg_face(body, wedge_plane(), wedge_area() / 2)


def test_back_has_a_wedge_cut_in_a_u_at_the_bottom(body: Solid) -> None:
    """Le panneau arrière a une découpe en U, centrée, dont le pli est en bas."""
    holes = [
        w.bounding_box()
        for w in back_face(body).inner_wires()
        if abs(w.bounding_box().center().X) < TOLERANCE
        and -c.merit_profile.display_stand.width / 4 > w.bounding_box().min.Z
    ]
    assert len(holes) == 1
    box = holes[0]
    assert pytest.approx(c.merit_profile.wedge.width, abs=TOLERANCE) == box.size.X
    assert pytest.approx(0, abs=TOLERANCE) == box.center().X
    # Le pli est au bas de la découpe, à `merit_profile.wedge.inset` du bas du panneau
    assert pytest.approx(wedge_hinge_z(), abs=TOLERANCE) == box.min.Z
    assert wedge_hinge_z() == pytest.approx(
        -c.merit_profile.display_stand.width / 2 + c.merit_profile.wedge.inset,
    )


def test_wedge_is_a_plain_body_with_a_notch(wedge: Face) -> None:
    """Le cale-pied est un rectangle de sa largeur et sa hauteur, percé d'une encoche."""
    box = wedge.bounding_box()
    assert pytest.approx(c.merit_profile.wedge.height, abs=TOLERANCE) == box.max.X
    assert pytest.approx(c.merit_profile.wedge.width, abs=TOLERANCE) == box.size.Y
    assert pytest.approx(0, abs=TOLERANCE) == box.center().Y
    assert len(wedge.inner_wires()) == 1  # l'encoche : plus de tenon
    assert pytest.approx(wedge_area(), abs=0.1) == wedge.area


def test_wedge_corners_are_rounded(wedge: Face) -> None:
    """Les 2 coins du bout du cale-pied ont l'arrondi des angles."""
    arcs = [e for e in wedge.outer_wire().edges() if e.geom_type == GeomType.CIRCLE]
    assert [round(e.radius, 3) for e in arcs] == [c.construction.fillet.large] * 2


def test_wedge_is_folded_backward(wedge: Face) -> None:
    """Le cale-pied part de son pli vers l'arrière : son bout est derrière le dos."""
    plane = wedge_plane()
    tip = cast("Vector", plane.from_local_coords(Vector(wedge.bounding_box().max.X, 0, 0)))
    assert u.base_back < tip.Y
    assert (
        pytest.approx(wedge_hinge_z(), abs=c.construction.bend.radius + 1) == plane.origin.Z
    )


def test_back_panel_cut_has_rounded_top_corners(body: Solid) -> None:
    """Les 2 coins du bord haut de la découpe sont arrondis : au côté, et sur le cercle."""
    half, r = c.merit_profile.display_stand.width / 2, c.construction.fillet.large
    level = u.cut_height(half) - c.merit_profile.display_stand.window_margin
    # Au côté, le coin est convexe : le centre est dans la matière, à `r` sous le bord et à
    # `rayon du haut - r` du rivet : le congé est tangent au bord et à l'arc du haut, même
    # s'il est plus grand que ce qu'il reste de côté au-dessus du coin
    side_r = r
    side = (-sqrt((half - r) ** 2 - (level + r) ** 2), level + side_r)
    # Sur le cercle, le coin est rentrant : le centre est dans la découpe, à `rayon + r`
    reach = sqrt((u.tab_base_radius + r) ** 2 - (level - r) ** 2)
    circle = (-reach, level - r)
    for center, radius in ((side, side_r), (circle, r)):
        arcs = [
            e
            for e in body.edges()
            if e.geom_type == GeomType.CIRCLE
            and e.radius == pytest.approx(radius, abs=TOLERANCE)
            and hypot(e.arc_center.X - center[0], e.arc_center.Z - center[1]) < TOLERANCE
        ]
        assert arcs, f"congé introuvable en {center}"


def test_back_panel_cut_has_rounded_lower_corners(body: Solid) -> None:
    """Les 2 coins du bord bas de la découpe sont arrondis : sur le cercle, et au côté."""
    dx, dy = wrap_tab_direction()
    nx, ny = wrap_tab_out()
    r, radius = c.construction.fillet.large, u.tab_base_radius
    # Sur le cercle, le coin est rentrant : le centre est dans la découpe, à `r` du bord
    # radial, et à `rayon + r` du rivet
    along = sqrt((radius + r) ** 2 - r**2)
    circle = along * dx + r * nx, along * dy + r * ny
    # Au côté, le coin est convexe : le centre est dans la matière, à `r` du bord et du côté
    x = -c.merit_profile.display_stand.width / 2 + r
    side = x, (-r - x * nx) / ny
    for center in (circle, side):
        arcs = [
            e
            for e in body.edges()
            if e.geom_type == GeomType.CIRCLE
            and e.radius == pytest.approx(r, abs=TOLERANCE)
            and wrap_outer_y() + c.materials.cardboard.thickness < e.center().Y
            and hypot(e.arc_center.X - center[0], e.arc_center.Z - center[1]) < TOLERANCE
        ]
        assert arcs, f"congé introuvable en {center}"


def test_strip_tips_have_light_rounded_corners(body: Solid) -> None:
    """Les 2 angles du bout de chaque tenon, derrière le panneau arrière, sont arrondis."""
    tip = u.base_back + c.merit_profile.strip.overhang - u.min_gap
    arcs = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and e.radius == pytest.approx(c.construction.fillet.light, abs=TOLERANCE)
        and tip - c.construction.fillet.light - TOLERANCE < e.center().Y
    ]
    # 2 tenons, 2 angles chacun, sur les 2 faces de la tôle
    assert len(arcs) >= 4


def test_wedge_cut_has_rounded_top_corners(body: Solid) -> None:
    """Les 2 coins du haut de la découpe en U du cale-pied, sur le panneau arrière."""
    r = c.construction.fillet.large
    allowance = wedge_angle() * (
        c.construction.bend.radius + c.materials.cardboard.thickness / 2
    )
    top = wedge_hinge_z() + wedge_length() + allowance
    for side in (-1, 1):
        center = side * (c.merit_profile.wedge.width / 2 - r), top - r
        arcs = [
            e
            for e in body.edges()
            if e.geom_type == GeomType.CIRCLE
            and e.radius == pytest.approx(r, abs=TOLERANCE)
            and wrap_outer_y() + c.materials.cardboard.thickness < e.center().Y
            and hypot(e.arc_center.X - center[0], e.arc_center.Z - center[1]) < TOLERANCE
        ]
        assert arcs, f"congé introuvable en {center}"


def foot_area() -> float:
    """Retourne l'aire attendue de la face du pied : le corps et le tenon, sans arrondis."""
    body, tab = foot_points()

    def area(points: list[tuple[float, float]]) -> float:
        pairs = zip(points, [*points[1:], points[0]], strict=True)
        return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in pairs)) / 2

    return area(body) + area(tab)


def foot_face(body: Solid) -> Face:
    """Retourne la face extérieure du pied, dans son repère : x le long de lui."""
    return leg_face(body, foot_plane(), foot_area() / 2)


def check_foot(body: Solid) -> None:
    """Le pied est à sa position, plié de son angle, et son tenon est au bout."""
    foot = c.merit_profile.foot
    face = foot_face(body)
    box = face.bounding_box()
    # Le coin du bout du tenon est arrondi : le bout est un peu en deçà du contour
    assert (
        foot_length() - c.construction.fillet.light < box.max.X <= foot_length() + TOLERANCE
    )
    assert pytest.approx(foot.width, abs=TOLERANCE) == box.size.Y
    # Les arrondis du corps et du tenon retirent un peu de matière
    assert foot_area() - 12 < face.area < foot_area()
    # Le pied est à sa place : le milieu de son pli, depuis le rivet
    plane = foot_plane()
    pose = foot_pose()
    angle = radians(pose.rotation)
    hinge = Vector(plane.origin.X, 0, plane.origin.Z)
    reach = c.construction.bend.radius + c.materials.cardboard.thickness
    x, y = foot_position()
    assert (hinge - Vector(x, 0, y)).length < reach + TOLERANCE
    # Son pli est tourné de la rotation de sa pose dans le plan du panneau arrière
    assert abs(-plane.y_dir.X * sin(angle) + plane.y_dir.Z * cos(angle)) < TOLERANCE
    # Il est plié vers l'arrière : son bout est derrière le dos
    tip = cast("Vector", plane.from_local_coords(Vector(box.max.X, 0, 0)))
    assert u.base_back < tip.Y


def test_foot_is_folded_back_from_the_panel(body: Solid) -> None:
    """Le pied part de son pli du panneau arrière, vers l'arrière, jusqu'au cale-pied."""
    check_foot(body)
    # Son milieu est dans la matière : le plan moyen est celui du carton
    middle = cast("Vector", foot_plane().from_local_coords(Vector(foot_length() / 2, 0, 0)))
    assert body.is_inside(middle)


def test_tab_goes_through_the_notch_of_the_wedge(wedge: Face) -> None:
    """Le tenon, centré sur la droite d'intersection des 2 plans, traverse l'encoche."""
    junc, foot = junction(), foot_plane()
    # Le milieu du tenon est sur le cale-pied, au centre de l'encoche
    local = cast(
        "Vector",
        wedge_plane().to_local_coords(foot.from_local_coords(Vector(junc.reach, 0, 0))),
    )
    assert pytest.approx(0, abs=TOLERANCE) == local.Z
    assert pytest.approx(junc.point, abs=TOLERANCE) == (local.X, local.Y)
    # L'encoche de la face est là, de la bonne aire
    notch = wedge.inner_wires()[0]
    center = notch.bounding_box().center()
    assert pytest.approx(junc.point, abs=TOLERANCE) == (center.X, center.Y)
    # Le tenon est allongé le long de la droite, comme l'encoche : ses bouts y rentrent
    line = Vector(junc.line[0], junc.line[1], 0)
    half = c.merit_profile.foot.tab_width / 2
    for side in (-1, 1):
        end = foot.from_local_coords(Vector(junc.reach, 0, 0) + line * (side * half))
        point = cast("Vector", wedge_plane().to_local_coords(end))
        assert pytest.approx(0, abs=TOLERANCE) == point.Z
        assert Face(notch).is_inside(Vector(point.X, point.Y, center.Z), TOLERANCE)


def test_foot_and_wedge_cardboards_do_not_cross(body: Solid) -> None:
    """Les cartons ne se traversent pas : la tôle est valide, d'un seul solide."""
    assert body.is_valid
    assert len(body.solids()) == 1


@pytest.mark.parametrize(
    ("x", "y"),
    [(25, 40), (15, 35), (-20, 30)],
)
def test_foot_follows_its_settings(
    x: float,
    y: float,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La position du pied se règle : sa rotation et son angle s'en déduisent."""
    for name, value in (("x", x), ("y", y)):
        monkeypatch.setattr(c.merit_profile.foot, name, value)
    check_foot(max(base().solids(), key=lambda s: s.volume))


def test_foot_pose_puts_the_tab_at_the_notch_position(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La pose du pied amène le tenon à `wedge.notch_position`, centré sur le cale-pied."""
    monkeypatch.setattr(c.merit_profile.wedge, "notch_position", 35)
    monkeypatch.setattr(c.merit_profile.foot, "x", 22)
    monkeypatch.setattr(c.merit_profile.foot, "y", 35)
    assert pytest.approx((35, 0), abs=TOLERANCE) == junction().point
    pose = foot_pose()
    assert pose.rotation > 0
    assert 90 < pose.angle < 180


def test_foot_window_stays_within_the_dials() -> None:
    """Le haut de la fenêtre du pied est dans le diamètre des cadrans, loin du bord."""
    radius = c.construction.fillet.large
    assert window_reach() <= u.dial_radius
    assert window_reach() <= top_arc_radius() - EDGE_MARGIN
    assert window_reach() <= window_limit()

    # Le point le plus loin du rivet, cherché sur les arcs des 2 coins du bout
    farthest = 0.0
    for corner in window_corners():
        cx, cy = corner.center
        first = atan2(corner.start[1] - cy, corner.start[0] - cx)
        last = atan2(corner.end[1] - cy, corner.end[0] - cx)
        sweep = (last - first + pi) % (2 * pi) - pi
        for step in range(101):
            t = first + sweep * step / 100
            farthest = max(farthest, hypot(cx + radius * cos(t), cy + radius * sin(t)))
    assert window_reach() == pytest.approx(farthest, abs=0.01)


def test_foot_window_end_follows_the_tab_edge() -> None:
    """Le bout de la fenêtre est parallèle au bord du bout du tenon, et le touche."""
    half = c.merit_profile.foot.width / 2
    along, across = junction().line
    # Le bout est en biais, parallèle à la droite de croisement : pas à angle droit
    slope = (window_end_height(half) - window_end_height(-half)) / (2 * half)
    assert abs(slope) > 0.1
    assert slope == pytest.approx(along / across, abs=1e-9)
    # Les 2 coins arrondis sont à des hauteurs différentes
    low, high = window_corners()
    assert abs(low.vertex[0] - high.vertex[0]) + abs(low.vertex[1] - high.vertex[1]) > 1
    # Il passe par les 2 coins du bout du tenon, plus ce que le pli consomme
    _, tab = foot_points()
    for x, across in tab[2:]:
        assert window_end_height(across) == pytest.approx(x + foot_allowance(), abs=1e-6)
    assert window_height() >= foot_length() + foot_allowance() - 1e-6


def test_foot_window_beyond_the_dials_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Une fenêtre qui dépasse du diamètre des cadrans est refusée, avec sa distance."""
    monkeypatch.setattr(c.merit_profile.foot, "y", 10)
    with pytest.raises(ValueError, match="cadrans"):
        base()


def test_foot_that_misses_the_notch_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un pied dont le tenon ne tombe pas dans le cale-pied est refusé, avec sa position."""
    monkeypatch.setattr(c.merit_profile.wedge, "notch_position", 49)
    with pytest.raises(ValueError, match="encoche"):
        junction()


def test_foot_window_too_close_to_the_card_edge_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un arc de carton trop mince au-dessus de la fenêtre du pied est refusé."""
    monkeypatch.setattr(foot_module, "EDGE_MARGIN", 30)
    with pytest.raises(ValueError, match="bord"):
        base()


@pytest.mark.parametrize("plane", ["front", "back"])
def test_silhouette_is_symmetric_at_the_bottom_sides(body: Solid, plane: str) -> None:
    """Chaque panneau a la même découpe oblique en bas, à gauche et à droite."""
    middle = wrap_outer_y() if plane == "front" else u.base_back
    slope = tan(radians(c.merit_profile.dials.cut_angle))
    half = c.merit_profile.display_stand.width / 2
    ends = {}
    for side in (-1, 1):
        lines = [
            e
            for e in body.edges()
            if e.geom_type == GeomType.LINE
            and pytest.approx(middle, abs=TOLERANCE) == e.center().Y
            and side * e.center().X > u.disc_radius
            and -u.disc_radius > e.center().Z
            and abs(e.end_point().Z - e.start_point().Z)
            == pytest.approx(slope * abs(e.end_point().X - e.start_point().X), abs=0.05)
        ]
        assert lines, f"découpe oblique introuvable du côté {side}"
        ends[side] = max(lines, key=lambda e: abs(e.center().X))
    # Le bout de la découpe, au pied du côté du présentoir, est au niveau de celui de
    # gauche du panneau arrière, que l'arrondi écarte d'au plus 2 `fillet.large`
    right = ends[1].bounding_box()
    assert half - 2 * c.construction.fillet.large < right.max.X <= half + TOLERANCE
    assert (
        pytest.approx(
            tab_line_end()[1],
            abs=2 * c.construction.fillet.large,
        )
        == right.min.Z
    )
