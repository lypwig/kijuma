"""
Construit le modèle du présentoir du profil de mérite, qui reçoit les cadrans.

Les esquisses et pièces auxiliaires sont construites dans leur propre fonction,
puis ajoutées à base() : un constructeur imbriqué n'agit sur son parent que s'il est
créé dans la même fonction que lui.
"""

from datetime import date, datetime
from math import atan2, ceil, cos, degrees, floor, hypot, radians, sin, sqrt, tan
from typing import NamedTuple, cast

from build123d import *

from . import config as c
from . import utils as u
from .dial import cover_disc_diam
from .text import stroke_face, text_strokes

base_view_angle = len(c.dials) * c.dial_tab_step
MIN_BEND_ANGLE = 0.01  # angle minimal d'un pli, en °, car un pli de 0° est refusé


def front_cutter() -> Sketch:
    """Construit l'esquisse à retirer du panneau avant : moitié haute, bande et disque."""
    with BuildSketch() as sketch:
        align = (Align.CENTER, Align.MIN)
        Rectangle(c.base_size, c.base_size / 2, align=align)
        # Bande du bord droit, pour enfoncer le pli du battant dans le présentoir
        with Locations((c.base_size / 2 - u.cover_inset / 2 + 0.5, 0)):
            Rectangle(u.cover_inset + 1, c.base_size + 2)
        Circle(u.disc_radius, mode=Mode.SUBTRACT, align=None)
        with BuildSketch(Rotation(90, 0, 0)):
            Circle(u.disc_radius, u.base_slot_angle, align=None)
        Circle(u.slot_radii[1], mode=Mode.SUBTRACT)
    return sketch.sketch_local


def round_disc_side(sheet: BuildSheet) -> None:
    """Arrondit le coin rentrant à droite du disque, où le bord du panneau le rejoint."""
    corner = u.slot_radii[1], 0
    fillet(u.point_vertices(sheet.vertices(), [corner]), c.fillet)


def view_radii() -> tuple[float, float]:
    """Construit les rayons extérieur et intérieur de la fenêtre en arc de cercle."""
    outer = u.dial_radius + c.base_view_width - c.dial_tab_height
    return outer, outer - c.base_view_width


def window_bottom() -> tuple[float, float]:
    """Construit le point bas de la fenêtre en arc de cercle, au bout de son arrondi."""
    # L'arrondi du coin intérieur du bout de la fenêtre est un cercle tangent à l'arc
    # intérieur et au bord radial du bout, son centre est à (rayon intérieur + arrondi) du
    # centre du cadran. Il quitte le bord radial à la distance `radius` de ce centre.
    inner = view_radii()[1]
    radius = sqrt((inner + c.fillet) ** 2 - c.fillet**2)
    angle = radians(base_view_angle)
    return -radius * cos(angle), -radius * sin(angle)


def view_tip_end() -> tuple[float, float]:
    """Construit le point où le bord, parti à 45° du bas de la fenêtre, rejoint le côté."""
    # Depuis le point bas de la fenêtre, le bord descend vers la gauche à 45°
    x, y = window_bottom()
    return -c.base_size / 2, y - (x + c.base_size / 2)


def support_gaps(edge: Edge, height: float) -> tuple[float, float]:
    """Construit le retrait des bouts du pli de la jambe, pour ne garder que `height`."""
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
    center = -c.base_size / 2, (len(c.dials) + 2) * thickness + radius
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
    back_z = sheet.flats().sort_by(Face.area)[-1].center().Z
    target = -c.base_size / 2, 0, back_z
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


def cover_angle() -> float:
    """Retourne l'angle du pli du battant en degrés, jamais nul (0° est refusé)."""
    return max(c.base_cover_angle, MIN_BEND_ANGLE)


def rotation(axis: tuple[float, float], angle: float) -> Location:
    """Retourne la rotation de `angle` degrés autour de l'axe vertical par `axis`."""
    x, y = axis
    return Location((x, y, 0)) * Rotation(0, 0, angle) * Location((-x, -y, 0))


def cover_fold() -> Location:
    """Retourne le déplacement qui fait pivoter le battant, de replié à 180° à son angle."""
    # Le pli est vertical, à l'angle du bord droit du panneau avant, enfoncé dans le
    # présentoir : son centre est à `bend_radius` devant la face avant (y = 0)
    axis = c.base_size / 2 - u.cover_inset, -c.bend_radius
    return rotation(axis, 180 - cover_angle())


def bottom_gaps(edge: Edge, height: float) -> tuple[float, float]:
    """Construit le retrait des bouts d'un bord vertical, pour garder `height` du bas."""
    # Le pli part du bas du panneau, quels que soient les arrondis du bord
    low, high = sorted((edge.position_at(0).Y, edge.position_at(1).Y))
    gap_low = -c.base_size / 2 - low
    gap_high = high - (height - c.base_size / 2)
    flipped = edge.position_at(0).Y > edge.position_at(1).Y
    return (gap_high, gap_low) if flipped else (gap_low, gap_high)


def fold_cover(sheet: BuildSheet) -> None:
    """Plie le bord droit du panneau avant, vu de face, vers l'avant, à son angle."""
    target = c.base_size / 2 - u.cover_inset, 0, 0
    edge = sheet.rims().filter_by(Axis.Y).sort_by_distance(target)[0]
    gaps = bottom_gaps(edge, c.base_size / 2)
    # La longueur est mesurée depuis le bord du présentoir : le bout reste à la même place
    flange(edge, c.base_size / 2 - u.cover_inset, cover_angle(), gaps=gaps)


def wrap_bend_angle() -> float:
    """Retourne l'angle de chacun des 2 plis du rabat en degrés, jamais nul."""
    # Le paramètre est l'angle du rabat entier : 180° replié, 0° à plat. Un pli de 0° est
    # refusé.
    return max(c.base_wrap_angle / 2, MIN_BEND_ANGLE)


def wrap_wall_length() -> float:
    """Retourne la longueur droite de la tranche du rabat, entre ses deux plis."""
    # Replié, le rabat va de la face avant du panneau arrière jusqu'à devant le battant : il
    # fait l'épaisseur du présentoir
    return (len(c.dials) + 2) * c.cardboard_thickness + u.min_gap


def wrap_wall_end() -> tuple[float, float]:
    """Retourne la position (x, y) du bout de la tranche, sur son plan moyen."""
    thickness, radius = c.cardboard_thickness, c.bend_radius
    # Le pli tourne autour d'un centre devant la face avant du panneau arrière
    angle = radians(wrap_bend_angle())
    center = c.base_size / 2, (len(c.dials) + 1) * thickness - radius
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
    thickness, radius, half = c.cardboard_thickness, c.bend_radius, c.base_size / 2
    delta = 90 - wrap_bend_angle()
    first = rotation((half, (len(c.dials) + 1) * thickness - radius), delta)
    # Replié, le 2e pli est contre l'extérieur du pli du battant, devant le rabat
    second = rotation((half, -(radius + thickness + u.min_gap)), delta)
    return first * second


def fold_wrap(sheet: BuildSheet) -> None:
    """Plie le bord droit du panneau arrière vers l'avant, puis sur la face avant."""
    back_z = sheet.flats().sort_by(Face.area)[-1].center().Z
    edge = sheet.rims().filter_by(Axis.Y).sort_by_distance((c.base_size / 2, 0, back_z))[0]
    angle = wrap_bend_angle()
    gaps = bottom_gaps(edge, c.base_size / 2)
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
    Retourne l'axe de la fente verticale du côté `side` (-1 gauche, 1 droite) du rabat.

    C'est un trait vertical dont chaque bout se recourbe d'un quart de cercle vers le
    centre, où il finit à l'horizontale. La hauteur de l'axe de la fente est
    `wrap_slot_height()` : l'épaisseur du trait dépasse un peu de chaque côté.
    """
    radius = c.base_wrap_slot_v_radius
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
    return Wire(edges)


def wrap_plane() -> Plane:
    """Retourne le plan moyen du rabat, dans le repère de la tôle."""
    # Replié contre la face avant du battant, puis déplié
    mid = Plane.XZ.offset(u.cover_offset + u.min_gap + c.cardboard_thickness / 2)
    return u.to_sheet(Plane(wrap_fold() * mid.location))


def wrap_chamfer() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les 2 bouts du chanfrein du coin haut gauche du rabat, vu de face."""
    side = c.base_wrap_chamfer
    left = c.base_size / 2 - c.base_wrap_length
    # Le rabat ne monte que jusqu'à la hauteur du rivet, où le disque prend le relais
    return (left, -side), (left + side, 0)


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
            (x1 - over, y2 + over),
            align=None,
        )
    u.sketch_on(sheet, mid, cut.sketch, Mode.SUBTRACT)
    ends = [cast("Vector", mid.from_local_coords((x, y))) for x, y in ((x1, y1), (x2, y2))]
    for end in ends:
        fillet(sheet.vertices().sort_by_distance(end)[:1], c.fillet)


def shape_wrap(sheet: BuildSheet) -> None:
    """Ajoute au rabat le disque des cadrans, centré sur le rivet, et perce ses trous."""
    mid = wrap_plane()
    # Fentes verticales centrées sur le rivet, à `base_wrap_slot_v_height` du bas du rabat
    with BuildSketch(mode=Mode.PRIVATE) as disc:
        Circle(u.disc_radius)
    with BuildSketch(mode=Mode.PRIVATE) as holes:
        Circle(c.rivet_diam / 2)
        SlotCurve(wrap_slot_arc(), c.base_wrap_slot_width)
        for side in (-1, 1):
            SlotCurve(wrap_slot_vertical(side), c.base_wrap_slot_width)
    u.sketch_on(sheet, mid, disc.sketch)
    # Mini arrondis des coins rentrants, de part et d'autre du disque, où il rejoint le bord
    # haut du rabat. La sélection est refaite après chaque arrondi : les sommets changent.
    for side in (-1, 1):
        corner = cast("Vector", mid.from_local_coords((side * u.disc_radius, 0)))
        fillet(sheet.vertices().sort_by_distance(corner)[:1], c.light_fillet)
    u.sketch_on(sheet, mid, holes.sketch, Mode.SUBTRACT)


def shape_cover(sheet: BuildSheet) -> None:
    """Ajoute au battant le disque centré sur le rivet, denté et percé du trou du rivet."""
    radius = cover_disc_diam() / 2
    # Le plan moyen du battant, replié à `bend_radius * 2` de la face avant du panneau avant
    # (y = 0), puis déplié
    mid = Plane.XZ.offset(u.cover_offset - c.cardboard_thickness / 2)
    mid = u.to_sheet(Plane(cover_fold() * mid.location))
    # Le bord gauche du battant descend à 45° vers la droite, depuis le point le plus bas du
    # disque : on retire ce qui dépasse la droite x + z = -rayon
    reach = c.base_size
    below = (0, -radius), (reach, -radius - reach), (0, -radius - reach)
    with BuildSketch(mode=Mode.PRIVATE) as disc:
        Circle(radius)
    with BuildSketch(mode=Mode.PRIVATE) as slope:
        Polygon(*below, align=None)
    u.sketch_on(sheet, mid, disc.sketch)
    u.sketch_on(sheet, mid, slope.sketch, Mode.SUBTRACT)
    # Arrondi de l'angle entre la pente et le bas du battant ; l'arc du disque reste vif. Il
    # est fait avant les dents : la recherche de sommets et l'arrondi coûtent d'autant plus
    # cher que la tôle a d'arêtes.
    corner = Vector(c.base_size / 2 - radius, -c.base_size / 2, 0)
    corner = cast("Vector", mid.from_local_coords(corner))
    fillet(sheet.vertices().sort_by_distance(corner)[:1], c.fillet)
    # Les dents ne touchent que le disque, hors du battant
    with BuildSketch(mode=Mode.PRIVATE) as holes:
        Polygon(*cover_teeth_outline(), align=None)
        Circle(c.rivet_diam / 2)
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
    corner = cast("Vector", mid.from_local_coords((second[0], bottom)))
    fillet(sheet.vertices().sort_by_distance(corner)[:1], c.fillet)
    # Le coin rentrant, où le bord du rabat rejoint le haut du tenon, est arrondi aussi
    inner = cast(
        "Vector",
        mid.from_local_coords((c.base_size / 2 - c.base_wrap_length, first[1])),
    )
    fillet(sheet.vertices().sort_by_distance(inner)[:1], c.fillet)

    # La charnière est le bord libre du prolongement, à 45° : le tenon est plié vers
    # l'arrière, et son bec traverse le panneau arrière comme celui des autres tenons
    middle = (first[0] + second[0]) / 2, (first[1] + second[1]) / 2
    target = cast("Vector", mid.from_local_coords(middle))
    edge = sheet.rims().sort_by_distance(target)[0]
    back_face = (len(c.dials) + 2) * thickness
    length = back_face + u.cover_offset - radius - u.min_gap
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
    """Plie les côtés du présentoir : jambe, battant avant et rabat de la tranche."""
    # Les pliages d'abord : chercher les bords libres de la tôle coûte d'autant plus
    # cher qu'elle a d'arêtes, et les dents du disque en ajoutent beaucoup
    fold_support(sheet)
    fold_cover(sheet)
    fold_wrap(sheet)
    fold_wrap_tab(sheet)
    shape_wrap(sheet)
    chamfer_wrap(sheet)
    shape_cover(sheet)


def cover_teeth_span() -> tuple[float, float]:
    """Retourne les angles, en °, entre lesquels l'arc libre du disque est denté."""
    # L'arc libre du disque, sans arrondi à ses bouts, va du haut du battant (0°) jusqu'au
    # point le plus bas du disque, où part la pente (270°)
    return 0, 270


def cover_teeth_points() -> list[tuple[float, float]]:
    """Retourne les points (angle en °, profondeur) du zigzag des dents le long de l'arc."""
    step, depth = u.notch_step, c.teeth_depth
    start, end = cover_teeth_span()
    # Dents au pas exact, sommets sur les multiples du pas, creux à mi-pas : ainsi le
    # motif ne dépend pas du diamètre. Seules les dents entières sont gardées, ce qui
    # laisse un petit espace lisse à chaque bout de l'arc.
    first, last = ceil(start / step), floor(end / step)
    return [(j * step / 2, depth * (j % 2)) for j in range(2 * first, 2 * last + 1)]


def cover_teeth_outline() -> list[tuple[float, float]]:
    """Retourne le contour de la matière à retirer de l'arc du disque, pour les dents."""
    radius = cover_disc_diam() / 2
    points = cover_teeth_points()

    def polar(r: float, angle: float) -> tuple[float, float]:
        return r * cos(radians(angle)), r * sin(radians(angle))

    # Un seul contour : le zigzag des dents, puis le retour par l'extérieur du cercle,
    # pour retirer aussi l'arc
    teeth = [polar(radius - depth, angle) for angle, depth in points]
    outside = [polar(radius + 1, angle) for angle, _ in reversed(points)]
    return teeth + outside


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
        with BuildSketch(Rotation(90, 0, -180)):
            Circle(outer, base_view_angle, None)
        Circle(inner, mode=Mode.SUBTRACT)
    return sketch.sketch_local


def front_corners(vertices: ShapeList[Vertex]) -> list[Vertex]:
    """Retourne les sommets du panneau avant à arrondir, sauf au bas de la fenêtre."""
    min_pos, max_pos = -c.base_size / 2 + 1, c.base_size
    corners = vertices.filter_by_position(Axis.Y, min_pos, max_pos)
    # Pas d'arrondi au bas de la fenêtre, ni au bout de la fente, ni en haut du pli du
    # battant (milieu du bord droit), où le pli commence à angle vif. Le début de la fente
    # à droite du disque est arrondi à part, par `round_disc_side`.
    skipped = [
        p
        for angle in (u.base_slot_angle, 0)
        for p in u.polar_vertices(corners, angle, u.slot_radii)
    ]
    skipped += u.point_vertices(corners, [(c.base_size / 2 - u.cover_inset, 0)])
    return [p for p in corners if p not in skipped]


class Strip(NamedTuple):
    """Tenon : abscisse du centre, ordonnée du bord, échancrure et largeur."""

    x: float
    edge_y: float
    notch_height: float
    width: float


def strips() -> list[Strip]:
    """Construit les tenons du présentoir."""
    # Une seule, à droite juste sous l'axe du cadran
    drop = u.base_right_strip_drop
    return [Strip(u.base_right_strip_pos, -drop, drop, c.base_right_strip_width)]


def strip_fit(edge: Edge, x: float, width: float) -> tuple[float, float]:
    """Construit le retrait des deux bouts du pli, pour la largeur et la position."""
    # Le pli ne garde que la largeur voulue, centrée en x sur le bord libre
    start, end = edge.position_at(0).X, edge.position_at(1).X
    low, high = (
        max(0, x - width / 2 - min(start, end)),
        max(0, max(start, end) - x - width / 2),
    )
    return (low, high) if start < end else (high, low)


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
    back_front = (len(c.dials) + 1) * thickness
    # Le plan du tenon : son axe x suit le tenon, à `angle` de l'axe x du
    # présentoir
    cos_a, sin_a = cos(radians(angle)), sin(radians(angle))
    mid = Plane(
        (*center, -(back_front + thickness / 2)),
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
    back_z = sheet.flats().sort_by(Face.area)[-1].center().Z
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
    spacing = len(c.dials) * c.cardboard_thickness - 2 * radius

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
            end_angle = base_view_angle - 180
            fillet(u.polar_vertices(sheet.vertices(), end_angle, view_radii()), c.fillet)
            # Et le départ de la fenêtre, où son arc intérieur rejoint le bord plat
            fillet(u.polar_vertices(sheet.vertices(), 180, view_radii()[1:]), c.fillet)

            # Bord à 45° sous la fenêtre, jusqu'au côté gauche, avec son arrondi, et la
            # fente où se loge le tenon du rabat
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(view_tip())
            fillet(u.point_vertices(sheet.vertices(), [view_tip_end()]), c.fillet)
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(wrap_tab_slot())

            for x, edge_y, notch_height, width in strips():
                # Le panneau avant est échancré pour abaisser la bande sous son bord
                if notch_height:
                    notch_pos = x, edge_y + notch_height / 2
                    # Même largeur que l'entaille des cadrans, pour aligner les arrondis
                    half = u.notch_half(width)
                    with BuildSketch(mode=Mode.SUBTRACT), Locations(notch_pos):
                        Rectangle(2 * half, notch_height)
                    # Arrondis des coins du panneau qui bordent l'entrée de l'échancrure
                    mouth = [(x + s * half, edge_y + notch_height) for s in (-1, 1)]
                    fillet(u.point_vertices(sheet.vertices(), mouth), c.light_fillet)

                # Bande pliée vers l'arrière depuis le bord libre.
                # Sa base vient en butée contre le panneau arrière, son bec traverse la
                # fenêtre de la tôle arrière, qui retient la base du tenon.
                edge = sheet.rims().filter_by(Axis.X).sort_by_distance((x, edge_y, 0))[0]
                # Elle se prolonge d'une épaisseur, pour traverser la fenêtre du panneau
                # arrière, sans que son bout soit dans le plan de la face arrière
                length = radius + spacing + thickness - u.min_gap
                flange(edge, length, -90, gaps=strip_fit(edge, x, width))

                wall = x, edge_y + radius + thickness / 2
                shape_strip_head(sheet, wall, 0, width)
                cut_strip_window(sheet, wall, 0, width)

            fold_sides(sheet)
        thicken()

    return builder.part, sheet


def base() -> Part:
    """Construit la pièce correspondant au présentoir."""
    part, _ = base_sheet()
    part.label = c.cardboard[0]
    part.color = Color(c.cardboard[1])
    return part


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
    engraving = u.engrave(faces, plane, c.cardboard_thickness / 10)
    engraving.label = c.engraving[0]
    engraving.color = Color(*c.engraving[1])
    return engraving
