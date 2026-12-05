"""
Construit le modèle du présentoir du profil de mérite, qui reçoit les cadrans.

Les esquisses et pièces auxiliaires sont construites dans leur propre fonction,
puis ajoutées à base() : un constructeur imbriqué n'agit sur son parent que s'il est
créé dans la même fonction que lui.
"""

import re
from datetime import date, datetime
from math import atan2, cos, degrees, hypot, pi, radians, sin, sqrt
from typing import NamedTuple, cast

from build123d import *

from . import config as c
from . import utils as u
from .text import text_strokes

base_view_angle = len(c.merit_profile.dials.labels) * u.tab_step_angle
TIP_REACH = 0.05  # écart maximal à la hauteur du bout des tenons pour en être un coin
BISECTIONS = 60  # itérations de la dichotomie des angles du pied


def back_panel_z(sheet: BuildSheet) -> float:
    """Retourne la hauteur du panneau arrière dans la tôle (sa plus grande face)."""
    return sheet.flats().sort_by(Face.area)[-1].center().Z


def tab_line_start() -> tuple[float, float]:
    """Retourne le haut du bord du tenon gauche : le bout de l'arc des onglets."""
    # L'arrondi du coin intérieur du bout de la zone des onglets est un cercle tangent à
    # l'arc de la base des onglets et au bord radial du bout, son centre est à (rayon de la
    # base + arrondi) du centre du cadran. Il quitte le bord radial à la distance `radius`.
    inner = u.tab_base_radius
    radius = sqrt(
        (inner + c.construction.fillet.large) ** 2 - c.construction.fillet.large**2,
    )
    angle = radians(base_view_angle - u.travel_margin)
    return -radius * cos(angle), -radius * sin(angle)


def tab_line_end() -> tuple[float, float]:
    """Retourne le point où le bord du tenon gauche rejoint le côté gauche du présentoir."""
    # Le bord prolonge le trait de gravure à gauche du dernier cadran, qui est radial : il
    # passe par le centre du cadran, et descend vers la gauche jusqu'au côté
    x, y = tab_line_start()
    return -c.merit_profile.display_stand.size / 2, y * (
        c.merit_profile.display_stand.size / 2
    ) / -x


def wedge_hinge_z() -> float:
    """Retourne la hauteur du pli du cale-pied, dans le repère de la tôle."""
    return -c.merit_profile.display_stand.size / 2 + c.merit_profile.wedge.inset


def foot_notch_center() -> float:
    """Retourne la distance entre le début du pied et le centre de son encoche."""
    return (
        c.merit_profile.display_stand.size
        - c.merit_profile.foot.notch_inset
        - c.merit_profile.foot.notch_height / 2
    )


def wedge_tab_center() -> float:
    """Retourne la distance entre le début du cale-pied et le milieu de son tenon."""
    return c.merit_profile.wedge.height + c.merit_profile.wedge.tab_depth / 2


def fold_plane(center: tuple[float, float], angle: float) -> Plane:
    """
    Retourne le plan moyen d'un rabat plié vers l'arrière, autour de l'axe `center`.

    `center` est la position (y, z) de l'axe du pliage, `angle` l'angle total du rabat en
    radians : à 0, le rabat prolonge le panneau vers le haut, à 90° il part à l'horizontale,
    à 180° il le longe vers le bas. L'axe x du plan est le long du rabat, y est horizontal,
    vers la droite, et son origine est à la fin du pli, sur le plan moyen du rabat : c'est
    de là que est mesurée sa longueur, ce qui reste valable de 0° à 180°.
    """
    # `outward` est la normale extérieure du rabat
    along = 0, sin(angle), cos(angle)
    outward = 0, -cos(angle), sin(angle)
    reach = c.construction.bend.radius + c.materials.cardboard.thickness / 2
    origin = 0, center[0] + reach * outward[1], center[1] + reach * outward[2]
    return Plane(origin, x_dir=along, z_dir=tuple(-n for n in outward))


def bend_plane(top: float, angle: float) -> Plane:
    """
    Retourne le plan moyen d'un rabat plié vers l'arrière depuis un bord horizontal.

    `top` est la hauteur du bord, `angle` l'angle du pli en radians. Le centre du pliage est
    derrière la face arrière du panneau arrière, au niveau de son bord.
    """
    return fold_plane((u.base_back + c.construction.bend.radius, top), angle)


def foot_planes(bend: float) -> tuple[Plane, Plane]:
    """
    Retourne les plans moyens de la bande du pied, puis du pied, pour des plis de `bend`.

    Le pied est plié 2 fois du même angle `bend`, séparés par la bande plane de
    `merit_profile.foot.strip` : il est donc tourné de `2 * bend`. Le 2e pliage est du même
    côté que le 1er, à une épaisseur et demie de rayon du bout de la bande.
    """
    strip = bend_plane(c.merit_profile.display_stand.size / 2, bend)

    # Le centre du pliage est du côté de la normale intérieure de la bande, à `reach`
    reach = c.construction.bend.radius + c.materials.cardboard.thickness / 2
    y = strip.origin.Y + c.merit_profile.foot.strip * strip.x_dir.Y + reach * strip.z_dir.Y
    z = strip.origin.Z + c.merit_profile.foot.strip * strip.x_dir.Z + reach * strip.z_dir.Z
    return strip, fold_plane((y, z), 2 * bend)


def fold_angles() -> tuple[float, float]:
    """
    Retourne l'angle de chaque pli du pied et celui du cale-pied, en radians.

    Le milieu du tenon du cale-pied traverse le pied au centre de son encoche. Le centre de
    l'encoche est à une distance connue du pli du cale-pied, ce qui donne l'équation de
    l'angle des plis du pied, résolue par dichotomie ; celui du cale-pied s'en déduit.
    """
    # Un point à `reach` du pli, sur la normale du cale-pied, et à `along` le long de lui,
    # est à `hypot(reach, along)` du centre du pliage, dans la direction de l'angle moins
    # `atan2(reach, along)`
    reach = c.construction.bend.radius + c.materials.cardboard.thickness / 2
    wedge = wedge_tab_center()
    hinge = u.base_back + c.construction.bend.radius, wedge_hinge_z()

    def notch(bend: float) -> tuple[float, float]:
        """Retourne la position (y, z) du centre de l'encoche, par rapport au pli."""
        local = Vector(foot_notch_center(), 0, 0)
        point = cast("Vector", foot_planes(bend)[1].from_local_coords(local))
        return point.Y - hinge[0], point.Z - hinge[1]

    def error(bend: float) -> float:
        return hypot(*notch(bend)) - hypot(reach, wedge)

    # Le pied pend derrière le dos : son angle total est entre 90° et 180°
    low, high = pi / 4, pi / 2
    if error(low) * error(high) > 0:
        msg = "Le tenon du cale-pied ne peut pas traverser l'encoche du pied"
        raise ValueError(msg)
    for _ in range(BISECTIONS):
        middle = (low + high) / 2
        if error(low) * error(middle) > 0:
            low = middle
        else:
            high = middle
    bend = (low + high) / 2
    y, z = notch(bend)
    return bend, atan2(y, z) + atan2(reach, wedge)


def foot_plane() -> Plane:
    """Retourne le plan moyen du pied : x le long du pied, y horizontal, vers la droite."""
    return foot_planes(fold_angles()[0])[1]


def wedge_plane() -> Plane:
    """Retourne le plan moyen du cale-pied : x le long du cale-pied, y horizontal."""
    return bend_plane(wedge_hinge_z(), fold_angles()[1])


def pick_vertex(sketch: BuildSketch, point: tuple[float, float]) -> ShapeList[Vertex]:
    """Retourne le sommet de l'esquisse le plus proche du point (x, y), dans une liste."""
    return ShapeList([sketch.vertices().sort_by_distance((*point, 0))[0]])


def trim_foot(sheet: BuildSheet) -> None:
    """Arrondit les coins du bout du pied, puis perce le trou du rivet et l'encoche."""
    length, width = c.merit_profile.display_stand.size, c.merit_profile.foot.width
    mid = u.to_sheet(foot_plane())

    # Les 2 coins du bout, arrondis : on retire ce que l'arrondi coupe du rectangle
    with BuildSketch(mode=Mode.PRIVATE) as full:
        Rectangle(length, width, align=(Align.MIN, Align.CENTER))
    with BuildSketch(mode=Mode.PRIVATE) as kept:
        Rectangle(length, width, align=(Align.MIN, Align.CENTER))
        for side in (-1, 1):
            fillet(
                pick_vertex(kept, (length, side * width / 2)),
                c.construction.fillet.large,
            )
    u.sketch_on(sheet, mid, full.sketch - kept.sketch, Mode.SUBTRACT)

    # Le trou du rivet est à mi-hauteur du présentoir : à la moitié de sa hauteur depuis le
    # pli. L'encoche horizontale, en bas du pied, a de petits arrondis.
    with BuildSketch(mode=Mode.PRIVATE) as hole, Locations((length / 2, 0)):
        Circle(c.merit_profile.foot.hole_diam / 2)
    u.sketch_on(sheet, mid, hole.sketch, Mode.SUBTRACT)
    with BuildSketch(mode=Mode.PRIVATE) as notch, Locations((foot_notch_center(), 0)):
        Rectangle(c.merit_profile.foot.notch_height, c.merit_profile.foot.notch_width)
        fillet(notch.vertices(), c.construction.fillet.light)
    u.sketch_on(sheet, mid, notch.sketch, Mode.SUBTRACT)


def fold_foot(sheet: BuildSheet) -> None:
    """
    Plie le haut du panneau arrière, au-dessus du rivet, vers l'arrière : le pied.

    Il est plié en 2 fois, du même angle : une bande plane de `merit_profile.foot.strip`
    les sépare.
    """
    target = 0, c.merit_profile.display_stand.size / 2, back_panel_z(sheet)
    edge = sheet.rims().filter_by(Axis.X).sort_by_distance(target)[0]

    # Le pli ne garde que la largeur du pied, centrée sur le rivet
    gap = (edge.length - c.merit_profile.foot.width) / 2
    bend = degrees(fold_angles()[0])
    flange(
        edge,
        c.merit_profile.foot.strip,
        bend,
        gaps=(gap, gap),
        length_from=LengthFrom.TANGENT,
    )

    # Le 2e pli part du bout de la bande, dont le bord est dans le plan de son bout
    strip, _ = foot_planes(fold_angles()[0])
    end = strip.origin + strip.x_dir * c.merit_profile.foot.strip
    edge = sheet.rims().filter_by(Axis.X).sort_by_distance(u.to_sheet(Plane(end)).origin)[0]
    flange(edge, c.merit_profile.display_stand.size, bend, length_from=LengthFrom.TANGENT)
    trim_foot(sheet)


def wedge_length() -> float:
    """Retourne la longueur du cale-pied, de la fin de son pli au bout de son tenon."""
    return c.merit_profile.wedge.height + c.merit_profile.wedge.tab_depth


def cut_wedge(sheet: BuildSheet) -> None:
    """Découpe en U du cale-pied, en bas du panneau arrière : son pli en est le bas."""
    # À plat, le cale-pied est un peu plus long : le pli en consomme une partie
    allowance = fold_angles()[1] * (
        c.construction.bend.radius + c.materials.cardboard.thickness / 2
    )
    width, height = c.merit_profile.wedge.width, wedge_length() + allowance
    with (
        BuildSketch(mode=Mode.PRIVATE) as window,
        Locations((0, wedge_hinge_z() + height / 2)),
    ):
        Rectangle(width, height)
    z = back_panel_z(sheet)
    u.sketch_on(sheet, Plane((0, 0, z)), window.sketch, Mode.SUBTRACT)

    # Congés des 2 coins du haut de la découpe en U
    for side in (-1, 1):
        point = side * width / 2, wedge_hinge_z() + height, z
        vertex = sheet.vertices().sort_by_distance(point)[0]
        fillet([vertex], c.construction.fillet.large)


def trim_wedge(sheet: BuildSheet) -> None:
    """Taille le tenon au bout du cale-pied, et arrondit ses coins."""
    body, depth = c.merit_profile.wedge.height, c.merit_profile.wedge.tab_depth
    width, tab = c.merit_profile.wedge.width, c.merit_profile.wedge.tab_width

    # Le cale-pied est large de `width`, sauf son tenon, de `tab`. Les coins du bout du
    # corps ont l'arrondi des angles, ceux du tenon et ses épaulements de petits arrondis.
    with BuildSketch(mode=Mode.PRIVATE) as full:
        Rectangle(body + depth, width, align=(Align.MIN, Align.CENTER))
    with BuildSketch(mode=Mode.PRIVATE) as kept:
        Rectangle(body, width, align=(Align.MIN, Align.CENTER))
        with Locations((body, 0)):
            Rectangle(depth, tab, align=(Align.MIN, Align.CENTER))
        for side in (-1, 1):
            fillet(pick_vertex(kept, (body, side * width / 2)), c.construction.fillet.large)
            fillet(pick_vertex(kept, (body, side * tab / 2)), c.construction.fillet.light)
            fillet(
                pick_vertex(kept, (body + depth, side * tab / 2)),
                c.construction.fillet.light,
            )
    mid = u.to_sheet(wedge_plane())
    u.sketch_on(sheet, mid, full.sketch - kept.sketch, Mode.SUBTRACT)


def fold_wedge(sheet: BuildSheet) -> None:
    """Plie le cale-pied vers l'arrière, depuis le bas de la découpe en U."""
    cut_wedge(sheet)
    target = 0, wedge_hinge_z(), back_panel_z(sheet)
    edge = sheet.rims().filter_by(Axis.X).sort_by_distance(target)[0]

    # La découpe n'a pas d'épaisseur : le pli a la largeur du cale-pied
    flange(
        edge,
        wedge_length(),
        degrees(fold_angles()[1]),
        length_from=LengthFrom.TANGENT,
    )
    trim_wedge(sheet)


def panel_gap() -> float:
    """Retourne la longueur plane entre les deux pliages, qui écarte les deux panneaux."""
    return (
        len(c.merit_profile.dials.labels) * u.dial_thickness
        - 2 * c.construction.bend.radius
    )


def wrap_slot_arc() -> Edge:
    """Retourne l'arc de la fente circulaire du rabat, centré vers le haut."""
    return Edge.make_circle(
        c.merit_profile.dipstick_slots.diameter / 2,
        start_angle=0,
        end_angle=180,
    )


def wrap_slot_height() -> float:
    """Retourne la hauteur de l'axe d'une fente verticale : celle du libellé."""
    return c.accessories.proposal_sheets.height


def wrap_slot_vertical(side: int) -> Wire:
    """
    Retourne le trait de la fente verticale du côté `side` (-1 gauche, 1 droite) du rabat.

    La fente n'a pas d'épaisseur : c'est un simple trait de découpe, vertical, dont chaque
    bout se recourbe d'un quart de cercle, du rayon `construction.fillet.large`, vers le
    centre, puis se prolonge de `merit_profile.proposal_slots.tail` à l'horizontale. Il a
    la hauteur de `wrap_slot_height()`. Il est donné dans le repère de l'esquisse du rabat.
    """
    radius = c.construction.fillet.large
    x = side * c.merit_profile.proposal_slots.spacing / 2
    middle = -c.merit_profile.display_stand.size / 2 + c.merit_profile.proposal_slots.height
    reach = wrap_slot_height() / 2 - radius
    inward = -side
    edges = [Edge.make_line((x, middle - reach), (x, middle + reach))]
    for sign in (-1, 1):
        z = middle + sign * reach

        # Le milieu du quart de cercle : à 45° du centre de l'arc
        offset = radius * (1 - sqrt(0.5))
        edges.append(
            Edge.make_three_point_arc(
                (x, z),
                (x + inward * offset, z + sign * radius * sqrt(0.5)),
                (x + inward * radius, z + sign * radius),
            ),
        )
        end = x + inward * (radius + c.merit_profile.proposal_slots.tail)
        edges.append(
            Edge.make_line(
                (x + inward * radius, z + sign * radius),
                (end, z + sign * radius),
            ),
        )
    return Wire(edges)


def wrap_slits() -> list[Wire]:
    """Retourne les traits des fentes verticales, dans le repère de l'esquisse du rabat."""
    return [wrap_slot_vertical(side) for side in (-1, 1)]


def wrap_arc_slit() -> Wire:
    """
    Retourne le trait de la fente circulaire, dans le repère de l'esquisse du rabat.

    La fente n'a pas d'épaisseur : c'est un simple trait de découpe, l'arc dont chaque bout
    se prolonge à la verticale vers le bas de `merit_profile.dipstick_slots.tail`.
    """
    arc = wrap_slot_arc()
    down = Vector(0, -c.merit_profile.dipstick_slots.tail, 0)
    tails = [
        Edge.make_line(end, end + down) for end in (arc.start_point(), arc.end_point())
    ]
    return Wire([arc, *tails])


def wrap_cuts() -> list[Wire]:
    """Retourne les traits des fentes du rabat : la circulaire, puis les verticales."""
    return [wrap_arc_slit(), *wrap_slits()]


def wrap_lines() -> Compound:
    """
    Retourne les fentes du rabat en traits fins, sur les 2 faces du panneau avant.

    Sans épaisseur, elles ne sont pas évidées : ce ne sont que des lignes, pour la vue.
    """
    wires = []
    for offset in (0, -c.materials.cardboard.thickness):
        location = Plane.XZ.offset(offset).location
        wires += [slit.moved(location) for slit in wrap_cuts()]
    return u.painted(Compound(wires), c.assembly.cut.label, c.assembly.cut.color)


def wrap_arc_start() -> tuple[float, float]:
    """Retourne le haut de l'arc du rabat : où la découpe en V rejoint le cercle."""
    # Le bord gauche de la découpe en V, qui part du rivet, est prolongé jusqu'au cercle de
    # la gravure des cadrans, de rayon `tab_base_radius`
    return u.polar_point(u.tab_base_radius, 180 - u.travel_margin)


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


def wrap_tab_direction() -> tuple[float, float]:
    """Retourne la direction unitaire du trait de gravure du dernier cadran, radial."""
    x, y = tab_line_start()
    return x / hypot(x, y), y / hypot(x, y)


def wrap_tab_out() -> tuple[float, float]:
    """Retourne la direction unitaire, perpendiculaire à la découpe, vers le vide."""
    dx, dy = wrap_tab_direction()
    return dy, -dx


def wrap_tab_gap() -> float:
    """Retourne l'écart de la charnière du tenon gauche à la découpe oblique."""
    # Le tenon est déplacé parallèlement à la découpe, dans la matière : son bord est à
    # `left_offset` d'elle, et la charnière, derrière, de l'arrondi du pli et de l'épaisseur
    return (
        c.merit_profile.strip.left_offset
        + c.construction.bend.radius
        + c.materials.cardboard.thickness
    )


def wrap_hinge_point(along: float) -> tuple[float, float]:
    """Retourne le point de la droite de la charnière à `along` du pied du rivet."""
    (dx, dy), (nx, ny), gap = wrap_tab_direction(), wrap_tab_out(), wrap_tab_gap()
    return along * dx - gap * nx, along * dy - gap * ny


def wrap_tab_limits() -> tuple[float, float]:
    """Retourne où la droite de la charnière sort du cadran, et où elle rejoint le côté."""
    # Mesurés depuis le pied du rivet sur la droite, qui est à `gap` du rivet
    (dx, dy), (nx, ny), gap = wrap_tab_direction(), wrap_tab_out(), wrap_tab_gap()
    half = c.merit_profile.display_stand.size / 2
    near = sqrt(u.dial_radius**2 - gap**2)
    far = min(
        (-half + gap * n) / d
        for d, n in ((dx, nx), (dy, ny))
        if d < -1e-9  # noqa: PLR2004
    )
    return near, far


def wrap_tab_hinge() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les bouts de la charnière du tenon gauche."""
    # La place disponible va du bord du cadran au côté du présentoir : le tenon est centré
    # dans cet espace, sans toucher le cadran
    near, far = wrap_tab_limits()
    width = c.merit_profile.strip.left_width
    start = near + max(0, far - near - width) / 2
    return wrap_hinge_point(start), wrap_hinge_point(start + width)


def wrap_tab_edge() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les bouts du tenon gauche, sur son bord radial."""
    # La charnière est de `rayon + épaisseur` en retrait du bord radial, l'arrondi du pli
    # et le mur du tenon étant au-delà de la charnière, côté vide
    shift = c.construction.bend.radius + c.materials.cardboard.thickness
    nx, ny = wrap_tab_out()
    (x1, y1), (x2, y2) = wrap_tab_hinge()
    return (x1 + shift * nx, y1 + shift * ny), (x2 + shift * nx, y2 + shift * ny)


def wrap_cut_edge() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les bouts du tenon gauche, projetés sur la découpe oblique."""
    shift = c.merit_profile.strip.left_offset
    nx, ny = wrap_tab_out()
    (x1, y1), (x2, y2) = wrap_tab_edge()
    return (x1 + shift * nx, y1 + shift * ny), (x2 + shift * nx, y2 + shift * ny)


def wrap_band_start() -> tuple[float, float]:
    """Retourne le bout de la bande recouverte : où la charnière sort du cadran."""
    return wrap_hinge_point(wrap_tab_limits()[0])


def front_cutter() -> Sketch:
    """
    Construit l'esquisse à retirer du carré du panneau avant, pour en faire le rabat.

    Le panneau garde la matière sous les bords de la découpe en V, avec le disque central,
    et la pointe prolongée à gauche jusqu'à la charnière du tenon gauche. À gauche, le bord
    de la découpe est prolongé jusqu'au cercle de la gravure des cadrans, que le panneau
    longe ensuite vers le bas. Les formes débordent du carré, pour ne pas longer ses bords.
    """
    half, over = c.merit_profile.display_stand.size / 2, 1
    left = half - c.merit_profile.display_stand.wrap_length
    first, second = wrap_tab_hinge()
    radius = u.tab_base_radius

    # Sous la droite de la charnière, le panneau est prolongé jusqu'à la pointe, assez dans
    # le panneau pour combler l'arrondi du coin rentrant. Cette droite prolonge la
    # charnière de part et d'autre du tenon : de l'arc au tenon, et du tenon au côté du
    # présentoir. Sous le tenon, le bord est celui du panneau arrière : le panneau descend
    # jusqu'au côté, qu'il déborde pour ne pas le longer.
    tip = left + c.construction.fillet.large + 1
    bottom, outer = -half - over, -half - over
    slope = (first[1] - second[1]) / (first[0] - second[0])
    hinge = lambda x: first[1] + slope * (x - first[0])  # noqa: E731
    with BuildSketch(mode=Mode.PRIVATE) as keep:
        # À gauche, le cercle de la gravure des cadrans : au-dessus de la droite de la
        # charnière, le rabat ne le dépasse pas. Au-dessus de la découpe en V, la matière
        # est retirée plus loin.
        Circle(radius)
        with Locations(((left + half + over) / 2, 0)):
            Rectangle(half + over - left, 2 * (half + over))
        Polygon(
            (tip, hinge(tip)),
            (outer, hinge(outer)),
            (outer, bottom),
            (tip, bottom),
            align=None,
        )

        # Entre le tenon et l'arc, le panneau monte jusqu'à la découpe oblique : la bande
        # qui sépare la charnière de la découpe recouvre le cadran. Son bout suit le
        # diamètre extérieur des cadrans, où elle s'arrête.
        nx, ny = wrap_tab_out()
        gap = wrap_tab_gap()
        sx, sy = wrap_hinge_point(wrap_tab_limits()[0] + 1)
        with BuildSketch(mode=Mode.PRIVATE) as band:
            Polygon(
                (sx, sy),
                (sx + gap * nx, sy + gap * ny),
                (0, 0),
                (-gap * nx, -gap * ny),
                align=None,
            )
            Circle(u.dial_radius, mode=Mode.INTERSECT)
        insert(band.sketch_local)

    # Sous les bords de la découpe en V : le secteur de la course, sauf le disque central
    reach = 2 * c.merit_profile.display_stand.size
    x, y = reach * cos(radians(u.travel_margin)), reach * sin(radians(u.travel_margin))
    with BuildSketch(mode=Mode.PRIVATE) as cut:
        Polygon((0, 0), (x, y), (x, reach), (-x, reach), (-x, y), align=None)
        Circle(u.disc_radius, mode=Mode.SUBTRACT)

    with BuildSketch() as sketch:
        Rectangle(
            4 * c.merit_profile.display_stand.size,
            4 * c.merit_profile.display_stand.size,
        )
        insert(keep.sketch_local, mode=Mode.SUBTRACT)
        insert(cut.sketch_local)
    return sketch.sketch_local


def front_vertex(sheet: BuildSheet, point: tuple[float, float]) -> Vertex:
    """Retourne le sommet du panneau avant le plus proche du point (x, y), de face."""
    return sheet.vertices().sort_by_distance((*point, 0))[0]


def round_front(sheet: BuildSheet) -> None:
    """Arrondit les coins du panneau avant : sa découpe, son bord droit et son disque."""
    half = c.merit_profile.display_stand.size / 2

    # Le coin haut droit, et le haut de l'arc, où la découpe en V rejoint le cercle
    for corner in [(half, u.cut_height(half)), wrap_arc_start()]:
        fillet([front_vertex(sheet, corner)], c.construction.fillet.large)

    # Les coins de la bande qui recouvre le cadran : en haut, où son bord suit le cercle
    # du diamètre des cadrans, et en bas, où elle rejoint la charnière du tenon gauche.
    # Le bord de la charnière rejoint aussi le côté du présentoir, sous le tenon.
    dx, dy = wrap_tab_direction()
    corners = [wrap_band_start(), (u.dial_radius * dx, u.dial_radius * dy)]
    corners.append(wrap_hinge_point(wrap_tab_limits()[1]))

    # Le pied de la bande, où l'arc de la gravure rejoint la découpe oblique
    corners.append((u.tab_base_radius * dx, u.tab_base_radius * dy))

    # Le bas de la bande, où le cercle du diamètre des cadrans rejoint le bord gauche
    left = half - c.merit_profile.display_stand.wrap_length
    corners.append((left, -sqrt(u.dial_radius**2 - left**2)))
    for corner in corners:
        fillet([front_vertex(sheet, corner)], c.construction.fillet.large)

    # Mini arrondis des coins rentrants, de part et d'autre du disque, où il rejoint les
    # bords de la découpe. La sélection est refaite après chaque arrondi : les sommets
    # changent.
    for side in (-1, 1):
        x, y = u.polar_point(u.disc_radius, u.travel_margin)
        fillet([front_vertex(sheet, (side * x, y))], c.construction.fillet.light)


def fold_tab(sheet: BuildSheet) -> None:
    """Plie le tenon gauche vers l'arrière, depuis la charnière radiale du panneau avant."""
    thickness, radius = c.materials.cardboard.thickness, c.construction.bend.radius
    first, second = wrap_tab_hinge()

    # La charnière est le bord libre radial : son bec traverse le panneau arrière, comme
    # celui des autres tenons
    middle = (first[0] + second[0]) / 2, (first[1] + second[1]) / 2
    edge = sheet.rims().sort_by_distance((*middle, 0))[0]
    flange(
        edge,
        strip_length(),
        -90,
        gaps=strip_fit(edge, middle, c.merit_profile.strip.left_width),
    )

    # Le mur du tenon est à `rayon + demi-épaisseur` de la charnière, côté vide
    dx, dy = second[0] - first[0], second[1] - first[1]
    norm = hypot(dx, dy)
    reach = radius + thickness / 2
    wall = middle[0] + reach * dy / norm, middle[1] - reach * dx / norm
    angle = degrees(atan2(dy, dx))
    shape_strip_head(sheet, wall, angle, c.merit_profile.strip.left_width)
    cut_strip_window(sheet, wall, angle, c.merit_profile.strip.left_width)


class Strip(NamedTuple):
    """Tenon : centre et angle de son bord libre, profondeur de l'échancrure, largeur."""

    center: tuple[float, float]
    angle: float
    depth: float
    width: float


def strips() -> list[Strip]:
    """Retourne les tenons du présentoir."""
    # Une seule, à droite : elle épouse le bord de la découpe en V, celui que longe le bord
    # plat des cadrans en fin de course. L'échancrure abaisse son bord libre de `drop` sous
    # ce bord, perpendiculairement.
    angle = u.travel_margin
    drop = u.base_right_strip_drop
    x, y = u.polar_point(u.base_right_strip_pos, angle)
    normal = -sin(radians(angle)), cos(radians(angle))
    center = x - drop * normal[0], y - drop * normal[1]
    return [Strip(center, angle, drop, c.merit_profile.strip.right_width)]


def strip_fit(edge: Edge, center: tuple[float, float], width: float) -> tuple[float, float]:
    """Retourne le retrait des deux bouts du pli, pour la largeur et la position."""
    # Le pli ne garde que la largeur voulue, centrée sur le bord libre, oblique ou non
    start, end = edge.position_at(0), edge.position_at(1)
    along = (end - start).normalized()
    offset = (Vector(*center, start.Z) - start).dot(along)
    return max(0, offset - width / 2), max(0, edge.length - offset - width / 2)


def strip_length() -> float:
    """Retourne la longueur plane d'un tenon, de son pli au bout du bec."""
    # Le bec traverse le panneau arrière et dépasse derrière de
    # `merit_profile.strip.overhang`, à un jeu symbolique près : un bout dans le plan d'une
    # autre face ferait échouer la tôle
    thickness = c.materials.cardboard.thickness
    reach = (
        c.construction.bend.radius
        + panel_gap()
        + thickness
        + c.merit_profile.strip.overhang
    )
    return reach - u.min_gap


def shape_strip_head(
    sheet: BuildSheet,
    center: tuple[float, float],
    angle: float,
    width: float,
) -> None:
    """
    Taille le bout du tenon en bec qui traverse le panneau arrière, et s'y accroche.

    Le bec est de la largeur de la fenêtre contre la face avant du panneau arrière. Il
    s'élargit de `merit_profile.strip.barb` en la traversant, ce qui le fait passer en
    force, puis rétrécit d'autant derrière la face arrière, sur le dépassement du bec.
    """
    thickness = c.materials.cardboard.thickness
    head = width - 2 * c.merit_profile.strip.stop

    # La base vient en butée sur la face avant du panneau arrière, le bec la traverse
    # Le plan du tenon : son axe x suit le tenon, à `angle` de l'axe x du
    # présentoir
    cos_a, sin_a = cos(radians(angle)), sin(radians(angle))
    mid = Plane(
        (*center, -(u.back_front + thickness / 2)),
        x_dir=(cos_a, sin_a, 0),
        z_dir=(-sin_a, cos_a, 0),
    )
    inner, outer = head / 2, width / 2 + 1
    barb = inner + c.merit_profile.strip.barb / 2

    # Dans le plan du tenon : x depuis son centre, y depuis le milieu du panneau arrière,
    # vers l'arrière. La matière retirée de chaque côté est limitée par le profil du bec :
    # étroit contre la face avant, le plus large sur la face arrière, de nouveau étroit au
    # bout. Elle dépasse du bout d'un millimètre, dans le vide.
    front, rear = -thickness / 2, thickness / 2
    tip = rear + c.merit_profile.strip.overhang
    with BuildSketch(mode=Mode.PRIVATE) as shoulders:
        for sign in (-1, 1):
            Polygon(
                (sign * outer, front),
                (sign * inner, front),
                (sign * barb, rear),
                (sign * inner, tip),
                (sign * inner, tip + 1),
                (sign * outer, tip + 1),
                align=None,
            )
    u.sketch_on(sheet, mid, shoulders.sketch, Mode.SUBTRACT)


def cut_strip_window(
    sheet: BuildSheet,
    center: tuple[float, float],
    angle: float,
    width: float,
) -> None:
    """Perce dans le panneau arrière la fenêtre où passe le bec d'un tenon."""
    back_z = back_panel_z(sheet)
    window = (width - 2 * c.merit_profile.strip.stop, c.materials.cardboard.thickness)
    with Locations((*center, back_z)):
        Rectangle(*window, rotation=angle, mode=Mode.SUBTRACT)


def cut_back_window(sheet: BuildSheet) -> None:
    """Découpe le côté gauche du panneau arrière, le long de l'arc de la gravure."""
    # La découpe est ouverte sur le côté : elle va du cercle de la gravure au bord du
    # panneau. Son bord haut est horizontal : il laisse `window_margin` de matière sous le
    # bord de la découpe en V, au côté du panneau. Son bord bas est la découpe oblique du
    # tenon gauche, radiale.
    reach = 2 * c.merit_profile.display_stand.size
    level = (
        u.cut_height(c.merit_profile.display_stand.size / 2)
        - c.merit_profile.display_stand.window_margin
    )
    x, y = tab_line_start()
    scale = reach / hypot(x, y)
    with BuildSketch(mode=Mode.PRIVATE) as window:
        Polygon((0, 0), (0, level), (-reach, level), (x * scale, y * scale), align=None)
        Circle(u.tab_base_radius, mode=Mode.SUBTRACT)
    z = back_panel_z(sheet)
    u.sketch_on(sheet, Plane((0, 0, z)), window.sketch, Mode.SUBTRACT)

    # Congés des coins des bords haut et bas : au côté du panneau, et sur le cercle de la
    # gravure. Le bord bas est radial : il rejoint le cercle à `radius` du rivet dans sa
    # direction, et le côté gauche à `tab_line_end`.
    half, radius = c.merit_profile.display_stand.size / 2, u.tab_base_radius
    dx, dy = wrap_tab_direction()
    corners = [(-half, level), (-sqrt(radius**2 - level**2), level)]
    corners += [(radius * dx, radius * dy), tab_line_end()]
    for x, y in corners:
        vertex = sheet.vertices().sort_by_distance((x, y, z))[0]
        fillet([vertex], c.construction.fillet.large)


def top_arc_radius() -> float:
    """Retourne le rayon de l'arc de cercle du haut du présentoir, centré sur le rivet."""
    return u.dial_radius + c.merit_profile.display_stand.top_arc_margin


def round_back_top(sheet: BuildSheet) -> None:
    """Arrondit les coins hauts du panneau arrière, sur un arc centré sur le rivet."""
    half = c.merit_profile.display_stand.size / 2

    # Ce qui dépasse du cercle, dans la moitié haute du panneau, et au-delà de ses bords
    with BuildSketch(mode=Mode.PRIVATE) as corners:
        with Locations((0, half)):
            Rectangle(4 * half, 2 * half)
        Circle(top_arc_radius(), mode=Mode.SUBTRACT)
    u.sketch_on(sheet, Plane((0, 0, back_panel_z(sheet))), corners.sketch, Mode.SUBTRACT)

    # Congés des quatre jonctions entre l'arc et les bords droits du panneau
    reach, z = sqrt(top_arc_radius() ** 2 - half**2), back_panel_z(sheet)
    for x, y in ((reach, half), (half, reach)):
        for side in (-1, 1):
            vertex = sheet.vertices().sort_by_distance((side * x, y, z))[0]
            fillet([vertex], c.construction.fillet.large)


def round_tips(sheet: BuildSheet) -> None:
    """Arrondit finement les 2 angles du bout de chaque tenon, derrière le panneau."""
    tip = u.base_back + c.merit_profile.strip.overhang - u.min_gap
    corners = [v for v in sheet.vertices() if abs(v.Z + tip) < TIP_REACH]
    fillet(corners, c.construction.fillet.light)


def base_sheet() -> tuple[Part, BuildSheet]:
    """
    Construit la tôle du présentoir.

    Retourne la pièce épaissie et la tôle de référence, que l'on peut déplier.
    """
    thickness, radius = c.materials.cardboard.thickness, c.construction.bend.radius

    # Longueur plane ajoutée entre les deux pliages, pour écarter les deux panneaux
    spacing = panel_gap()

    with BuildPart() as builder:
        with BuildSheet(
            Plane.XZ,
            thickness=thickness,
            bend_radius=radius,
        ) as sheet:
            with BuildSketch():
                Rectangle(
                    c.merit_profile.display_stand.size,
                    c.merit_profile.display_stand.size,
                )
            bottom = sheet.rims().group_by(Axis.Y)[0]
            if spacing:  # deux pliages à 90° avec une paroi plane entre eux
                flange(bottom, angle=-90, length=spacing)
                bottom = sheet.rims().filter_by(Axis.X).sort_by(Axis.Z)[0]
                flange(bottom, angle=-90, length=c.merit_profile.display_stand.size)

            # Le carré avant devient le rabat : découpe en V et disque, et rivet
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(front_cutter())
            round_front(sheet)
            with BuildSketch(mode=Mode.SUBTRACT):
                Circle(c.construction.rivets.diam / 2)
            with Locations(Plane(sheet.flats().sort_by(Axis.Z)[0])):
                Circle(c.construction.rivets.diam / 2, mode=Mode.SUBTRACT)
            round_back_top(sheet)
            cut_back_window(sheet)

            for center, angle, depth, width in strips():
                along = cos(radians(angle)), sin(radians(angle))
                normal = -along[1], along[0]

                # Le panneau avant est échancré pour abaisser la bande sous son bord,
                # l'échancrure dépassant d'un millimètre dans le vide
                over = 1
                notch = depth + over
                notch_pos = (
                    center[0] + normal[0] * notch / 2,
                    center[1] + normal[1] * notch / 2,
                )

                # Même largeur que l'entaille des cadrans, pour aligner les arrondis
                half = u.notch_half(width)
                with BuildSketch(mode=Mode.SUBTRACT), Locations(notch_pos):
                    Rectangle(2 * half, notch, rotation=angle)

                # Arrondis des coins du panneau qui bordent l'entrée de l'échancrure
                mouth = [
                    (
                        center[0] + normal[0] * depth + s * half * along[0],
                        center[1] + normal[1] * depth + s * half * along[1],
                    )
                    for s in (-1, 1)
                ]
                fillet(
                    u.point_vertices(sheet.vertices(), mouth),
                    c.construction.fillet.light,
                )

                # Bande pliée vers l'arrière depuis le bord libre.
                # Sa base vient en butée contre le panneau arrière, son bec traverse la
                # fenêtre de la tôle arrière, qui retient la base du tenon.
                edge = sheet.rims().sort_by_distance((*center, 0))[0]

                # Elle traverse la fenêtre du panneau arrière et dépasse derrière
                length = strip_length()
                flange(edge, length, -90, gaps=strip_fit(edge, center, width))

                reach = radius + thickness / 2
                wall = center[0] + normal[0] * reach, center[1] + normal[1] * reach
                shape_strip_head(sheet, wall, angle, width)
                cut_strip_window(sheet, wall, angle, width)

            fold_tab(sheet)
            round_tips(sheet)
            fold_wedge(sheet)
            fold_foot(sheet)
        thicken()

    return builder.part, sheet


def base() -> Part:
    """Construit la pièce correspondant au présentoir."""
    part, _ = base_sheet()
    return u.painted(part, c.materials.cardboard.label, c.materials.cardboard.color)


def foot_text(today: date | None = None) -> str:
    """
    Retourne le texte du pied, d'après le gabarit `merit_profile.foot_text.template`.

    Dans le gabarit, `{{variable}}` est remplacé par la valeur du projet : `title` (le nom
    en capitales), `name`, `version`, `date`, `description`, `homepage` ou `url` (la
    page du projet, sans son protocole). Une autre variable est une erreur.
    """
    day = (today or datetime.now().astimezone().date()).strftime(
        c.merit_profile.foot_text.date_format,
    )
    info = u.project_info()
    values = {
        "title": info.name.capitalize(),
        "name": info.name,
        "version": info.version,
        "date": day,
        "description": info.description,
        "homepage": info.homepage,
        "url": info.homepage.split("://")[-1].rstrip("/"),
    }

    def value(match: re.Match[str]) -> str:
        key = match[1]
        if key not in values:
            known = ", ".join(sorted(values))
            message = f"Variable inconnue '{key}' dans le gabarit (connues : {known})"
            raise ValueError(message)
        return values[key]

    return re.sub(r"\{\{\s*(\w+)\s*\}\}", value, c.merit_profile.foot_text.template)


def foot_strokes() -> list[Wire]:
    """
    Retourne les traits du texte du pied, dans le repère de son plan moyen.

    Le texte est perpendiculaire au pied : il est lu en travers de sa largeur, de gauche à
    droite, pied pendant, et ses lignes se suivent vers le bout. Il est centré sur l'axe
    du pied. Il est décalé vers le bout depuis le milieu du pied, où est le trou du rivet.
    """
    size, spacing = c.merit_profile.foot_text.size, c.merit_profile.foot_text.spacing
    shift = Location(
        (c.merit_profile.display_stand.size / 2 + c.merit_profile.foot_text.offset, 0, 0),
    )
    strokes = [
        stroke.rotate(Axis.Z, 90).moved(shift)
        for stroke in text_strokes(foot_text(), size, spacing)
    ]

    # Il doit tenir dans la largeur du pied, sans passer sur le trou du rivet ni sur le pli
    box = Compound(strokes).bounding_box()
    hole = c.merit_profile.foot.hole_diam / 2
    overlaps_hole = (
        c.merit_profile.display_stand.size / 2 + hole > box.min.X
        and c.merit_profile.display_stand.size / 2 - hole < box.max.X
    )
    if (
        c.merit_profile.foot.width / 2 < box.max.Y
        or -c.merit_profile.foot.width / 2 > box.min.Y
    ):
        message = f"Le texte du pied est trop large : {box.size.Y:.1f} mm pour le pied"
        raise ValueError(message)
    if overlaps_hole or c.merit_profile.display_stand.size < box.max.X or box.min.X < 0:
        message = "Le texte du pied passe sur le trou du rivet ou dépasse du pied"
        raise ValueError(message)
    return strokes


def foot_inner_plane() -> Plane:
    """Retourne le plan de la face intérieure du pied : x le long du pied, z vers le dos."""
    mid = foot_plane()
    # La face intérieure est celle qui regarde le panneau arrière : à `z_dir`, côté pli
    shift = mid.z_dir * (c.materials.cardboard.thickness / 2)
    return Plane(mid.origin + shift, x_dir=mid.x_dir, z_dir=mid.z_dir)


def foot_frame() -> Plane:
    """Retourne le plan de la face intérieure du pied, dans le repère de la tôle."""
    return u.to_sheet(foot_inner_plane())


def is_foot_inner(face: Face) -> bool:
    """Reconnaît la face intérieure du pied dans la tôle repliée."""
    frame = foot_frame()
    return (
        face.normal_at().dot(frame.z_dir) > u.FLAT_NORMAL
        and abs(cast("Vector", frame.to_local_coords(face.center())).Z) < u.TOLERANCE
        and face.area > c.merit_profile.foot.width * c.merit_profile.display_stand.size / 2
    )


def foot_engraving() -> Compound:
    """Construit la gravure du texte sur la face intérieure du pied, lisible de ce côté."""
    return u.engrave(foot_strokes(), foot_inner_plane())
