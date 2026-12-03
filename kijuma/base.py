"""
Construit le modèle du présentoir du profil de mérite, qui reçoit les cadrans.

Les esquisses et pièces auxiliaires sont construites dans leur propre fonction,
puis ajoutées à base() : un constructeur imbriqué n'agit sur son parent que s'il est
créé dans la même fonction que lui.
"""

from datetime import date, datetime
from math import atan2, cos, degrees, hypot, radians, sin, sqrt, tan
from typing import NamedTuple, cast

from build123d import *

from . import config as c
from . import utils as u
from .text import stroke_face, text_strokes

base_view_angle = len(c.dials) * c.dial_tab_step
MIN_BEND_ANGLE = 0.01  # angle minimal d'un pli, en °, car un pli de 0° est refusé


def back_panel_z(sheet: BuildSheet) -> float:
    """Retourne la hauteur du panneau arrière dans la tôle (sa plus grande face)."""
    return sheet.flats().sort_by(Face.area)[-1].center().Z


def local_point(mid: Plane, point: tuple[float, float]) -> Vector:
    """Retourne, dans le repère de la tôle, le point (x, y) donné dans le plan `mid`."""
    return cast("Vector", mid.from_local_coords(point))


def fillet_near(sheet: BuildSheet, point: Vector, radius: float) -> None:
    """Arrondit le sommet de la tôle le plus proche de `point`."""
    fillet(sheet.vertices().sort_by_distance(point)[:1], radius)


def front_cutter() -> Sketch:
    """Construit l'esquisse à retirer du panneau avant : secteur de la course et disque."""
    # Le secteur est celui que balaie le bord plat des cadrans : il s'ouvre de la course,
    # centré vers le haut, et laisse de la matière dans les 2 coins de la marge
    reach = 2 * c.base_size
    x, y = reach * cos(radians(u.travel_margin)), reach * sin(radians(u.travel_margin))
    with BuildSketch() as sketch:
        Polygon((0, 0), (x, y), (x, reach), (-x, reach), (-x, y), align=None)

        Circle(u.disc_radius, mode=Mode.SUBTRACT, align=None)
        with BuildSketch(Rotation(90, 0, u.travel_margin)):
            Circle(u.disc_radius, u.base_slot_angle - u.travel_margin, align=None)
        Circle(u.slot_radii[1], mode=Mode.SUBTRACT)
    return sketch.sketch_local


def round_disc_side(sheet: BuildSheet) -> None:
    """Arrondit le coin rentrant à droite du disque, où le bord du panneau le rejoint."""
    corner = u.polar_point(u.slot_radii[1], u.travel_margin)
    fillet(u.point_vertices(sheet.vertices(), [corner]), c.fillet)


def view_radii() -> tuple[float, float]:
    """Retourne les rayons extérieur et intérieur de la fenêtre en arc de cercle."""
    outer = u.tab_base_radius + c.base_view_width
    return outer, outer - c.base_view_width


def window_bottom() -> tuple[float, float]:
    """Retourne le point bas de la fenêtre en arc de cercle, au bout de son arrondi."""
    # L'arrondi du coin intérieur du bout de la fenêtre est un cercle tangent à l'arc
    # intérieur et au bord radial du bout, son centre est à (rayon intérieur + arrondi) du
    # centre du cadran. Il quitte le bord radial à la distance `radius` de ce centre.
    inner = view_radii()[1]
    radius = sqrt((inner + c.fillet) ** 2 - c.fillet**2)
    angle = radians(base_view_angle - u.travel_margin)
    return -radius * cos(angle), -radius * sin(angle)


def view_tip_end() -> tuple[float, float]:
    """Retourne le point où le bord, parti à 45° du bas de la fenêtre, rejoint le côté."""
    # Depuis le point bas de la fenêtre, le bord descend vers la gauche à 45°
    x, y = window_bottom()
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


def rotation(axis: tuple[float, float], angle: float) -> Location:
    """Retourne la rotation de `angle` degrés autour de l'axe vertical par `axis`."""
    x, y = axis
    return Location((x, y, 0)) * Rotation(0, 0, angle) * Location((-x, -y, 0))


def bottom_gaps(edge: Edge, height: float) -> tuple[float, float]:
    """Retourne le retrait des bouts d'un bord vertical, pour garder `height` du bas."""
    # Le pli part du bas du panneau, quels que soient les arrondis du bord
    low, high = sorted((edge.position_at(0).Y, edge.position_at(1).Y))
    gap_low = -c.base_size / 2 - low
    gap_high = high - (height - c.base_size / 2)
    flipped = edge.position_at(0).Y > edge.position_at(1).Y
    return (gap_high, gap_low) if flipped else (gap_low, gap_high)


def wrap_bend_angle() -> float:
    """Retourne l'angle de chacun des 2 plis du rabat en degrés, jamais nul."""
    # Le paramètre est l'angle du rabat entier : 180° replié, 0° à plat. Un pli de 0° est
    # refusé.
    return max(c.base_wrap_angle / 2, MIN_BEND_ANGLE)


def wrap_height() -> float:
    """Retourne la hauteur de la tranche et du rabat, jusqu'au haut de la découpe en V."""
    # Le rabat est taillé ensuite sous les bords de la découpe, qui montent à la tranche
    return c.base_size / 2 + u.cut_height(c.base_size / 2)


def wrap_wall_length() -> float:
    """Retourne la longueur droite de la tranche du rabat, entre ses deux plis."""
    # Replié, le rabat va de la face avant du panneau arrière jusqu'à devant le panneau
    # avant : les centres de ses 2 plis sont à `rayon` des faces qu'il longe
    return u.back_front - 2 * c.bend_radius + u.wrap_offset


def wrap_wall_end() -> tuple[float, float]:
    """Retourne la position (x, y) du bout de la tranche, sur son plan moyen."""
    thickness, radius = c.cardboard_thickness, c.bend_radius

    # Le pli tourne autour d'un centre devant la face avant du panneau arrière
    angle = radians(wrap_bend_angle())
    center = c.base_size / 2, u.back_front - radius
    reach = radius + thickness / 2
    start = center[0] + reach * sin(angle), center[1] + reach * cos(angle)
    length = wrap_wall_length()
    return start[0] + length * cos(angle), start[1] - length * sin(angle)


def wrap_tip() -> tuple[float, float]:
    """Retourne la position (x, y) du bout du rabat, sur son plan moyen."""
    thickness, radius = c.cardboard_thickness, c.bend_radius
    angle = radians(wrap_bend_angle())
    reach = radius + thickness / 2

    # Le 2e pli tourne autour d'un centre du côté intérieur, et emporte le rabat de deux
    # fois l'angle d'un pli par rapport au panneau arrière
    end = wrap_wall_end()
    center = end[0] - reach * sin(angle), end[1] - reach * cos(angle)
    start = center[0] + reach * sin(2 * angle), center[1] + reach * cos(2 * angle)
    length = c.base_wrap_length
    return start[0] + length * cos(2 * angle), start[1] - length * sin(2 * angle)


def wrap_fold() -> Location:
    """Retourne le déplacement du rabat, de replié à son angle de pli."""
    # Les deux plis sont verticaux. Le 2e pivote d'abord, autour de son centre, puis le
    # 1er emporte la tranche et le rabat autour de son propre centre.
    radius, half = c.bend_radius, c.base_size / 2
    delta = 90 - wrap_bend_angle()
    first = rotation((half, u.back_front - radius), delta)

    # Replié, le 2e pli tourne autour d'un centre à `rayon` derrière la face du rabat
    second = rotation((half, radius - u.wrap_offset), delta)
    return first * second


def fold_wrap(sheet: BuildSheet) -> None:
    """Plie le bord droit du panneau arrière vers l'avant, puis sur la face avant."""
    target = c.base_size / 2, 0, back_panel_z(sheet)
    edge = sheet.rims().filter_by(Axis.Y).sort_by_distance(target)[0]
    angle = wrap_bend_angle()
    gaps = bottom_gaps(edge, wrap_height())
    flange(edge, wrap_wall_length(), -angle, gaps=gaps)

    # Le 2e pli est sur le bout de la tranche, de la même hauteur et du même angle
    x, y = wrap_wall_end()
    end = sheet.rims().filter_by(Axis.Y).sort_by_distance((x, 0, -y))[0]
    flange(end, c.base_wrap_length, -angle)

    # Le coin bas du bout du rabat est arrondi ; le coin haut est chanfreiné, ensuite
    x, y = wrap_tip()
    tip = sheet.rims().filter_by(Axis.Y).sort_by_distance((x, 0, -y))[0]
    fillet(tip.vertices().sort_by(Axis.Y)[:1], c.fillet)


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
    Retourne les fentes verticales en traits fins, sur les 2 faces du rabat replié.

    Sans épaisseur, elles ne sont pas évidées : ce ne sont que des lignes, pour la vue.
    """
    wires = []
    for offset in (u.wrap_offset, u.wrap_offset + c.cardboard_thickness):
        location = wrap_fold() * Plane.XZ.offset(offset).location
        wires += [slit.moved(location) for slit in wrap_slits()]
    return u.painted(Compound(wires), c.cut_line)


def wrap_plane() -> Plane:
    """Retourne le plan moyen du rabat, dans le repère de la tôle."""
    # Replié contre la face avant du panneau avant, puis déplié
    mid = Plane.XZ.offset(u.wrap_offset + c.cardboard_thickness / 2)
    return u.to_sheet(Plane(wrap_fold() * mid.location))


def wrap_chamfer() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les 2 bouts du chanfrein du coin haut gauche du rabat, vu de face."""
    side = c.base_wrap_chamfer
    left = c.base_size / 2 - c.base_wrap_length

    # Le bout du rabat monte jusqu'au bord de la découpe en V. Le chanfrein est à 45° : il
    # part de `side` sous le coin, et rejoint ce bord, qui monte moins vite, plus à droite.
    # Du côté gauche (x < 0), le bord est à z = -x * pente.
    corner = u.cut_height(left)
    start = left, corner - side
    slope = u.cut_slope if left > 0 else -u.cut_slope
    x = (left - start[1]) / (1 - slope)
    return start, (x, u.cut_height(x))


def chamfer_wrap(sheet: BuildSheet) -> None:
    """Coupe le coin haut gauche du rabat à 45°, et arrondit les 2 angles de la coupe."""
    mid = wrap_plane()
    (x1, y1), (x2, y2) = wrap_chamfer()

    # Le triangle dépasse du rabat, mais prolonge exactement la droite du chanfrein
    over = 1
    with BuildSketch(mode=Mode.PRIVATE) as cut:
        Polygon(
            (x1 - over, y1 - over),
            (x2 + over, y2 + over),
            (x1 - over, u.cut_height(x1) + over),
            align=None,
        )
    u.sketch_on(sheet, mid, cut.sketch, Mode.SUBTRACT)
    for end in ((x1, y1), (x2, y2)):
        fillet_near(sheet, local_point(mid, end), c.fillet)


def shape_wrap(sheet: BuildSheet) -> None:
    """Taille le rabat sous la découpe en V, y ajoute le disque et perce ses trous."""
    mid = wrap_plane()

    with BuildSketch(mode=Mode.PRIVATE) as disc:
        Circle(u.disc_radius)
    with BuildSketch(mode=Mode.PRIVATE) as holes:
        Circle(c.rivet_diam / 2)
        SlotCurve(wrap_slot_arc(), c.base_wrap_slot_width)
    reach = 2 * c.base_size
    x, y = reach * cos(radians(u.travel_margin)), reach * sin(radians(u.travel_margin))
    with BuildSketch(mode=Mode.PRIVATE) as cut:
        Polygon((0, 0), (x, y), (x, reach), (-x, reach), (-x, y), align=None)

    # Le rabat est taillé sous les bords de la découpe en V, puis le disque y est ajouté
    u.sketch_on(sheet, mid, cut.sketch, Mode.SUBTRACT)
    u.sketch_on(sheet, mid, disc.sketch)

    # Mini arrondis des coins rentrants, de part et d'autre du disque, où il rejoint les
    # bords de la découpe. La sélection est refaite après chaque arrondi : les sommets
    # changent.
    for side in (-1, 1):
        corner = local_point(
            mid,
            (
                side * u.disc_radius * cos(radians(u.travel_margin)),
                u.disc_radius * sin(radians(u.travel_margin)),
            ),
        )
        fillet_near(sheet, corner, c.light_fillet)
    u.sketch_on(sheet, mid, holes.sketch, Mode.SUBTRACT)


def wrap_tab_edge() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les bouts du tenon du rabat, sur le bord à 45° du panneau avant."""
    # Le tenon est au milieu du bord à 45°
    (x, y), (end_x, end_y) = window_bottom(), view_tip_end()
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
    """Retourne les bouts de la charnière du tenon du rabat, dans la fente."""
    # Le tenon est logé dans la fente du bord : son mur est à l'épaisseur du carton
    # derrière le bord, et la charnière est de `rayon + épaisseur` plus loin encore,
    # l'arrondi du pli et le mur étant au-delà de la charnière
    shift = c.bend_radius + c.cardboard_thickness
    nx, ny = wrap_tab_out()
    (x1, y1), (x2, y2) = wrap_tab_edge()
    return (x1 - shift * nx, y1 - shift * ny), (x2 - shift * nx, y2 - shift * ny)


def fold_wrap_tab(sheet: BuildSheet) -> None:
    """Ajoute au rabat un tenon le long de la découpe à 45°, qui passe derrière."""
    thickness, radius = c.cardboard_thickness, c.bend_radius
    mid = wrap_plane()
    first, second = wrap_tab_hinge()

    # Le rabat est prolongé du bout du rabat jusqu'à la charnière, assez dans le rabat
    # pour combler l'arrondi de son coin bas. Sous le tenon, le bord du prolongement
    # descend à la verticale jusqu'au bas.
    tip = c.base_size / 2 - c.base_wrap_length + c.fillet + 1
    bottom = -c.base_size / 2
    with BuildSketch(mode=Mode.PRIVATE) as tab:
        Polygon(
            (tip, first[1]),
            first,
            second,
            (second[0], bottom),
            (tip, bottom),
            align=None,
        )
    u.sketch_on(sheet, mid, tab.sketch)

    # Le coin bas du prolongement est arrondi, comme les coins du bout du rabat
    fillet_near(sheet, local_point(mid, (second[0], bottom)), c.fillet)

    # Le coin rentrant, où le bord du rabat rejoint le haut du tenon, est arrondi aussi
    inner = local_point(mid, (c.base_size / 2 - c.base_wrap_length, first[1]))
    fillet_near(sheet, inner, c.fillet)

    # La charnière est le bord libre du prolongement, à 45° : le tenon est plié vers
    # l'arrière, et son bec traverse le panneau arrière comme celui des autres tenons
    middle = (first[0] + second[0]) / 2, (first[1] + second[1]) / 2
    edge = sheet.rims().sort_by_distance(local_point(mid, middle))[0]
    length = u.base_back + u.wrap_offset - radius - 2 * u.min_gap
    flange(edge, length, -90)

    # Le mur du tenon est à `rayon + demi-épaisseur` de la charnière, côté vide
    dx, dy = second[0] - first[0], second[1] - first[1]
    norm = hypot(dx, dy)
    reach = radius + thickness / 2
    wall = middle[0] + reach * dy / norm, middle[1] - reach * dx / norm
    angle = degrees(atan2(dy, dx))

    # Avec le rabat déplié, le tenon le suit : son bec n'est plus au panneau arrière
    frame = Plane.XZ.location
    moved = frame.inverse() * wrap_fold() * frame
    shape_strip_head(sheet, wall, angle, c.base_left_strip_width, moved)
    cut_strip_window(sheet, wall, angle, c.base_left_strip_width)


def fold_sides(sheet: BuildSheet) -> None:
    """Plie les côtés du présentoir : jambe et rabat de la tranche."""
    # Les pliages d'abord : chercher les bords libres de la tôle coûte d'autant plus
    # cher qu'elle a d'arêtes
    fold_support(sheet)
    fold_wrap(sheet)
    fold_wrap_tab(sheet)
    shape_wrap(sheet)
    chamfer_wrap(sheet)


def view_tip() -> Sketch:
    """Construit l'esquisse de la matière à retirer entre la fenêtre et le bord à 45°."""
    # La fenêtre sort du bord gauche du présentoir en laissant une pointe de matière
    # effilée. Le triangle va du point bas de la fenêtre à la sortie du bord à 45°, puis
    # remonte côté fenêtre, où il ne touche que du vide : le bord radial du bout de la
    # fenêtre est remplacé par le bord à 45°.
    half, outer = c.base_size / 2, view_radii()[0]
    top = -sqrt(outer**2 - half**2) + 5  # au-dessus de la sortie de la fenêtre
    (x, y), (end_x, end_y) = window_bottom(), view_tip_end()

    # Le bord est prolongé d'un millimètre au-delà du côté, avec la même pente
    overshoot = 1
    with BuildSketch() as sketch:
        Polygon(
            (x, y),
            (end_x - overshoot, end_y - overshoot),
            (end_x - overshoot, top),
            align=None,
        )
    return sketch.sketch_local


def wrap_tab_slot() -> Sketch:
    """Construit la fente du bord à 45°, où se loge le tenon du rabat."""
    (x1, y1), (x2, y2) = wrap_tab_edge()
    nx, ny = wrap_tab_out()
    depth = c.cardboard_thickness
    overshoot = 1  # dans le vide, pour que la fente débouche proprement sur le bord
    with BuildSketch() as sketch:
        Polygon(
            (x1 + overshoot * nx, y1 + overshoot * ny),
            (x2 + overshoot * nx, y2 + overshoot * ny),
            (x2 - depth * nx, y2 - depth * ny),
            (x1 - depth * nx, y1 - depth * ny),
            align=None,
        )
    return sketch.sketch_local


def view_window() -> Sketch:
    """Construit la fenêtre en arc de cercle, décalée vers l'extérieur du cadran."""
    outer, inner = view_radii()
    with BuildSketch() as sketch:
        with BuildSketch(Rotation(90, 0, u.rest_angle)):
            Circle(outer, base_view_angle, None)
        Circle(inner, mode=Mode.SUBTRACT)
    return sketch.sketch_local


def front_corners(vertices: ShapeList[Vertex]) -> list[Vertex]:
    """Retourne les sommets du panneau avant à arrondir, sauf au bas de la fenêtre."""
    min_pos, max_pos = -c.base_size / 2 + 1, c.base_size
    corners = vertices.filter_by_position(Axis.Y, min_pos, max_pos)

    # Pas d'arrondi au bas de la fenêtre, ni au bout de la fente. Le début de la fente à
    # droite du disque est arrondi à part, par `round_disc_side`.
    skipped = [
        p
        for angle in (u.base_slot_angle, u.travel_margin)
        for p in u.polar_vertices(corners, angle, u.slot_radii)
    ]
    return [p for p in corners if p not in skipped]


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


def shape_strip_head(
    sheet: BuildSheet,
    center: tuple[float, float],
    angle: float,
    width: float,
    moved: Location | None = None,
) -> None:
    """
    Taille le bout du tenon en bec étroit, qui traverse le panneau arrière.

    Si le tenon n'est pas à sa place repliée, `moved` est le déplacement, dans le
    repère de la tôle, qui l'emmène de sa place repliée à sa place courante.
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
    if moved:
        mid = Plane(moved * mid.location)
    inner, outer = head / 2, width / 2 + 1

    # Dans le plan du tenon : x depuis son centre, y depuis la face du panneau
    with BuildSketch(mode=Mode.PRIVATE) as shoulders:
        for sign in (-1, 1):
            with Locations((sign * (inner + outer) / 2, thickness / 2)):
                Rectangle(outer - inner, 2 * thickness)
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


def base_sheet() -> tuple[Part, BuildSheet]:
    """
    Construit la tôle du présentoir.

    Retourne la pièce épaissie et la tôle de référence, que l'on peut déplier.
    """
    thickness, radius = c.cardboard_thickness, c.bend_radius

    # Longueur plane ajoutée entre les deux pliages, pour écarter les deux panneaux
    spacing = len(c.dials) * u.dial_thickness - 2 * radius

    with BuildPart() as builder:
        with BuildSheet(Plane.XZ, thickness=thickness, bend_radius=radius) as sheet:
            with BuildSketch():
                Rectangle(c.base_size, c.base_size)
            bottom = sheet.rims().group_by(Axis.Y)[0]
            if spacing:  # deux pliages à 90° avec une paroi plane entre eux
                flange(bottom, angle=-90, length=spacing)
                bottom = sheet.rims().filter_by(Axis.X).sort_by(Axis.Z)[0]
                flange(bottom, angle=-90, length=c.base_size)

            with BuildSketch(mode=Mode.SUBTRACT):
                insert(front_cutter())

            fillet(front_corners(sheet.vertices()), c.fillet)
            round_disc_side(sheet)

            with BuildSketch(mode=Mode.SUBTRACT):
                Circle(c.rivet_diam / 2)
            with Locations(Plane(sheet.flats().sort_by(Axis.Z)[0])):
                Circle(c.rivet_diam / 2, mode=Mode.SUBTRACT)

            # Fenêtre du panneau avant, pour voir le bout des tenons, avec ses arrondis
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(view_window())
            end_angle = base_view_angle - u.travel_margin - 180
            fillet(u.polar_vertices(sheet.vertices(), end_angle, view_radii()), c.fillet)

            # Et le départ de la fenêtre, où son arc intérieur rejoint le bord de la découpe
            fillet(
                u.polar_vertices(sheet.vertices(), u.rest_angle, view_radii()[1:]),
                c.fillet,
            )

            # Bord à 45° sous la fenêtre, jusqu'au côté gauche, avec son arrondi, et la
            # fente où se loge le tenon du rabat
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(view_tip())
            fillet(u.point_vertices(sheet.vertices(), [view_tip_end()]), c.fillet)
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(wrap_tab_slot())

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

                # Elle se prolonge d'une épaisseur, pour traverser la fenêtre du panneau
                # arrière, sans que son bout soit dans le plan de la face arrière
                length = radius + spacing + thickness - u.min_gap
                flange(edge, length, -90, gaps=strip_fit(edge, center, width))

                reach = radius + thickness / 2
                wall = center[0] + normal[0] * reach, center[1] + normal[1] * reach
                shape_strip_head(sheet, wall, angle, width)
                cut_strip_window(sheet, wall, angle, width)

            fold_sides(sheet)
        thicken()

    return builder.part, sheet


def base() -> Part:
    """Construit la pièce correspondant au présentoir."""
    part, _ = base_sheet()
    return u.painted(part, c.cardboard)


def edge_text(today: date | None = None) -> str:
    """Retourne le texte de la tranche : nom, version, date, description et adresse."""
    day = (today or datetime.now().astimezone().date()).strftime(c.base_edge_date_format)
    info = u.project_info()

    # L'adresse est gravée sans son protocole
    address = info.homepage.split("://")[-1].rstrip("/")
    return (
        f"{info.name.capitalize()} v{info.version} ({day}) - {info.description} - {address}"
    )


def edge_strokes() -> list[Wire]:
    """Retourne les traits du texte de la tranche, centrés sur l'origine."""
    return text_strokes(edge_text(), c.base_edge_text_size)


def edge_engraving(part: Part) -> Part:
    """
    Construit la gravure du texte sur la face extérieure de la tranche de `part`.

    Le texte est centré, et se lit de bas en haut, depuis l'extérieur.
    """
    # La tranche est la face plane perpendiculaire à X la plus à droite
    face = part.faces().filter_by(Plane.YZ).sort_by(Axis.X)[-1]
    plane = Plane(face.center(), x_dir=(0, 0, 1), z_dir=(1, 0, 0))
    faces = [stroke_face(stroke) for stroke in edge_strokes()]
    return u.engrave(faces, plane, c.cardboard_thickness / 10)
