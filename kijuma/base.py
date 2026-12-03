"""
Construit le modèle du présentoir du profil de mérite, qui reçoit les cadrans.

Les esquisses et pièces auxiliaires sont construites dans leur propre fonction,
puis ajoutées à base() : un constructeur imbriqué n'agit sur son parent que s'il est
créé dans la même fonction que lui.
"""

from datetime import date, datetime
from math import atan2, cos, degrees, hypot, radians, sin, sqrt, tan
from typing import NamedTuple

from build123d import *

from . import config as c
from . import utils as u
from .text import text_strokes

base_view_angle = len(c.dials) * u.tab_step_angle
MIN_BEND_ANGLE = 0.01  # angle minimal d'un pli, en °, car un pli de 0° est refusé


def back_panel_z(sheet: BuildSheet) -> float:
    """Retourne la hauteur du panneau arrière dans la tôle (sa plus grande face)."""
    return sheet.flats().sort_by(Face.area)[-1].center().Z


def tab_line_start() -> tuple[float, float]:
    """Retourne le haut du bord à 45° du tenon gauche : le bout de l'arc des onglets."""
    # L'arrondi du coin intérieur du bout de la zone des onglets est un cercle tangent à
    # l'arc de la base des onglets et au bord radial du bout, son centre est à (rayon de la
    # base + arrondi) du centre du cadran. Il quitte le bord radial à la distance `radius`.
    inner = u.tab_base_radius
    radius = sqrt((inner + c.fillet) ** 2 - c.fillet**2)
    angle = radians(base_view_angle - u.travel_margin)
    return -radius * cos(angle), -radius * sin(angle)


def tab_line_end() -> tuple[float, float]:
    """Retourne le point où le bord, parti à 45° du haut du bord, rejoint le côté gauche."""
    # Depuis le haut du bord, il descend vers la gauche à 45°
    x, y = tab_line_start()
    return -c.base_size / 2, y - (x + c.base_size / 2)


def support_gaps(edge: Edge, height: float) -> tuple[float, float]:
    """Retourne le retrait des bouts du pli de la jambe, pour ne garder que `height`."""
    # Le pli part du bas du bord, la hauteur est mesurée vers le haut
    start, end = edge.position_at(0).Y, edge.position_at(1).Y
    top = edge.length - height
    return (0, top) if start < end else (top, 0)


def support_angle() -> float:
    """Retourne l'angle du pli de la jambe en radians, jamais nul (0° est refusé)."""
    return radians(max(c.base_support_angle, MIN_BEND_ANGLE))


def support_fold_length() -> float:
    """Retourne la longueur verticale du pli : la largeur de la jambe, vue de biais."""
    return c.base_support_height / cos(radians(c.base_support_tilt))


def support_plane() -> Plane:
    """Retourne le plan moyen de la jambe : x le long de la jambe, y vertical."""
    thickness, radius = c.cardboard_thickness, c.bend_radius
    angle = support_angle()

    # La jambe s'éloigne du panneau dans la direction `along`, `outward` est sa normale
    # extérieure. Le centre du pliage est derrière la face arrière du panneau arrière.
    along = -cos(angle), sin(angle)
    outward = -sin(angle), -cos(angle)
    center = -c.base_size / 2, u.base_back + radius

    # L'origine est à la fin du pli, sur le plan moyen de la jambe : c'est de là que
    # est mesurée la longueur de la jambe, ce qui reste valable de 0° à 180°.
    x = center[0] + (radius + thickness / 2) * outward[0]
    y = center[1] + (radius + thickness / 2) * outward[1]
    return Plane((x, y, 0), x_dir=(*along, 0), z_dir=(-outward[0], -outward[1], 0))


def trim_support(sheet: BuildSheet) -> None:
    """Taille la jambe en parallélogramme au bout carré, aux coins arrondis."""
    # Posé sur sa jambe, le présentoir est incliné de `tilt` vers l'arrière : le bas de
    # la jambe est alors horizontal. Dans le modèle (qui ne pivote pas), il monte donc vers
    # l'arrière, de `tilt` mesuré dans le plan de la jambe, quel que soit son angle de pli.
    # La jambe est large de `width` entre le bas et le haut, la longueur du bas est `length`
    # le long de la jambe, et le bout est perpendiculaire au bas et au haut. Le côté du
    # panneau, vertical, est donc plus long que `width`.
    width, length = c.base_support_height, c.base_support_length
    fold = support_fold_length()
    tilt = radians(c.base_support_tilt)
    slope = tan(tilt)  # montée par longueur de jambe
    bottom = -c.base_size / 2

    # Coins du bout : le haut est à la distance perpendiculaire `width`
    far_bottom = length, bottom + length * slope
    far_top = far_bottom[0] - width * sin(tilt), far_bottom[1] + width * cos(tilt)
    with BuildSketch(mode=Mode.PRIVATE) as outline:
        Polygon((0, bottom), far_bottom, far_top, (0, bottom + fold), align=None)
        fillet(outline.vertices().sort_by(Axis.X)[-2:], c.fillet)
    with (
        BuildSketch(mode=Mode.PRIVATE) as flange_face,
        Locations((length / 2, bottom + fold / 2)),
    ):
        Rectangle(length, fold)

    # Le pli ne fait que la hauteur du côté du panneau : la jambe est d'abord un
    # rectangle, que l'on rogne en bas et que l'on complète en haut pour en faire le
    # parallélogramme
    mid = u.to_sheet(support_plane())
    u.sketch_on(sheet, mid, flange_face.sketch - outline.sketch, Mode.SUBTRACT)
    u.sketch_on(sheet, mid, outline.sketch - flange_face.sketch)


def fold_support(sheet: BuildSheet) -> None:
    """Plie le bord gauche du panneau arrière, vu de face, vers l'arrière."""
    target = -c.base_size / 2, 0, back_panel_z(sheet)
    edge = sheet.rims().filter_by(Axis.Y).sort_by_distance(target)[0]
    gaps = support_gaps(edge, support_fold_length())
    flange(
        edge,
        c.base_support_length,
        degrees(support_angle()),
        gaps=gaps,
        length_from=LengthFrom.TANGENT,
    )
    trim_support(sheet)


def panel_gap() -> float:
    """Retourne la longueur plane entre les deux pliages, qui écarte les deux panneaux."""
    return len(c.dials) * u.dial_thickness - 2 * c.bend_radius


def wrap_slot_arc() -> Edge:
    """Retourne l'axe de la fente circulaire du rabat : un arc centré vers le haut."""
    angle = c.base_wrap_slot_arc_angle
    return Edge.make_circle(
        c.base_wrap_slot_arc_diam / 2,
        start_angle=90 - angle / 2,
        end_angle=90 + angle / 2,
    )


def wrap_slot_height() -> float:
    """Retourne la hauteur de l'axe d'une fente verticale : celle du libellé."""
    return c.proposal_size[1]


def wrap_slot_vertical(side: int) -> Wire:
    """
    Retourne le trait de la fente verticale du côté `side` (-1 gauche, 1 droite) du rabat.

    La fente n'a pas d'épaisseur : c'est un simple trait de découpe, vertical, dont chaque
    bout se recourbe d'un quart de cercle, du rayon `fillet`, vers le centre, puis se
    prolonge de `base_wrap_slot_v_tail` à l'horizontale. Il a la hauteur de
    `wrap_slot_height()`. Il est donné dans le repère de l'esquisse du rabat.
    """
    radius = c.fillet
    x = side * c.base_wrap_slot_spacing / 2
    middle = -c.base_size / 2 + c.base_wrap_slot_v_height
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
        end = x + inward * (radius + c.base_wrap_slot_v_tail)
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


def wrap_lines() -> Compound:
    """
    Retourne les fentes verticales en traits fins, sur les 2 faces du panneau avant.

    Sans épaisseur, elles ne sont pas évidées : ce ne sont que des lignes, pour la vue.
    """
    wires = []
    for offset in (0, -c.cardboard_thickness):
        location = Plane.XZ.offset(offset).location
        wires += [slit.moved(location) for slit in wrap_slits()]
    return u.painted(Compound(wires), c.cut_line)


def wrap_arc_start() -> tuple[float, float]:
    """Retourne le haut de l'arc du rabat : où la découpe en V rejoint le cercle."""
    # Le bord gauche de la découpe en V, qui part du rivet, est prolongé jusqu'au cercle de
    # la gravure des cadrans, de rayon `tab_base_radius`
    return u.polar_point(u.tab_base_radius, 180 - u.travel_margin)


def wrap_arc_end() -> tuple[float, float]:
    """Retourne le bas de l'arc : le cercle de la gravure, à la hauteur du pied du tenon."""
    # L'arc descend le long du cercle, jusqu'au bord qui mène à la charnière du tenon gauche
    z = wrap_tab_hinge()[0][1]
    return -sqrt(u.tab_base_radius**2 - z**2), z


def wrap_tab_edge() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les bouts du tenon gauche, sur le bord à 45°."""
    # Le tenon est au milieu du bord à 45°, qui va de `tab_line_start` au côté gauche
    (x, y), (end_x, end_y) = tab_line_start(), tab_line_end()
    length = hypot(end_x - x, end_y - y)
    ux, uy = (end_x - x) / length, (end_y - y) / length
    near, far = (
        (length - c.base_left_strip_width) / 2,
        (length + c.base_left_strip_width) / 2,
    )
    return (x + near * ux, y + near * uy), (x + far * ux, y + far * uy)


def wrap_tab_out() -> tuple[float, float]:
    """Retourne la direction unitaire, perpendiculaire au bord à 45°, vers le vide."""
    (x1, y1), (x2, y2) = wrap_tab_edge()
    length = hypot(x2 - x1, y2 - y1)
    return (y2 - y1) / length, -(x2 - x1) / length


def wrap_tab_hinge() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les bouts de la charnière du tenon gauche."""
    # La charnière est de `rayon + épaisseur` en retrait du bord à 45°, l'arrondi du pli
    # et le mur du tenon étant au-delà de la charnière, côté vide
    shift = c.bend_radius + c.cardboard_thickness
    nx, ny = wrap_tab_out()
    (x1, y1), (x2, y2) = wrap_tab_edge()
    return (x1 - shift * nx, y1 - shift * ny), (x2 - shift * nx, y2 - shift * ny)


def front_cutter() -> Sketch:
    """
    Construit l'esquisse à retirer du carré du panneau avant, pour en faire le rabat.

    Le panneau garde la matière sous les bords de la découpe en V, avec le disque central,
    et la pointe prolongée à gauche jusqu'à la charnière du tenon gauche. À gauche, le bord
    de la découpe est prolongé jusqu'au cercle de la gravure des cadrans, que le panneau
    longe ensuite vers le bas. Les formes débordent du carré, pour ne pas longer ses bords.
    """
    half, over = c.base_size / 2, 1
    left = half - c.base_wrap_length
    first, second = wrap_tab_hinge()
    radius = u.tab_base_radius

    # La pointe est prolongée jusqu'à la charnière, assez dans le panneau pour combler
    # l'arrondi du coin rentrant. Sous le tenon, le bord descend à la verticale.
    tip = left + c.fillet + 1
    bottom = -half - over
    # À gauche, le cercle de la gravure des cadrans, jusqu'à la hauteur du pied du tenon.
    # Au-dessus de la découpe en V, la matière est retirée plus loin.
    with BuildSketch(mode=Mode.PRIVATE) as arc:
        Circle(radius)
        with Locations((0, first[1] - half)):
            Rectangle(4 * half, 2 * half, mode=Mode.SUBTRACT)

    with BuildSketch(mode=Mode.PRIVATE) as keep:
        insert(arc.sketch_local)
        with Locations(((left + half + over) / 2, 0)):
            Rectangle(half + over - left, 2 * (half + over))
        Polygon(
            (tip, first[1]),
            first,
            second,
            (second[0], bottom),
            (tip, bottom),
            align=None,
        )

    # Sous les bords de la découpe en V : le secteur de la course, sauf le disque central
    reach = 2 * c.base_size
    x, y = reach * cos(radians(u.travel_margin)), reach * sin(radians(u.travel_margin))
    with BuildSketch(mode=Mode.PRIVATE) as cut:
        Polygon((0, 0), (x, y), (x, reach), (-x, reach), (-x, y), align=None)
        Circle(u.disc_radius, mode=Mode.SUBTRACT)

    with BuildSketch() as sketch:
        Rectangle(4 * c.base_size, 4 * c.base_size)
        insert(keep.sketch_local, mode=Mode.SUBTRACT)
        insert(cut.sketch_local)
    return sketch.sketch_local


def front_vertex(sheet: BuildSheet, point: tuple[float, float]) -> Vertex:
    """Retourne le sommet du panneau avant le plus proche du point (x, y), de face."""
    return sheet.vertices().sort_by_distance((*point, 0))[0]


def round_front(sheet: BuildSheet) -> None:
    """Arrondit les coins du panneau avant : sa découpe, son bord droit et son disque."""
    half = c.base_size / 2

    # Le coin haut droit, et le haut de l'arc, où la découpe en V rejoint le cercle
    for corner in [(half, u.cut_height(half)), wrap_arc_start()]:
        fillet([front_vertex(sheet, corner)], c.fillet)

    # Le coin rentrant au bas de l'arc, où il rejoint le bord de la pointe, au-dessus du
    # tenon. Ce bord est court : l'arrondi est petit.
    fillet([front_vertex(sheet, wrap_arc_end())], c.light_fillet)

    # Mini arrondis des coins rentrants, de part et d'autre du disque, où il rejoint les
    # bords de la découpe. La sélection est refaite après chaque arrondi : les sommets
    # changent.
    for side in (-1, 1):
        x, y = u.polar_point(u.disc_radius, u.travel_margin)
        fillet([front_vertex(sheet, (side * x, y))], c.light_fillet)


def fold_tab(sheet: BuildSheet) -> None:
    """Plie le tenon gauche vers l'arrière, depuis la charnière à 45° du panneau avant."""
    thickness, radius = c.cardboard_thickness, c.bend_radius
    first, second = wrap_tab_hinge()

    # La charnière est le bord libre à 45° : son bec traverse le panneau arrière, comme
    # celui des autres tenons
    middle = (first[0] + second[0]) / 2, (first[1] + second[1]) / 2
    edge = sheet.rims().sort_by_distance((*middle, 0))[0]
    flange(edge, strip_length(), -90)

    # Le mur du tenon est à `rayon + demi-épaisseur` de la charnière, côté vide
    dx, dy = second[0] - first[0], second[1] - first[1]
    norm = hypot(dx, dy)
    reach = radius + thickness / 2
    wall = middle[0] + reach * dy / norm, middle[1] - reach * dx / norm
    angle = degrees(atan2(dy, dx))
    shape_strip_head(sheet, wall, angle, c.base_left_strip_width)
    cut_strip_window(sheet, wall, angle, c.base_left_strip_width)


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
    return [Strip(center, angle, drop, c.base_right_strip_width)]


def strip_fit(edge: Edge, center: tuple[float, float], width: float) -> tuple[float, float]:
    """Retourne le retrait des deux bouts du pli, pour la largeur et la position."""
    # Le pli ne garde que la largeur voulue, centrée sur le bord libre, oblique ou non
    start, end = edge.position_at(0), edge.position_at(1)
    along = (end - start).normalized()
    offset = (Vector(*center, start.Z) - start).dot(along)
    return max(0, offset - width / 2), max(0, edge.length - offset - width / 2)


def strip_length() -> float:
    """Retourne la longueur plane d'un tenon, de son pli au bout du bec."""
    # Le bec traverse le panneau arrière et dépasse derrière de `base_strip_overhang`, à un
    # jeu symbolique près : un bout dans le plan d'une autre face ferait échouer la tôle
    thickness = c.cardboard_thickness
    reach = c.bend_radius + panel_gap() + thickness + c.base_strip_overhang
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
    s'élargit de `base_strip_barb` en la traversant, ce qui le fait passer en force, puis
    rétrécit d'autant derrière la face arrière, sur le dépassement du bec.
    """
    thickness = c.cardboard_thickness
    head = width - 2 * c.base_strip_stop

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
    barb = inner + c.base_strip_barb / 2

    # Dans le plan du tenon : x depuis son centre, y depuis le milieu du panneau arrière,
    # vers l'arrière. La matière retirée de chaque côté est limitée par le profil du bec :
    # étroit contre la face avant, le plus large sur la face arrière, de nouveau étroit au
    # bout. Elle dépasse du bout d'un millimètre, dans le vide.
    front, rear = -thickness / 2, thickness / 2
    tip = rear + c.base_strip_overhang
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
    window = (width - 2 * c.base_strip_stop, c.cardboard_thickness)
    with Locations((*center, back_z)):
        Rectangle(*window, rotation=angle, mode=Mode.SUBTRACT)


def top_arc_radius() -> float:
    """Retourne le rayon de l'arc de cercle du haut du présentoir, centré sur le rivet."""
    return u.dial_radius + c.base_top_arc_margin


def round_back_top(sheet: BuildSheet) -> None:
    """Arrondit les coins hauts du panneau arrière, sur un arc centré sur le rivet."""
    half = c.base_size / 2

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
            fillet([vertex], c.fillet)


def base_sheet() -> tuple[Part, BuildSheet]:
    """
    Construit la tôle du présentoir.

    Retourne la pièce épaissie et la tôle de référence, que l'on peut déplier.
    """
    thickness, radius = c.cardboard_thickness, c.bend_radius

    # Longueur plane ajoutée entre les deux pliages, pour écarter les deux panneaux
    spacing = panel_gap()

    with BuildPart() as builder:
        with BuildSheet(Plane.XZ, thickness=thickness, bend_radius=radius) as sheet:
            with BuildSketch():
                Rectangle(c.base_size, c.base_size)
            bottom = sheet.rims().group_by(Axis.Y)[0]
            if spacing:  # deux pliages à 90° avec une paroi plane entre eux
                flange(bottom, angle=-90, length=spacing)
                bottom = sheet.rims().filter_by(Axis.X).sort_by(Axis.Z)[0]
                flange(bottom, angle=-90, length=c.base_size)

            # Le carré avant devient le rabat : découpe en V et disque, rivet et fente
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(front_cutter())
            round_front(sheet)
            with BuildSketch(mode=Mode.SUBTRACT):
                Circle(c.rivet_diam / 2)
                SlotCurve(wrap_slot_arc(), c.base_wrap_slot_width)
            with Locations(Plane(sheet.flats().sort_by(Axis.Z)[0])):
                Circle(c.rivet_diam / 2, mode=Mode.SUBTRACT)
            round_back_top(sheet)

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
                fillet(u.point_vertices(sheet.vertices(), mouth), c.light_fillet)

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
            fold_support(sheet)
        thicken()

    return builder.part, sheet


def base() -> Part:
    """Construit la pièce correspondant au présentoir."""
    part, _ = base_sheet()
    return u.painted(part, c.cardboard)


def back_text(today: date | None = None) -> str:
    """Retourne le texte du dos : nom, version, date, description et adresse."""
    day = (today or datetime.now().astimezone().date()).strftime(c.base_back_date_format)
    info = u.project_info()

    # L'adresse est gravée sans son protocole
    address = info.homepage.split("://")[-1].rstrip("/")
    return (
        f"{info.name.capitalize()} v{info.version} ({day}) - {info.description} - {address}"
    )


def back_strokes() -> list[Wire]:
    """Retourne les traits du texte du dos, lu de gauche à droite, centrés sur l'origine."""
    return text_strokes(back_text(), c.base_back_text_size)


def back_height() -> float:
    """Retourne la hauteur du centre du texte du dos, dans le repère de la tôle."""
    return -c.base_size / 2 + c.base_back_text_height


def back_marks() -> list[Wire]:
    """
    Retourne le texte du dos dans le repère de la tôle, pour le patron.

    Le dos est lu depuis l'arrière, où l'axe x de la tôle va vers la gauche : le texte est
    donc retourné, comme la face arrière du panneau arrière dans la tôle.
    """
    shift = Location((0, back_height(), 0))
    return [stroke.mirror(Plane.YZ).moved(shift) for stroke in back_strokes()]


def back_engraving() -> Compound:
    """Construit la gravure du texte sur le dos du panneau arrière, lisible de l'arrière."""
    # Vu de derrière (la normale vers l'arrière, +Y), la droite est vers -X
    plane = Plane((0, u.base_back, back_height()), x_dir=(-1, 0, 0), z_dir=(0, 1, 0))
    return u.engrave(back_strokes(), plane)
