"""Les languettes, tenons et fenêtres des panneaux du présentoir."""

from math import atan2, degrees, hypot, sqrt
from typing import NamedTuple

from build123d import *

from . import config as c
from . import utils as u
from .layout import back_panel_z, panel_gap, tab_line_end, tab_line_start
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
    cos_a, sin_a = u.polar_point(1, angle)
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


def back_window_level() -> float:
    """Retourne la hauteur du bord haut de la découpe, à gauche du panneau arrière."""
    return u.cut_height(u.base_half) - c.merit_profile.display_stand.window_margin


def cut_back_window(sheet: BuildSheet) -> None:
    """Découpe les deux côtés du panneau arrière, le long d'un arc centré sur le rivet."""
    # Chaque découpe est ouverte sur le côté : elle va du cercle de la gravure au bord du
    # panneau. Son bord haut est horizontal : il laisse `window_margin` de matière sous le
    # bord de la découpe en V, au côté du panneau. Son bord bas est la découpe oblique,
    # radiale, du même angle des deux côtés : celle de gauche est le bord du tenon gauche.
    reach = 2 * c.merit_profile.display_stand.size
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
        corners = [
            ((side * half, level), top),
            ((side * sqrt(radius**2 - level**2), level), top),
            ((-side * radius * dx, radius * dy), large),
            ((side * half, tab_line_end()[1]), large),
        ]
        for (x, y), size in corners:
            vertex = sheet.vertices().sort_by_distance((x, y, z))[0]
            fillet([vertex], size)


def top_arc_radius() -> float:
    """Retourne le rayon de l'arc de cercle du haut du présentoir, centré sur le rivet."""
    return u.dial_radius + c.merit_profile.display_stand.top_arc_margin


def top_extension() -> float:
    """Retourne de combien le panneau arrière dépasse en haut, pour un arc sans coupure."""
    return max(0, top_arc_radius() - u.base_half)


def round_back_top(sheet: BuildSheet) -> None:
    """
    Arrondit le haut du panneau arrière, sur un arc centré sur le rivet, sans interruption.

    Le panneau est plus haut que le carré du présentoir de `top_extension()`, pour que l'arc
    le traverse d'un côté à l'autre : il n'y a pas de bord droit en haut, seulement les
    côtés, qui rejoignent l'arc.
    """
    half, radius = u.base_half, top_arc_radius()
    if radius < half:
        msg = (
            "merit_profile.display_stand.top_arc_margin "
            f"({radius - u.dial_radius:.4g}) est trop petit : l'arc du haut doit couvrir "
            f"la largeur du présentoir, soit {half - u.dial_radius:.4g} au moins"
        )
        raise ValueError(msg)

    # Ce qui dépasse du cercle, dans la moitié haute du panneau, et au-delà de ses bords
    top = half + top_extension()
    with BuildSketch(mode=Mode.PRIVATE) as corners:
        with Locations((0, top)):
            Rectangle(4 * half, 2 * top)
        Circle(radius, mode=Mode.SUBTRACT)
    u.sketch_on(sheet, Plane((0, 0, back_panel_z(sheet))), corners.sketch, Mode.SUBTRACT)

    # Congés des deux jonctions entre l'arc et les côtés droits du panneau, s'il y en a : à
    # la tangente, il n'y a pas d'angle
    reach, z = sqrt(radius**2 - half**2), back_panel_z(sheet)
    if reach > u.min_gap:
        for side in (-1, 1):
            vertex = sheet.vertices().sort_by_distance((side * half, reach, z))[0]
            fillet([vertex], c.construction.fillet.large)


def round_tips(sheet: BuildSheet) -> None:
    """Arrondit finement les 2 angles du bout de chaque tenon, derrière le panneau."""
    tip = u.base_back + c.merit_profile.strip.overhang - u.min_gap
    corners = [v for v in sheet.vertices() if abs(v.Z + tip) < TIP_REACH]
    fillet(corners, c.construction.fillet.light)
