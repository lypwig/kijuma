"""Les languettes, tenons et fenêtres des panneaux du présentoir."""

from math import asin, atan2, cos, degrees, hypot, pi, sin, sqrt
from typing import NamedTuple

from build123d import *

from . import config as c
from . import utils as u
from .layout import (
    back_panel_z,
    panel_gap,
    tab_line_end,
    tab_line_start,
    top_arc_radius,
)
from .wrap import wrap_tab_direction, wrap_tab_hinge

TIP_REACH = 0.05  # écart maximal à la hauteur du bout des tenons pour en être un coin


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
    along = u.polar_point(1, angle)
    normal = -along[1], along[0]
    center = x - drop * normal[0], y - drop * normal[1]
    return [Strip(center, angle, drop, c.merit_profile.strip.right_width)]


def corner_strip() -> Strip:
    """
    Retourne le tenon du panneau arrière, en bas à droite : il traverse le panneau avant.

    Son image à gauche est dans `corner_strips()`. Il est tangentiel : sa fenêtre, dans le
    panneau avant, est sous la découpe oblique et perpendiculaire au rayon qui passe par
    son centre, dirigé vers le rivet. Son bord proche des cadrans est tangent au cercle des
    cadrans plus `strip.corner_play`, et son coin le plus proche est à `strip.corner_gap`
    du coin entre l'arc et la découpe oblique. Le panneau arrière est évidé là, loin du
    bord, sur `depth` : le tenon à plat y tient.
    """
    thickness, radius = c.materials.cardboard.thickness, c.construction.bend.radius
    play, gap = c.merit_profile.strip.corner_play, c.merit_profile.strip.corner_gap
    window = c.merit_profile.strip.corner_window
    corner, outer = u.dial_radius, u.dial_radius + play
    dx, dy = wrap_tab_direction()
    along = -dx, dy
    down = along[1], -along[0]

    # Le centre du bord de la fenêtre est à `outer` du rivet, à l'angle `turn` sous la
    # découpe oblique. Le coin proche est à `half` de lui le long de la tangente, vers la
    # découpe : l'angle est celui où ce coin est à `gap` du coin de l'arc
    half = window / 2

    def miss(turn: float) -> float:
        x = outer * cos(turn) + half * sin(turn)
        y = outer * sin(turn) - half * cos(turn)
        return hypot(x - corner, y) - gap

    low, high = asin(half / outer), pi / 2
    turn = low
    for _ in range(60):
        turn = (low + high) / 2
        low, high = (turn, high) if miss(turn) < 0 else (low, turn)

    # La normale du tenon est le rayon ; le pli est en retrait de l'arrondi du pli
    normal = (
        cos(turn) * along[0] + sin(turn) * down[0],
        cos(turn) * along[1] + sin(turn) * down[1],
    )
    hinge = outer - radius
    center = hinge * normal[0], hinge * normal[1]
    angle = degrees(atan2(-normal[0], normal[1]))

    # À plat, le tenon couvre sa longueur plus ce que son pli consomme : l'évidement du
    # panneau arrière est assez long pour qu'il ne le recouvre pas, d'un millimètre de plus
    flat = strip_length() + pi / 2 * (radius + thickness / 2)
    return Strip(center, angle, flat + 1, window + 2 * c.merit_profile.strip.stop)


def corner_strips() -> list[Strip]:
    """Retourne les tenons du panneau arrière : celui en bas à droite, puis son image."""
    right = corner_strip()
    left = Strip(
        (-right.center[0], right.center[1]),
        -right.angle,
        right.depth,
        right.width,
    )
    return [right, left]


def fold_corner_strip(sheet: BuildSheet, strip: Strip) -> None:
    """
    Plie un tenon du panneau arrière vers l'avant, depuis une fenêtre comme celle du pied.

    La fenêtre est évidée dans le panneau arrière, sans partir de son bord : son bord
    proche du rivet est le pli. Le bec traverse la fenêtre du panneau avant.
    """
    center, angle, depth, width = strip
    thickness, radius = c.materials.cardboard.thickness, c.construction.bend.radius
    z = back_panel_z(sheet)
    along = u.polar_point(1, angle)
    normal = -along[1], along[0]
    pos = (
        center[0] + normal[0] * depth / 2,
        center[1] + normal[1] * depth / 2,
    )
    with BuildSketch(mode=Mode.PRIVATE) as hole, Locations(pos):
        Rectangle(width, depth, rotation=angle)
    u.sketch_on(sheet, Plane((0, 0, z)), hole.sketch, Mode.SUBTRACT)

    edge = sheet.rims().sort_by_distance((*center, z))[0]
    flange(edge, strip_length(), -90)
    reach = radius + thickness / 2
    wall = center[0] + normal[0] * reach, center[1] + normal[1] * reach
    shape_strip_head(sheet, wall, angle, width, forward=True)
    cut_strip_window(sheet, wall, angle, width, forward=True)


def fold_strip(sheet: BuildSheet, strip: Strip, *, forward: bool = False) -> None:
    """
    Échancre le bord du panneau et plie le tenon de `strip`, qui traverse l'autre panneau.

    Le tenon est du panneau avant, plié vers l'arrière, ou du panneau arrière avec
    `forward`, plié vers l'avant. Son bec traverse une fenêtre de l'autre panneau.
    """
    center, angle, depth, width = strip
    thickness, radius = c.materials.cardboard.thickness, c.construction.bend.radius
    z = back_panel_z(sheet) if forward else 0
    along = u.polar_point(1, angle)
    normal = -along[1], along[0]

    # Le panneau est échancré pour abaisser la bande sous son bord, l'échancrure dépassant
    # d'un millimètre dans le vide
    over = 1
    notch = depth + over
    notch_pos = (
        center[0] + normal[0] * notch / 2,
        center[1] + normal[1] * notch / 2,
    )

    # Même largeur que l'entaille des cadrans, pour aligner les arrondis
    half = u.notch_half(width)
    with BuildSketch(mode=Mode.PRIVATE) as cutter, Locations(notch_pos):
        Rectangle(2 * half, notch, rotation=angle)
    u.sketch_on(sheet, Plane((0, 0, z)), cutter.sketch, Mode.SUBTRACT)

    # Arrondis des coins du panneau qui bordent l'entrée de l'échancrure
    mouth = [
        (
            center[0] + normal[0] * depth + s * half * along[0],
            center[1] + normal[1] * depth + s * half * along[1],
        )
        for s in (-1, 1)
    ]
    corners = [
        v for v in u.point_vertices(sheet.vertices(), mouth) if abs(v.Z - z) < u.TOLERANCE
    ]
    fillet(corners, c.construction.fillet.light)

    # Bande pliée depuis le bord libre, vers l'autre panneau.
    # Sa base vient en butée contre lui, son bec traverse sa fenêtre, qui retient la base
    # du tenon, et dépasse de l'autre côté.
    edge = sheet.rims().sort_by_distance((*center, z))[0]
    flange(edge, strip_length(), -90, gaps=strip_fit(edge, center, width))

    reach = radius + thickness / 2
    wall = center[0] + normal[0] * reach, center[1] + normal[1] * reach
    shape_strip_head(sheet, wall, angle, width, forward=forward)
    cut_strip_window(sheet, wall, angle, width, forward=forward)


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
    *,
    forward: bool = False,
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
    cos_a, sin_a = u.polar_point(1, angle)
    if forward:  # le tenon du panneau arrière traverse le panneau avant, vers l'avant
        mid = Plane(
            (*center, -thickness / 2),
            x_dir=(cos_a, sin_a, 0),
            z_dir=(sin_a, -cos_a, 0),
        )
    else:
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
    *,
    forward: bool = False,
) -> None:
    """Perce la fenêtre où passe le bec d'un tenon : dans le panneau arrière, ou avant."""
    z = 0 if forward else back_panel_z(sheet)
    window = (width - 2 * c.merit_profile.strip.stop, c.materials.cardboard.thickness)
    with Locations((*center, z)):
        Rectangle(*window, rotation=angle, mode=Mode.SUBTRACT)


def back_window_level() -> float:
    """Retourne la hauteur du bord haut de la découpe, à gauche du panneau arrière."""
    return u.cut_height(u.base_half) - c.merit_profile.display_stand.window_margin


def cut_back_window(sheet: BuildSheet) -> None:
    """Découpe les deux côtés du panneau arrière, le long d'un arc centré sur le rivet."""
    # Chaque découpe est ouverte sur le côté : elle va du cercle de la gravure au bord du
    # panneau. Son bord haut est horizontal : il laisse `window_margin` de matière sous le
    # bord de la découpe en V, au côté du panneau. Son bord bas est la découpe oblique,
    # radiale, du même angle des deux côtés : celle de gauche est le bord du tenon gauche.
    reach = 2 * c.merit_profile.display_stand.width
    level = back_window_level()
    x, y = tab_line_start()
    scale = reach / hypot(x, y)
    z = back_panel_z(sheet)
    half, large = u.base_half, c.construction.fillet.large
    dx, dy = wrap_tab_direction()

    # À gauche, le cercle est celui de la gravure : les onglets des cadrans restent
    # accessibles. À droite, c'est le diamètre des cadrans : le panneau les cache.
    radii = {-1: u.tab_base_radius, 1: u.dial_radius}
    for side, radius in radii.items():
        with BuildSketch(mode=Mode.PRIVATE) as window:
            Polygon(
                (0, 0),
                (0, level),
                (side * reach, level),
                (-side * x * scale, y * scale),
                align=None,
            )
            Circle(radius, mode=Mode.SUBTRACT)
        u.sketch_on(sheet, Plane((0, 0, z)), window.sketch, Mode.SUBTRACT)

    # Congés des coins des bords haut et bas : au côté du panneau, et sur le cercle. Le
    # bord bas est radial : il rejoint le cercle à `radius` du rivet dans sa direction, et
    # le côté à `tab_line_end`. Les 2 coins du haut se partagent l'écart du cercle au côté,
    # s'il est petit.
    for side, radius in radii.items():
        step = half - sqrt(radius**2 - level**2)
        top = min(large, step / 2 - u.min_gap)

        # Le côté du panneau ne monte que jusqu'au début de l'arc du haut, qui lui est
        # tangent : le congé du coin du haut, plus long que ce côté, est tangent à l'arc
        run = round_back_corner(sheet, side, top)
        corners = [
            ((side * sqrt(radius**2 - level**2), level), min(top, step - u.min_gap - run)),
            ((-side * radius * dx, radius * dy), large),
            ((side * half, tab_line_end()[1]), large),
        ]
        for (x, y), size in corners:
            vertex = sheet.vertices().sort_by_distance((x, y, z))[0]
            fillet([vertex], size)


def round_back_corner(sheet: BuildSheet, side: int, size: float) -> float:
    """
    Arrondit d'un congé de rayon `size` le coin haut de la découpe du panneau arrière.

    C'est le coin entre le bord haut de la découpe, horizontal, et le côté du panneau, qui
    se prolonge par l'arc du haut : le congé est tangent au bord et à l'arc, et peut
    être plus grand que ce qu'il reste de côté. Retourne la longueur du bord qu'il prend.
    """
    half, level = u.base_half, back_window_level()
    radius = top_arc_radius()

    # Le centre du congé, dans l'arc, à `size` du bord ; la matière à retirer est entre
    # le congé, le bord et l'arc, jusqu'au point où le congé touche l'arc
    center_x = sqrt((radius - size) ** 2 - (level + size) ** 2)
    center_y = level + size
    touch_y = center_y * radius / (radius - size)
    with BuildSketch(mode=Mode.PRIVATE) as corner:
        with Locations(((center_x + half + 1) / 2, (level + touch_y) / 2)):
            Rectangle(half + 1 - center_x, touch_y - level)
        with Locations((center_x, center_y)):
            Circle(size, mode=Mode.SUBTRACT)
    corner = corner.sketch.mirror(Plane.YZ) if side < 0 else corner.sketch
    u.sketch_on(sheet, Plane((0, 0, back_panel_z(sheet))), corner, Mode.SUBTRACT)
    return half - center_x


def round_back_top(sheet: BuildSheet) -> None:
    """
    Arrondit le haut du panneau arrière, sur un arc centré sur le rivet, sans interruption.

    L'arc est tangent aux deux côtés du panneau : il n'y a pas de bord droit en haut, ni
    d'angle à la jonction avec les côtés.
    """
    half, radius = u.base_half, top_arc_radius()

    # Ce qui dépasse du cercle, dans la moitié haute du panneau, et au-delà de ses bords
    top = half
    with BuildSketch(mode=Mode.PRIVATE) as corners:
        with Locations((0, top)):
            Rectangle(4 * half, 2 * top)
        Circle(radius, mode=Mode.SUBTRACT)
    u.sketch_on(sheet, Plane((0, 0, back_panel_z(sheet))), corners.sketch, Mode.SUBTRACT)


def round_tips(sheet: BuildSheet) -> None:
    """Arrondit finement les 2 angles du bout de chaque tenon, derrière son panneau."""
    tip = u.base_back + c.merit_profile.strip.overhang - u.min_gap
    front = c.merit_profile.strip.overhang - u.min_gap  # bout du tenon de l'arrière
    corners = [
        v
        for v in sheet.vertices()
        if abs(v.Z + tip) < TIP_REACH or abs(v.Z - front) < TIP_REACH
    ]
    fillet(corners, c.construction.fillet.light)
