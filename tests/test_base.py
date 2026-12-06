"""Vérifie la forme du présentoir : pied, rabat, tenons et dents."""

from datetime import date
from math import asin, atan2, cos, degrees, hypot, pi, radians, sin, sqrt, tan
from typing import cast

import pytest
from build123d import *

from kijuma import config as c
from kijuma import foot as foot_module
from kijuma import utils as u
from kijuma.base import base
from kijuma.dial import tab_start
from kijuma.foot import (
    EDGE_MARGIN,
    foot_axes,
    foot_length,
    foot_plane,
    foot_points,
    foot_pose,
    foot_position,
    junction,
    notch_length,
    notch_round,
    window_height,
    window_limit,
    window_reach,
)
from kijuma.layout import tab_line_end, tab_line_start, top_arc_radius
from kijuma.strips import Strip, corner_strip, corner_strips, strip_length, strips
from kijuma.wedge import (
    wedge_angle,
    wedge_hinge_z,
    wedge_length,
    wedge_plane,
)
from kijuma.wrap import (
    back_outer_plane,
    back_sheet_strokes,
    back_strokes,
    back_text,
    stand_engraving,
    wrap_arc_slit,
    wrap_arc_start,
    wrap_corner_marks,
    wrap_lines,
    wrap_slits,
    wrap_tab_direction,
    wrap_tab_edge,
    wrap_tab_gap,
    wrap_tab_hinge,
    wrap_tab_limits,
    wrap_tab_out,
)

TOLERANCE = 0.01  # mm ou degrés
FLAT_NORMAL = 0.99  # composante minimale de la normale d'une face orientée selon X


@pytest.fixture(scope="module")
def body() -> Solid:
    """Retourne le corps du présentoir, construit une fois avec la configuration."""
    return max(base().solids(), key=lambda s: s.volume)


def wrap_arc_end() -> tuple[float, float]:
    """Retourne le bas de l'arc : le cercle de la gravure, sur la droite de la charnière."""
    # L'arc descend le long du cercle, jusqu'au bord du rabat qui prolonge la charnière du
    # tenon gauche : le bord revient vers le rivet, et rencontre le cercle à `reach` de lui
    (x, y), (end_x, end_y) = wrap_tab_hinge()
    length = hypot(x - end_x, y - end_y)
    ux, uy = (x - end_x) / length, (y - end_y) / length
    along = x * ux + y * uy
    radius = u.tab_base_radius
    reach = -along - sqrt(along**2 - (x * x + y * y) + radius**2)
    return x + reach * ux, y + reach * uy


def wrap_cut_edge() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les bouts du tenon gauche, projetés sur la découpe oblique."""
    shift = c.merit_profile.strip.left_offset
    nx, ny = wrap_tab_out()
    (x1, y1), (x2, y2) = wrap_tab_edge()
    return (x1 + shift * nx, y1 + shift * ny), (x2 + shift * nx, y2 + shift * ny)


def corner_loss(radius: float) -> float:
    """Retourne l'aire que retire à un rectangle l'arrondi d'un de ses coins droits."""
    return radius**2 * (1 - pi / 4)


def leg_face(body: Solid, plane: Plane, minimum: float) -> Face:
    """Retourne la face extérieure du pied ou du cale-pied, de plan moyen `plane`."""
    outward = -plane.z_dir
    faces = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and f.normal_at().dot(outward) > FLAT_NORMAL
        # La face extérieure est à une demi-épaisseur du plan moyen, côté extérieur
        and pytest.approx(-c.materials.cardboard.thickness / 2, abs=TOLERANCE)
        == cast("Vector", plane.to_local_coords(f.center())).Z
        and f.area > minimum
    ]
    assert len(faces) == 1, "face extérieure introuvable"
    return cast("Face", plane.to_local_coords(faces[0]))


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
    half, disc = (
        c.merit_profile.display_stand.width / 2,
        c.merit_profile.dials.disc_diameter / 2,
    )
    # Le rabat part du bord droit et va vers la gauche, jusqu'au bord gauche du présentoir,
    # comme le panneau arrière : sous le tenon, il n'a pas de dépouille
    assert pytest.approx(-half, abs=TOLERANCE) == box.min.X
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
        if f.geom_type == GeomType.CYLINDER
        and -c.merit_profile.display_stand.width / 2 > f.center().Z
    ]
    # Deux plis, sur toute la largeur du panneau arrière
    assert len(bottom) >= 2  # noqa: PLR2004
    widths = [f.bounding_box().size.X for f in bottom]
    assert max(widths) == pytest.approx(c.merit_profile.display_stand.width, abs=TOLERANCE)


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
        if c.materials.rivets.diam / 2 == pytest.approx(e.radius)
        and hypot(e.arc_center.X, e.arc_center.Z) < TOLERANCE
    ]
    assert len(holes) == 1
    assert pytest.approx(0, abs=TOLERANCE) == holes[0].arc_center.X
    assert pytest.approx(0, abs=TOLERANCE) == holes[0].arc_center.Z
    assert any(
        pytest.approx(c.merit_profile.dials.disc_diameter / 2) == e.radius for e in circles
    )


def corner_fillet_centers() -> list[tuple[float, float]]:
    """Retourne les centres des arrondis du haut des arcs, et du côté droit du rabat."""
    # Le haut de l'arc : le bord de la découpe, qui part du rivet, rejoint le cercle à angle
    # droit. Le centre est à `r` sous le bord, et à `rayon - r` du rivet : ses abscisses le
    # long du bord et en dessous de lui forment un triangle rectangle.
    large = c.construction.fillet.large
    angle = radians(u.travel_margin)

    def top(radius: float) -> tuple[float, float]:
        near = sqrt((radius - large) ** 2 - large**2)
        return (
            -near * cos(angle) - large * sin(angle),
            near * sin(angle) - large * cos(angle),
        )

    # À gauche, le cercle est celui de la gravure, qui laisse les onglets accessibles. À
    # droite, c'est le diamètre des cadrans, que le panneau cache : le côté droit a le haut
    # de l'arc, son pied sur la découpe oblique, et la rencontre de celle-ci avec le côté
    radius = u.dial_radius
    left, right = top(u.tab_base_radius), top(radius)
    dx, dy = wrap_tab_direction()
    nx, ny = wrap_tab_out()
    r, half = large, c.merit_profile.display_stand.width / 2
    along = sqrt((radius + r) ** 2 - r**2)
    foot = -(along * dx + r * nx), along * dy + r * ny
    reach = (half - r - r * nx) / -dx
    side = half - r, reach * dy - r * ny
    return [left, (-right[0], right[1]), foot, side]


def band_fillet_centers() -> list[tuple[float, float]]:
    """Retourne les centres des congés de la bande, du côté sous le tenon et du pied."""
    dx, dy = wrap_tab_direction()
    nx, ny = wrap_tab_out()
    r, gap, radius = c.construction.fillet.large, wrap_tab_gap(), u.dial_radius
    # En haut, le coin est entre la découpe oblique, qui passe par le rivet, et le cercle
    # du diamètre des cadrans : le centre est à `r` de la découpe, côté matière, et à
    # `rayon - r` du rivet
    along = sqrt((radius - r) ** 2 - r**2)
    top = along * dx - r * nx, along * dy - r * ny
    # Sous le tenon, le coin est entre la charnière et le côté gauche du présentoir : le
    # centre est à `r` de l'un et de l'autre, côté matière
    x = -c.merit_profile.display_stand.width / 2 + r
    side = x, (-gap - r - x * nx) / ny
    # Au pied de la bande, le coin rentrant est entre l'arc de la gravure et la découpe
    # oblique : le centre est dans le vide, à `r` de la découpe et à `rayon + r` du rivet
    base = u.tab_base_radius
    along = sqrt((base + r) ** 2 - r**2)
    foot = along * dx + r * nx, along * dy + r * ny
    return [top, side, foot]


def strip_arcs(body: Solid) -> list[Edge]:
    """Retourne les mini arrondis du bord de l'échancrure du tenon de droite."""
    (strip,) = strips()
    reach = u.notch_half(strip.width) + c.construction.fillet.light * 2
    return [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(c.construction.fillet.light, abs=TOLERANCE) == e.radius
        and hypot(e.arc_center.X - strip.center[0], e.arc_center.Z - strip.center[1])
        < reach + abs(strip.depth) + c.construction.fillet.light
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
            pytest.approx(r, abs=TOLERANCE) == e.radius
            for r in (c.construction.fillet.large, c.construction.fillet.light)
        )
        # Le trou du rivet, au centre, peut avoir le même rayon que les angles
        and hypot(e.arc_center.X, e.arc_center.Z) > c.materials.rivets.diam
        and e not in notch
    ]


def by_place(point: tuple[float, float]) -> tuple[float, float]:
    """Retourne la clé de tri d'un centre, insensible au bruit de calcul."""
    return round(point[0], 1), round(point[1], 1)


def test_wrap_has_ten_rounded_corners(body: Solid) -> None:
    """Les 2 arcs, leurs pieds, la bande, son bas, le tenon et le disque sont arrondis."""
    centers = sorted(
        ((e.arc_center.X, e.arc_center.Z) for e in wrap_arcs(body)),
        key=by_place,
    )
    # Les coins rentrants du disque : à `construction.fillet.light` au-dessus des bords de
    # la découpe
    small = c.construction.fillet.light
    gap = degrees(asin(small / (u.disc_radius + small)))
    disc = [
        u.polar_point(u.disc_radius + small, angle)
        for angle in (u.travel_margin + gap, 180 - u.travel_margin - gap)
    ]
    expected = sorted(
        [*disc, *band_fillet_centers(), *corner_fillet_centers()],
        key=by_place,
    )
    # Il reste l'arrondi du bas de la bande : son centre est à `rayon + r` du rivet
    rest = [
        center
        for center in centers
        if all(
            hypot(center[0] - target[0], center[1] - target[1]) > TOLERANCE
            for target in expected
        )
    ]
    assert len(centers) == len(expected) + 1
    assert len(rest) == 1
    assert hypot(*rest[0]) == pytest.approx(
        u.dial_radius + c.construction.fillet.large,
        abs=TOLERANCE,
    )


def test_wrap_left_edge_follows_the_dial_engraving_circle(body: Solid) -> None:
    """La découpe rejoint le cercle de la gravure des cadrans, puis l'arc descend."""
    radius = u.tab_base_radius
    (x1, z1), (x2, z2) = wrap_arc_start(), wrap_arc_end()
    assert hypot(x1, z1) == pytest.approx(radius)
    assert hypot(x2, z2) == pytest.approx(radius)
    assert z1 == pytest.approx(u.cut_height(x1))  # sur le bord de la découpe en V
    # Il rejoint la droite de la charnière du tenon, qu'il prolonge vers le rivet
    (hx1, hz1), (hx2, hz2) = wrap_tab_hinge()
    cross = (x2 - hx1) * (hz2 - hz1) - (z2 - hz1) * (hx2 - hx1)
    assert cross / hypot(hx2 - hx1, hz2 - hz1) == pytest.approx(0, abs=TOLERANCE)

    # L'arc est centré sur le rivet, comme la gravure : le rabat ne s'en écarte jamais
    arcs = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(radius, abs=TOLERANCE) == e.radius
        and e.center().X < 0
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
    assert far == pytest.approx(
        sqrt((radius - c.construction.fillet.large) ** 2 - c.construction.fillet.large**2),
        abs=TOLERANCE,
    )


def test_wrap_circular_slit_is_a_line_with_vertical_tails(body: Solid) -> None:
    """La fente circulaire est un trait : l'arc et 2 queues verticales vers le bas."""
    slit = wrap_arc_slit()
    assert not slit.is_closed
    arcs = [e for e in slit.edges() if e.geom_type == GeomType.CIRCLE]
    tails = [e for e in slit.edges() if e.geom_type == GeomType.LINE]
    assert len(arcs) == 1
    assert arcs[0].radius == pytest.approx(c.merit_profile.dipstick_slots.diameter / 2)
    assert len(tails) == 2  # noqa: PLR2004 - un par bout

    # Chaque queue part d'un bout de l'arc, à la verticale, vers le bas
    ring = c.merit_profile.dipstick_slots.diameter / 2
    ends = 0, 180  # l'arc est un demi-cercle, centré vers le haut
    expected = sorted((ring * cos(radians(a)), ring * sin(radians(a))) for a in ends)
    for tail, target in zip(
        sorted(tails, key=lambda t: t.center().X),
        expected,
        strict=True,
    ):
        top, bottom = sorted((tail.start_point(), tail.end_point()), key=lambda p: -p.Y)
        assert tail.length == pytest.approx(c.merit_profile.dipstick_slots.tail)
        assert pytest.approx(top.X, abs=TOLERANCE) == bottom.X
        assert pytest.approx(target, abs=TOLERANCE) == (top.X, top.Y)

    # Sans épaisseur, la fente n'évide pas le panneau : il n'a pas de bout arrondi de fente
    holes = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(1, abs=TOLERANCE) == e.radius
    ]
    assert not holes


def test_wrap_horizontal_slits_have_their_own_width() -> None:
    """Chaque fente horizontale a sa largeur, centrée sur le rivet."""
    slots = c.merit_profile.proposal_slots
    middle = -c.merit_profile.display_stand.width / 2 + slots.y
    for slit, side in zip(wrap_slits(), (-1, 1), strict=True):
        box = slit.bounding_box()
        assert pytest.approx(slots.width, abs=TOLERANCE) == box.size.X
        assert pytest.approx(0, abs=TOLERANCE) == box.center().X
        # Le trait est à la moitié de l'écart du milieu, et l'arc va vers le centre
        edge = middle + side * slots.spacing / 2
        bulge = slots.arc_width / 2 - slots.arc_offset
        assert pytest.approx(bulge, abs=TOLERANCE) == box.size.Y
        assert (box.max.Y if side > 0 else box.min.Y) == pytest.approx(edge, abs=TOLERANCE)


def test_wrap_horizontal_slits_have_a_shifted_arc_and_no_fillet() -> None:
    """Chaque fente est 2 traits, 2 congés et un arc dont le centre est décalé."""
    slots = c.merit_profile.proposal_slots
    middle = -c.merit_profile.display_stand.width / 2 + slots.y
    for slit, side in zip(wrap_slits(), (-1, 1), strict=True):
        circles = [e for e in slit.edges() if e.geom_type == GeomType.CIRCLE]
        (arc,) = [e for e in circles if e.radius == pytest.approx(slots.arc_width / 2)]
        fillets = [e for e in circles if e is not arc]
        assert len(fillets) == 2  # noqa: PLR2004 - un de chaque côté de l'arc
        assert all(f.radius == pytest.approx(c.construction.fillet.large) for f in fillets)
        lines = [e for e in slit.edges() if e.geom_type == GeomType.LINE]
        assert len(lines) == 2  # noqa: PLR2004
        assert all(abs(e.start_point().Y - e.end_point().Y) < TOLERANCE for e in lines)

        # Le centre est au milieu du trait, décalé vers l'extérieur
        assert arc.radius == pytest.approx(slots.arc_width / 2)
        center = arc.arc_center
        assert pytest.approx(0, abs=TOLERANCE) == center.X
        assert pytest.approx(
            middle + side * (slots.spacing / 2 + slots.arc_offset),
            abs=0.01,
        ) == (center.Y)
        # Et l'arc dépasse du trait vers le centre du libellé
        box = arc.bounding_box()
        assert (box.min.Y if side > 0 else box.max.Y) == pytest.approx(
            middle + side * (slots.spacing / 2 + slots.arc_offset - slots.arc_width / 2),
            abs=TOLERANCE,
        )


def test_wrap_slit_arc_must_fit_the_slit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un arc plus grand que la fente, ou qui ne dépasse pas du trait, est refusé."""
    monkeypatch.setattr(c.merit_profile.proposal_slots, "arc_width", 400)
    with pytest.raises(ValueError, match="arc_width"):
        wrap_slits()
    monkeypatch.setattr(c.merit_profile.proposal_slots, "arc_width", 30)
    monkeypatch.setattr(c.merit_profile.proposal_slots, "arc_offset", 15)
    with pytest.raises(ValueError, match="arc_offset"):
        wrap_slits()


def test_wrap_lines_lie_on_both_faces_of_the_wrap(body: Solid) -> None:
    """Les fentes sont visibles en traits fins, sur les 2 faces du rabat."""
    lines = wrap_lines()
    assert len(lines.wires()) == 6  # noqa: PLR2004 - 3 fentes, 2 faces
    for wire in lines.wires():
        assert all(v.distance_to(body) < TOLERANCE for v in wire.vertices())
    # Ce sont des traits de découpe, à leur style
    assert lines.label == c.assembly.cut.label
    assert lines.color is not None
    assert tuple(lines.color) == tuple(u.rgb(c.assembly.cut.color))
    ys = {round(v.Y, 3) for v in lines.vertices()}
    assert ys == {0, round(c.materials.cardboard.thickness, 3)}


def test_wrap_horizontal_slits_are_a_single_open_line() -> None:
    """Les fentes sont de simples traits : un fil ouvert, sans épaisseur."""
    for slit in wrap_slits():
        assert not slit.is_closed
        assert len(slit.edges()) == 5  # noqa: PLR2004 - 2 traits, 2 congés, 1 arc


def test_tab_hinge_extends_the_last_dial_engraving_line(body: Solid) -> None:
    """Le tenon gauche prolonge le trait de gravure à gauche du dernier cadran, radial."""
    (x1, z1), (x2, z2) = wrap_tab_hinge()
    edges = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and hypot(e.center().X - (x1 + x2) / 2, e.center().Z - (z1 + z2) / 2) < TOLERANCE
    ]
    assert edges, "charnière du tenon introuvable"
    assert edges[0].length == pytest.approx(c.merit_profile.strip.left_width, abs=TOLERANCE)
    direction = edges[0].position_at(1) - edges[0].position_at(0)
    angle = abs(degrees(atan2(direction.Z, direction.X))) % 180
    # Le trait de gravure du dernier cadran, au repos, est à la fin de la zone des onglets
    assert angle == pytest.approx(
        (tab_start(len(c.materials.colored_paper.labels)) - u.travel_margin) % 180,
        abs=0.01,
    )
    # La charnière est en retrait du trait, qui passe par le rivet : du déplacement du
    # tenon, du pli et de l'épaisseur
    gap = abs(x1 * z2 - x2 * z1) / hypot(x2 - x1, z2 - z1)
    assert gap == pytest.approx(
        c.merit_profile.strip.left_offset
        + c.construction.bend.radius
        + c.materials.cardboard.thickness,
        abs=TOLERANCE,
    )


def test_tab_is_centered_between_the_last_dial_and_the_side() -> None:
    """Le tenon est centré entre le bord du cadran et le côté gauche, sur sa charnière."""
    near, far = wrap_tab_hinge()
    dx, dy = wrap_tab_direction()
    start, end = near[0] * dx + near[1] * dy, far[0] * dx + far[1] * dy
    exit_dial, side = wrap_tab_limits()
    assert start - exit_dial > 0  # ce qui reste entre le cadran et le tenon
    assert start - exit_dial == pytest.approx(side - end, abs=TOLERANCE)
    assert end - start == pytest.approx(c.merit_profile.strip.left_width, abs=TOLERANCE)
    # Le tenon est sur une parallèle au trait de gravure, qu'il ne touche pas : le cadran
    # et le côté gauche sont à la même distance de ses bouts
    assert hypot(*near) > u.dial_radius
    assert far[0] > -c.merit_profile.display_stand.width / 2


def test_tab_is_moved_from_the_cut_parallel_to_it() -> None:
    """Le tenon est à `left_offset` de la découpe oblique, sur une parallèle à elle."""
    (cx1, cy1), (cx2, cy2) = wrap_cut_edge()
    (x1, y1), (x2, y2) = wrap_tab_edge()
    length = hypot(cx2 - cx1, cy2 - cy1)
    for x, y in ((x1, y1), (x2, y2)):
        across = ((x - cx1) * (cy2 - cy1) - (y - cy1) * (cx2 - cx1)) / length
        assert abs(across) == pytest.approx(c.merit_profile.strip.left_offset)
    assert (x2 - x1) * (cy2 - cy1) - (y2 - y1) * (cx2 - cx1) == pytest.approx(0, abs=1e-6)
    # Il s'éloigne de la découpe vers la matière, c'est-à-dire à l'opposé du vide
    nx, ny = wrap_tab_out()
    assert (x1 - cx1) * nx + (y1 - cy1) * ny < 0


def test_back_panel_is_cut_on_the_left_along_the_engraving_arc(body: Solid) -> None:
    """Le panneau arrière est découpé à gauche, du cercle de la gravure jusqu'au côté."""
    half = c.merit_profile.display_stand.width / 2
    middle = u.base_back - c.materials.cardboard.thickness / 2
    # Entre les 2 bords de la découpe, horizontal en haut et radial en bas : la direction
    # moyenne, au-delà du cercle
    top = (-1, 0)
    x, z = tab_line_start()
    bottom = x / hypot(x, z), z / hypot(x, z)
    mean = top[0] + bottom[0], top[1] + bottom[1]
    scale = (u.tab_base_radius + half) / 2 / hypot(*mean)
    assert not body.is_inside(Vector(mean[0] * scale, middle, mean[1] * scale))
    # En deçà du cercle de la gravure, comme au-dessus de la découpe, il y a de la matière
    inner = (u.tab_base_radius - 2) / hypot(*mean)
    assert body.is_inside(Vector(mean[0] * inner, middle, mean[1] * inner))
    assert body.is_inside(Vector(-half + 5, middle, 15))
    # Le bord haut est horizontal, à `window_margin` sous la découpe en V au côté du
    # panneau : de la matière juste au-dessus, rien dessous
    level = u.cut_height(half) - c.merit_profile.display_stand.window_margin
    edge = -(u.tab_base_radius + half) / 2
    assert body.is_inside(Vector(edge, middle, level + 1))
    assert not body.is_inside(Vector(edge, middle, level - 1))
    # Sous le tenon, le panneau arrière est plein
    assert body.is_inside(Vector(-half + 5, middle, -half + 5))


def test_wrap_edge_goes_down_vertically_from_the_tab_to_the_bottom(body: Solid) -> None:
    """Sous le tenon, le bord du rabat est celui du panneau arrière, jusqu'au pli du bas."""
    x = -c.merit_profile.display_stand.width / 2
    verticals = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and abs(e.position_at(0).X - x) < TOLERANCE
        and abs(e.position_at(1).X - x) < TOLERANCE
        and min(e.position_at(0).Z, e.position_at(1).Z)
        == pytest.approx(-c.merit_profile.display_stand.width / 2)
    ]
    assert verticals, "bord vertical du rabat introuvable jusqu'au bas du présentoir"


def test_base_has_a_single_strip() -> None:
    """Le tenon de droite épouse la fin de course des cadrans : l'autre est radial."""
    (strip,) = strips()
    assert strip.angle == pytest.approx(u.travel_margin)
    assert strip.width == c.merit_profile.strip.right_width
    # Son bord libre est sous le bord de la découpe en V, à `drop` perpendiculairement, à la
    # distance du rivet voulue le long de ce bord
    x, z = strip.center
    along = u.polar_point(1, u.travel_margin)
    across = -along[1], along[0]
    assert x * along[0] + z * along[1] == pytest.approx(u.base_right_strip_pos)
    assert x * across[0] + z * across[1] == pytest.approx(-u.base_right_strip_drop)


def test_wrap_tab_follows_the_cut_and_reaches_the_back_panel(body: Solid) -> None:
    """Le tenon gauche longe le bord radial du rabat et traverse le panneau arrière."""
    (x1, z1), (x2, z2) = wrap_tab_hinge()
    assert hypot(x2 - x1, z2 - z1) == pytest.approx(c.merit_profile.strip.left_width)
    middle = Vector((x1 + x2) / 2, 0, (z1 + z2) / 2)
    # Faces planes parallèles au bord radial (normale dans le plan XZ) qui bordent la
    # charnière, côté vide
    angle = radians(tab_start(len(c.materials.colored_paper.labels)) - u.travel_margin)
    walls = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and abs(f.normal_at().Y) < TOLERANCE
        and abs(abs(f.normal_at().X) - abs(sin(angle))) < TOLERANCE
        and abs(abs(f.normal_at().Z) - abs(cos(angle))) < TOLERANCE
        and hypot(f.center().X - middle.X, f.center().Z - middle.Z)
        < c.merit_profile.strip.left_width
    ]
    assert walls, "mur du tenon introuvable"
    # Le mur va du rabat jusqu'au bout du bec, qui dépasse derrière le panneau arrière, à
    # un jeu symbolique près. Il est dans le plan du bord du rabat, de part et d'autre.
    tip = u.base_back + c.merit_profile.strip.overhang - u.min_gap
    assert max(f.bounding_box().max.Y for f in walls) == pytest.approx(tip, abs=TOLERANCE)
    assert min(f.bounding_box().min.Y for f in walls) == pytest.approx(0, abs=TOLERANCE)


def strip_width_at(body: Solid, strip: Strip, depth: float) -> float:
    """Retourne la largeur du bec du tenon de droite à la profondeur `depth` (y)."""
    angle = radians(strip.angle)
    reach = c.construction.bend.radius + c.materials.cardboard.thickness / 2
    center = (
        strip.center[0] - sin(angle) * reach,
        strip.center[1] + cos(angle) * reach,
    )
    # Une tranche fine du présentoir, autour du tenon : sa largeur est celle du bec
    slab = Pos(center[0], depth, center[1]) * Box(
        2 * c.merit_profile.strip.right_width,
        0.002,
        40,
    )
    near = [
        v
        for solid in (body & slab).solids()
        for v in solid.vertices()
        # Le bec seulement, pas les rabats voisins du panneau arrière
        if hypot(v.X - center[0], v.Z - center[1]) < strip.width / 2
    ]
    along = [(v.X - center[0]) * cos(angle) + (v.Z - center[1]) * sin(angle) for v in near]
    return max(along) - min(along)


def test_strip_head_widens_in_the_window_then_narrows_behind_the_panel(body: Solid) -> None:
    """Le bec s'élargit en traversant la fenêtre, puis rétrécit derrière le panneau."""
    (strip,) = strips()
    window = strip.width - 2 * c.merit_profile.strip.stop
    barb, panel = c.merit_profile.strip.barb, u.back_front
    # Contre la face avant du panneau arrière, il a la largeur de la fenêtre
    assert strip_width_at(body, strip, panel + 0.01) == pytest.approx(window, abs=0.05)
    # Il s'élargit, à mesure qu'il avance, de `barb` sur l'épaisseur du panneau
    middle = strip_width_at(body, strip, panel + c.materials.cardboard.thickness / 2)
    assert middle == pytest.approx(window + barb / 2, abs=0.05)
    # Il est le plus large sur la face arrière
    rear = u.base_back - 0.01
    assert strip_width_at(body, strip, rear) == pytest.approx(window + barb, abs=0.05)
    # Derrière, il rétrécit de nouveau, jusqu'à la largeur de la fenêtre au bout
    behind = u.base_back + c.merit_profile.strip.overhang / 2
    assert strip_width_at(body, strip, behind) == pytest.approx(window + barb / 2, abs=0.05)
    # Les 2 angles du bout sont arrondis : tout au bout, il est un peu moins large
    tip = u.base_back + c.merit_profile.strip.overhang - 0.01
    assert strip_width_at(body, strip, tip) < window - 0.05


def test_back_text_gathers_the_project_values_and_the_date() -> None:
    """Le texte du dos suit le gabarit : description, nom, version, date, adresse."""
    version = u.project_info().version
    expected = f"Kit de jugement majoritaire\nKijuma v{version}\n"
    assert (
        back_text(date(2026, 12, 1)) == expected + "codeberg.org/lipwig/kijuma\n01/12/2026"
    )


def test_back_text_follows_the_template(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le gabarit de config donne le texte : variables entre accolades, espaces tolérés."""
    info = u.project_info()
    template = "{{title}} / {{ name }} / {{homepage}} / {{title}}"
    monkeypatch.setattr(c.merit_profile.back_text, "template", template)
    assert back_text() == f"Kijuma / {info.name} / {info.homepage} / Kijuma"
    # Sans variable, le texte est celui du gabarit
    monkeypatch.setattr(c.merit_profile.back_text, "template", "Rien à remplacer")
    assert back_text() == "Rien à remplacer"


def test_back_text_can_have_several_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un retour à la ligne du gabarit grave 2 lignes, centrées sur l'axe du présentoir."""
    one = Compound(back_strokes()).bounding_box()
    monkeypatch.setattr(
        c.merit_profile.back_text,
        "template",
        "{{title}} v{{version}}\n{{url}}",
    )
    box = Compound(back_strokes()).bounding_box()
    # Les lignes se suivent vers le bas : 2 lignes sont moins hautes que 4
    assert box.size.Y + c.merit_profile.back_text.spacing < one.size.Y
    # Elles restent centrées sur l'axe, à `back_text.height` au-dessus de l'axe des cadrans
    assert pytest.approx(0, abs=TOLERANCE) == box.center().X
    assert pytest.approx(c.merit_profile.back_text.height, abs=TOLERANCE) == box.center().Y


def test_back_text_must_fit_under_the_top_arc(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un texte qui dépasse de l'arc du haut du panneau arrière est refusé."""
    monkeypatch.setattr(c.merit_profile.back_text, "template", "x" * 200)  # trop large
    with pytest.raises(ValueError, match="trop grand"):
        back_strokes()
    monkeypatch.undo()
    monkeypatch.setattr(c.merit_profile.back_text, "height", top_arc_radius())
    with pytest.raises(ValueError, match="trop grand"):
        back_strokes()


def test_back_text_refuses_an_unknown_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Une variable inconnue du gabarit est une erreur, qui nomme la variable."""
    monkeypatch.setattr(c.merit_profile.back_text, "template", "{{title}} - {{auteur}}")
    with pytest.raises(ValueError, match="auteur"):
        back_text()


def test_back_text_is_engraved_on_the_outer_face_of_the_back_panel() -> None:
    """Le texte est sur la face extérieure du panneau arrière, en haut, lu de derrière."""
    engraving = stand_engraving()
    assert engraving.label == c.assembly.engraving.label
    assert not engraving.solids()
    # La gravure est d'un seul tenant : le texte, puis les coins de la feuille, devant
    marks = len(wrap_corner_marks())
    assert len(engraving.wires()) == len(back_strokes()) + marks
    text = Compound([w for w in engraving.wires() if w.center().Y > 1])
    assert len(text.wires()) == len(back_strokes())
    # Il est dans le plan de la face extérieure, au-dessus du rivet, au milieu
    for vertex in text.vertices():
        assert pytest.approx(u.base_back, abs=TOLERANCE) == vertex.Y
        assert vertex.Z > 0
    box = text.bounding_box()
    assert pytest.approx(0, abs=TOLERANCE) == box.center().X
    assert pytest.approx(c.merit_profile.back_text.height, abs=TOLERANCE) == box.center().Z
    assert hypot(box.max.X, box.max.Z) < top_arc_radius()


def test_corner_marks_frame_the_proposal_sheet() -> None:
    """Les 4 coins de la feuille sont des L arrondis, de `corner_size` de côté."""
    sheet = c.accessories.proposal_sheets
    middle = -c.merit_profile.display_stand.width / 2 + c.merit_profile.proposal_slots.y
    marks = wrap_corner_marks()
    assert len(marks) == 4  # noqa: PLR2004
    corners = set()
    for mark in marks:
        box = mark.bounding_box()
        assert not mark.is_closed
        assert pytest.approx(sheet.corner_size, abs=TOLERANCE) == box.size.X
        assert pytest.approx(sheet.corner_size, abs=TOLERANCE) == box.size.Y
        # 2 côtés droits, et un congé large entre eux, du coin de la feuille
        (arc,) = mark.edges().filter_by(GeomType.CIRCLE)
        assert arc.radius == pytest.approx(c.construction.fillet.large)
        assert len(mark.edges().filter_by(GeomType.LINE)) == 2  # noqa: PLR2004
        # Le coin est celui de la feuille, côté extérieur
        x = box.max.X if box.center().X > 0 else box.min.X
        y = box.max.Y if middle < box.center().Y else box.min.Y
        corners.add((round(x, 3), round(y - middle, 3)))
    half = (sheet.width / 2, sheet.height / 2)
    assert corners == {
        (round(sx * half[0], 3), round(sy * half[1], 3)) for sx in (-1, 1) for sy in (-1, 1)
    }


def test_corner_marks_are_engraved_on_the_front_face() -> None:
    """Les coins sont gravés sur la face avant du rabat, à y = 0, avec le texte du dos."""
    fronts = [w for w in stand_engraving().wires() if w.center().Y < 1]
    assert len(fronts) == len(wrap_corner_marks())
    assert all(pytest.approx(0, abs=TOLERANCE) == v.Y for w in fronts for v in w.vertices())


def test_corner_marks_must_be_longer_than_the_fillet(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un côté plus court que le congé est refusé."""
    monkeypatch.setattr(c.accessories.proposal_sheets, "corner_size", 2)
    with pytest.raises(ValueError, match="corner_size"):
        wrap_corner_marks()


def test_back_text_reads_from_behind() -> None:
    """Le texte est lisible de derrière : de gauche à droite, c'est vers -X."""
    plane = back_outer_plane()
    assert pytest.approx(-1) == plane.x_dir.X
    assert pytest.approx(1) == plane.z_dir.Y  # la face regarde vers l'arrière
    # Dans la tôle, dessinée vue de devant, le texte est retourné de gauche à droite
    flat, read = back_sheet_strokes(), back_strokes()
    for sheet, stroke in zip(flat, read, strict=True):
        assert (
            pytest.approx(
                -stroke.bounding_box().center().X,
            )
            == sheet.bounding_box().center().X
        )
        assert (
            pytest.approx(
                stroke.bounding_box().center().Y,
            )
            == sheet.bounding_box().center().Y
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


def test_front_panel_covers_the_band_beside_the_tab(body: Solid) -> None:
    """Entre le tenon et l'arc, le panneau avant monte jusqu'à la découpe oblique."""
    dx, dy = wrap_tab_direction()
    nx, ny = wrap_tab_out()
    middle = wrap_outer_y() + c.materials.cardboard.thickness / 2
    gap = wrap_tab_gap()
    exit_dial, _ = wrap_tab_limits()

    def inside(along: float, across: float) -> bool:
        """Dit s'il y a de la matière à `along` du rivet, `across` de la charnière."""
        x = along * dx - (gap - across) * nx
        z = along * dy - (gap - across) * ny
        return body.is_inside(Vector(x, middle, z))

    # Juste avant la sortie du cadran, entre la charnière et la découpe : de la matière
    assert inside(exit_dial - 2, gap / 2)
    # Juste après, le profil suit le cercle des cadrans : il n'y en a plus
    assert not inside(exit_dial + 2, gap / 2)
    # Devant le tenon, entre la charnière et la découpe, il n'y en a pas non plus
    near, far = wrap_tab_hinge()
    assert not inside(((near[0] + far[0]) * dx + (near[1] + far[1]) * dy) / 2, gap - 1)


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
    assert len(arcs) >= 4  # noqa: PLR2004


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
    assert 90 < pose.angle < 180  # noqa: PLR2004 - plié vers l'arrière, vers le cale-pied


def test_foot_window_stays_within_the_dials() -> None:
    """Le haut de la fenêtre du pied est dans le diamètre des cadrans, loin du bord."""
    foot, radius = c.merit_profile.foot, c.construction.fillet.large
    x, y = foot_position()
    assert window_reach() <= u.dial_radius
    assert window_reach() <= top_arc_radius() - EDGE_MARGIN
    assert window_reach() <= window_limit()

    # Le point le plus loin du rivet, cherché sur les arcs des 2 coins du haut de la fenêtre
    along, up = foot_axes()
    farthest = 0.0
    for side in (-1, 1):
        center = (
            x
            + side * along[0] * (foot.width / 2 - radius)
            + up[0] * (window_height() - radius),
            y
            + side * along[1] * (foot.width / 2 - radius)
            + up[1] * (window_height() - radius),
        )
        for step in range(91):
            t = radians(step)
            point = (
                center[0] + radius * (cos(t) * side * along[0] + sin(t) * up[0]),
                center[1] + radius * (cos(t) * side * along[1] + sin(t) * up[1]),
            )
            farthest = max(farthest, hypot(*point))
    assert window_reach() == pytest.approx(farthest, abs=0.01)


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
    monkeypatch.setattr(foot_module, "EDGE_MARGIN", 20)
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


def test_corner_strip_window_is_tangent_to_the_dials_and_near_the_corner() -> None:
    """La fenêtre du tenon arrière est tangentielle, à `corner_gap` du coin de l'arc."""
    strip = corner_strip()
    radius = c.construction.bend.radius
    window = c.merit_profile.strip.corner_window
    assert strip.width - 2 * c.merit_profile.strip.stop == pytest.approx(window)

    # La normale du tenon est dirigée vers le rivet, depuis son centre
    hinge = u.polar_point(1, strip.angle)
    normal = -hinge[1], hinge[0]
    x, y = strip.center
    assert x * hinge[0] + y * hinge[1] == pytest.approx(0, abs=TOLERANCE)
    reach = x * normal[0] + y * normal[1] + radius

    # Le bord proche de la fenêtre est tangent au cercle des cadrans plus le jeu...
    assert reach == pytest.approx(u.dial_radius + c.merit_profile.strip.corner_play)

    # ... et son coin le plus proche est à `corner_gap` du coin entre l'arc et la découpe
    dx, dy = wrap_tab_direction()
    corner = -dx * u.dial_radius, dy * u.dial_radius
    gaps = [
        hypot(
            normal[0] * reach + side * hinge[0] * window / 2 - corner[0],
            normal[1] * reach + side * hinge[1] * window / 2 - corner[1],
        )
        for side in (-1, 1)
    ]
    assert min(gaps) == pytest.approx(c.merit_profile.strip.corner_gap)


def test_corner_strip_passes_through_the_front_panel_and_the_base_is_valid(
    body: Solid,
) -> None:
    """Le tenon arrière est plié vers l'avant : le présentoir reste un solide valide."""
    assert body.is_valid
    assert len(base().solids()) == 1


def test_corner_strips_are_mirrored_and_both_cross_the_front_panel(body: Solid) -> None:
    """Le tenon du bas à gauche est l'image de celui de droite, et traverse l'avant."""
    right, left = corner_strips()
    assert right == corner_strip()
    assert left.center == pytest.approx((-right.center[0], right.center[1]))
    assert left.angle == pytest.approx(-right.angle)
    assert (left.depth, left.width) == (right.depth, right.width)

    # Chaque bec traverse le panneau avant, par une fenêtre : de chaque côté, le panneau
    # avant a un trou, symétrique de l'autre
    front = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == f.center().Y
        and f.normal_at().Y < -FLAT_NORMAL
    ]
    assert len(front) == 1
    holes = sorted(
        (w.bounding_box().center().X, w.bounding_box().center().Z)
        for w in front[0].inner_wires()
        if -c.merit_profile.display_stand.width / 4 > w.bounding_box().center().Z
        and abs(w.bounding_box().center().X) > c.merit_profile.display_stand.width / 4
    )
    assert len(holes) == 2  # noqa: PLR2004
    assert holes[0][0] == pytest.approx(-holes[1][0], abs=TOLERANCE)
    assert holes[0][1] == pytest.approx(holes[1][1], abs=TOLERANCE)


def test_corner_strip_hole_holds_the_flat_tab() -> None:
    """L'évidement du panneau arrière est plus long que le tenon à plat."""
    radius = c.construction.bend.radius
    flat = strip_length() + pi / 2 * (radius + c.materials.cardboard.thickness / 2)
    assert corner_strip().depth > flat


def test_notch_play_clears_the_square_corners_of_the_tab(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le jeu de l'encoche laisse passer les coins vifs du tenon dans ses coins arrondis."""
    corner = 1 - 1 / sqrt(2)
    junc = junction()
    play = (junc.length - c.merit_profile.foot.tab_width) / 2
    # Le même jeu sur la longueur et sur la largeur, juste assez pour ne pas toucher
    assert play == pytest.approx(corner * notch_round(junc.thickness))

    # `strip.notch_size` n'y change rien : il ne règle que les fenêtres des tenons
    monkeypatch.setattr(c.merit_profile.strip, "notch_size", 0.3)
    assert junction() == junc
