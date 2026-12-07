"""Le pied du présentoir : un rabat du panneau arrière, qui entre dans le cale-pied."""

from math import acos, atan2, cos, degrees, hypot, radians, sin, sqrt, tan
from typing import NamedTuple, cast

from build123d import *

from . import config as c
from . import utils as u
from .layout import back_panel_z, pick_vertex, top_arc_radius
from .wedge import bend_plane, wedge_length, wedge_plane

PARALLEL = 1e-3  # sinus minimal de l'angle entre le pied et le cale-pied, qui se croisent
START_ANGLE = 155  # angle du pli de départ de la recherche de la pose du pied, en °
START_TURN = 0.75  # rotation de départ, en ° par mm de `foot.x` (le pied vise le centre)
NEWTON_STEPS = 50
NEWTON_TOLERANCE = 1e-7  # mm, sur la position du tenon
DELTA = 1e-4  # pas des différences finies, en mm et en °
MAX_STEP = 10.0  # plus grand pas de la recherche, en mm et en °
EDGE_MARGIN = 15  # mm, matière entre le haut de la fenêtre du pied et le bord du carton
NOTCH_MARGIN = 3  # mm, matière minimale entre l'encoche et le bord du cale-pied
NOTCH_ROUND = 0.45  # part de la largeur de l'encoche que peut prendre le rayon de ses coins


class WindowCorner(NamedTuple):
    """Un coin arrondi du bout de la fenêtre, dans le plan du panneau arrière."""

    vertex: tuple[float, float]  # le coin, avant son arrondi
    center: tuple[float, float]  # le centre de l'arrondi
    start: tuple[float, float]  # où l'arrondi quitte le côté de la fenêtre
    end: tuple[float, float]  # où l'arrondi quitte le bout de la fenêtre


class Junction(NamedTuple):
    """
    Où le tenon du pied traverse le cale-pied, par son encoche.

    Le tenon est centré sur la droite d'intersection du plan moyen du pied et de celui du
    cale-pied, et allongé le long d'elle : ainsi il traverse l'encoche, de même longueur,
    posée sur cette droite dans le plan du cale-pied. Les cartons se croisent de biais :
    l'encoche est aussi large que le carton du tenon vu de biais, plus l'épaisseur du
    cale-pied, que le tenon traverse sous l'angle de leurs plans.
    """

    reach: float  # distance, le long du pied, de la fin de son pli au centre du tenon
    line: tuple[
        float,
        float,
    ]  # direction de la droite, dans le plan du pied (le long, en travers)
    point: tuple[float, float]  # centre de l'encoche, dans le plan du cale-pied
    angle: float  # direction de la droite dans le plan du cale-pied, en °
    thickness: float  # largeur de l'encoche, perpendiculairement à la droite
    length: float  # longueur de l'encoche, le long de la droite


def foot_position() -> tuple[float, float]:
    """
    Retourne le milieu du pli du pied depuis le rivet : x vers la droite, y vers le haut.

    La config le donne en nombres positifs : `foot.x` vers la gauche, `foot.y` vers le bas.
    """
    foot = c.merit_profile.foot
    return -foot.x, -foot.y


def foot_angle() -> float:
    """Retourne l'angle du pli du pied, en radians : il se déduit de sa pose."""
    return radians(foot_pose().angle)


def foot_allowance() -> float:
    """Retourne la longueur plane que consomme le pli du pied, à plat."""
    return foot_angle() * (c.construction.bend.radius + c.materials.cardboard.thickness / 2)


class Pose(NamedTuple):
    """Comment est le pied : ses 2 réglages qui se déduisent de la position de l'encoche."""

    rotation: float  # position angulaire autour de lui, en °, dans le sens trigonométrique
    angle: float  # angle de son pli, en °


def foot_axes() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les directions du pli et du pied, dans le plan du panneau arrière."""
    angle = radians(foot_pose().rotation)
    return (cos(angle), sin(angle)), (-sin(angle), cos(angle))


def plane_at(pose: Pose) -> Plane:
    """
    Retourne le plan moyen du pied dans cette pose : x le long de lui, y le long de son pli.

    C'est celui d'un pied à plat vers le haut, amené à la position du pied, puis tourné
    autour de lui, dans le sens trigonométrique vu de face.
    """
    x, y = foot_position()
    plane = bend_plane(y, radians(pose.angle))
    pivot = Location((x, 0, y))
    turn = Location((0, 0, 0), (0, -pose.rotation, 0))
    return Plane(pivot * turn * pivot.inverse() * Location((x, 0, 0)) * plane.location)


def foot_plane() -> Plane:
    """Retourne le plan moyen du pied, dans sa pose."""
    return plane_at(foot_pose())


def junction_at(pose: Pose) -> Junction:
    """Retourne où le tenon du pied, dans cette pose, traverse le cale-pied."""
    foot, wedge = plane_at(pose), wedge_plane()
    slope = foot.x_dir.dot(wedge.z_dir)
    line = wedge.z_dir.cross(foot.z_dir)
    sine = line.length
    if abs(slope) < PARALLEL or sine < PARALLEL:
        message = "Le pied est parallèle au cale-pied : son tenon ne peut pas le traverser"
        raise ValueError(message)
    reach = (wedge.origin - foot.origin).dot(wedge.z_dir) / slope
    cosine = abs(wedge.z_dir.dot(foot.z_dir))
    center = cast("Vector", wedge.to_local_coords(foot.origin + foot.x_dir * reach))

    # La droite est orientée vers la droite du pied : le tenon est large, le long d'elle
    line = line / sine
    if line.dot(foot.y_dir) < 0:
        line = -line
    thickness = c.materials.cardboard.thickness * (1 + cosine) / sine
    play = notch_play(thickness)
    return Junction(
        reach,
        (line.dot(foot.x_dir), line.dot(foot.y_dir)),
        (center.X, center.Y),
        degrees(atan2(line.dot(wedge.y_dir), line.dot(wedge.x_dir))),
        thickness + 2 * play,
        c.merit_profile.foot.tab_width + 2 * play,
    )


def foot_pose() -> Pose:
    """
    Retourne la pose du pied : sa rotation et l'angle de son pli, déduits de `foot.x`, `y`.

    Le tenon doit traverser le cale-pied à `wedge.notch_position` de son pli, sur son axe :
    ces 2 conditions fixent les 2 réglages restants, qu'on trouve par la méthode de Newton.
    """
    foot, goal = c.merit_profile.foot, (c.merit_profile.wedge.notch_position, 0.0)

    def miss(pose: Pose) -> tuple[float, float]:
        point = junction_at(pose).point
        return point[0] - goal[0], point[1] - goal[1]

    pose = Pose(START_TURN * foot.x, START_ANGLE)
    for _ in range(NEWTON_STEPS):
        error = miss(pose)
        if max(abs(error[0]), abs(error[1])) < NEWTON_TOLERANCE:
            return pose
        # Dérivées de l'écart par rapport à chaque réglage, par différences finies
        by_turn = miss(Pose(pose.rotation + DELTA, pose.angle))
        by_angle = miss(Pose(pose.rotation, pose.angle + DELTA))
        a, b = (by_turn[0] - error[0]) / DELTA, (by_angle[0] - error[0]) / DELTA
        d, e = (by_turn[1] - error[1]) / DELTA, (by_angle[1] - error[1]) / DELTA
        determinant = a * e - b * d
        if abs(determinant) < PARALLEL:
            break
        step_turn = (e * error[0] - b * error[1]) / determinant
        step_angle = (a * error[1] - d * error[0]) / determinant
        scale = min(1.0, MAX_STEP / max(abs(step_turn), abs(step_angle)))
        pose = Pose(pose.rotation - scale * step_turn, pose.angle - scale * step_angle)
    message = (
        "Le pied ne peut pas être placé de sorte que son tenon traverse le cale-pied à "
        f"{goal[0]} mm de son pli : essayer un autre `foot.x` ou `foot.y`"
    )
    raise ValueError(message)


def junction() -> Junction:
    """Retourne où le tenon du pied traverse le cale-pied : de là, tout s'oriente."""
    junc = junction_at(foot_pose())
    check_junction(junc)
    return junc


def check_junction(junc: Junction) -> None:
    """Vérifie que l'encoche est à `NOTCH_MARGIN` des bords du cale-pied."""
    wedge = c.merit_profile.wedge
    direction = cos(radians(junc.angle)), sin(radians(junc.angle))
    half_x = abs(direction[0]) * junc.length / 2 + abs(direction[1]) * junc.thickness / 2
    half_y = abs(direction[1]) * junc.length / 2 + abs(direction[0]) * junc.thickness / 2
    point = junc.point
    inside = (
        point[0] - half_x >= NOTCH_MARGIN
        and point[0] + half_x <= wedge_length() - NOTCH_MARGIN
        and abs(point[1]) + half_y <= wedge.width / 2 - NOTCH_MARGIN
    )
    if junc.reach <= 0 or not inside:
        message = (
            "Le tenon du pied ne tombe pas dans l'encoche du cale-pied : il le traverse à "
            f"{point[0]:.1f} mm de son pli et {point[1]:.1f} mm de son axe "
            f"(cale-pied de {wedge_length()} sur {wedge.width} mm)"
        )
        raise ValueError(message)


def notch_length() -> float:
    """Retourne la longueur de l'encoche : celle du tenon, avec le jeu de chaque côté."""
    return junction().length


def notch_round(thickness: float) -> float:
    """Retourne le rayon des coins de l'encoche : les arrondis tiennent dans sa largeur."""
    return min(c.construction.fillet.light, NOTCH_ROUND * thickness)


def notch_play(base: float) -> float:
    """
    Retourne le jeu de chaque côté de l'encoche, entre elle et le tenon du pied.

    `base` est la largeur de l'encoche sans jeu : celle du tenon traversant le cale-pied de
    biais. Les coins du tenon sont vifs, ceux de l'encoche arrondis du rayon `r`, et le jeu
    est le même sur la longueur et sur la largeur : le coin du tenon est dans l'arrondi dès
    que `jeu >= r * (1 - 1/√2)`. `r` dépend de la largeur, donc du jeu : on prend le plus
    petit des 2 cas, où `r` est `fillet.light` ou `NOTCH_ROUND` fois la largeur.
    """
    corner = 1 - 1 / sqrt(2)
    wide = corner * c.construction.fillet.light
    narrow = NOTCH_ROUND * corner / (1 - 2 * NOTCH_ROUND * corner) * base
    return min(wide, narrow)


def foot_points() -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """
    Retourne les contours du corps du pied et de son tenon, dans le plan du pied (x, y).

    Le tenon est un rectangle de `tab_width` le long de la droite de croisement, et de
    `tab_depth` de large de part et d'autre d'elle. Le corps s'arrête sur son bord proche,
    parallèle à la droite : le tenon est droit dans le prolongement du corps.
    """
    foot, junc = c.merit_profile.foot, junction()
    along, across = junc.line
    normal = across, -along  # vers le bout du pied, perpendiculaire à la droite
    half = foot.width / 2
    near = junc.reach - foot.tab_depth / 2 * normal[0], -foot.tab_depth / 2 * normal[1]
    body = [(0.0, -half), (0.0, half)]
    for side in (1, -1):
        step = (side * half - near[1]) / across
        body.append((near[0] + step * along, side * half))
    tab = [
        (
            junc.reach
            + a * foot.tab_width / 2 * along
            + b * foot.tab_depth / 2 * normal[0],
            a * foot.tab_width / 2 * across + b * foot.tab_depth / 2 * normal[1],
        )
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]
    return body, tab


def foot_length() -> float:
    """Retourne la longueur du pied à plat, de la fin de son pli au bout de son tenon."""
    body, tab = foot_points()
    return max(x for x, _ in [*body, *tab])


def window_point(across: float, along: float) -> tuple[float, float]:
    """
    Retourne le point de la fenêtre du pied dans le plan du panneau arrière.

    `across` est la distance à l'axe du pied, vers la droite du pied, et `along` la hauteur
    au-dessus du pli, le long du pied. Le point est depuis le rivet.
    """
    x, y = foot_position()
    side, up = foot_axes()
    return (
        x + across * side[0] + along * up[0],
        y + across * side[1] + along * up[1],
    )


def window_end_height(across: float) -> float:
    """
    Retourne la hauteur du bout de la fenêtre du pied, au point `across` de l'axe du pied.

    Le bout suit le bord du bout du tenon, qui est en biais : c'est la droite qui le porte.
    Elle passe par les 2 coins du bout du tenon, qui touchent donc la fenêtre.
    """
    foot, junc = c.merit_profile.foot, junction()
    along, side = junc.line
    # Le milieu du bord du bout du tenon, dans le plan du pied, et la droite qui le porte
    centre = junc.reach + foot.tab_depth / 2 * side, -foot.tab_depth / 2 * along
    return foot_allowance() + centre[0] + (across - centre[1]) * along / side


def window_height() -> float:
    """Retourne la hauteur de la fenêtre du pied, de son pli à son coin le plus haut."""
    half = c.merit_profile.foot.width / 2
    return max(window_end_height(-half), window_end_height(half))


def window_corners() -> list[WindowCorner]:
    """
    Retourne les 2 coins du bout de la fenêtre du pied, arrondis du rayon des gros arrondis.

    Le bout est le bord du tenon prolongé jusqu'aux côtés de la fenêtre : il n'est pas à
    angle droit avec eux. Les coins sont à des hauteurs différentes, et d'angles différents.
    """
    radius, half = c.construction.fillet.large, c.merit_profile.foot.width / 2
    ends = [window_point(a, window_end_height(a)) for a in (-half, half)]
    _, up = foot_axes()
    corners = []
    for index, vertex in enumerate(ends):
        other = ends[1 - index]
        # Les 2 bords du coin, du coin vers l'intérieur : le côté, puis le bout
        down = -up[0], -up[1]
        length = hypot(other[0] - vertex[0], other[1] - vertex[1])
        end = (other[0] - vertex[0]) / length, (other[1] - vertex[1]) / length
        cosine = down[0] * end[0] + down[1] * end[1]
        half_angle = acos(cosine) / 2
        reach = radius / tan(half_angle)  # du coin au raccord de l'arrondi
        bisector = down[0] + end[0], down[1] + end[1]
        norm = hypot(*bisector)
        away = radius / sin(half_angle) / norm
        corners.append(
            WindowCorner(
                vertex,
                (vertex[0] + bisector[0] * away, vertex[1] + bisector[1] * away),
                (vertex[0] + down[0] * reach, vertex[1] + down[1] * reach),
                (vertex[0] + end[0] * reach, vertex[1] + end[1] * reach),
            ),
        )
    return corners


def arc_reach(corner: WindowCorner) -> float:
    """
    Retourne la distance du rivet au point le plus éloigné de l'arrondi d'un coin.

    C'est le point de l'arc le plus loin du rivet, ou l'une de ses extrémités.
    """
    radius = c.construction.fillet.large
    cx, cy = corner.center
    first = (corner.start[0] - cx) / radius, (corner.start[1] - cy) / radius
    last = (corner.end[0] - cx) / radius, (corner.end[1] - cy) / radius
    distance = hypot(cx, cy)
    outward = cx / distance, cy / distance

    def cross(a: tuple[float, float], b: tuple[float, float]) -> float:
        return a[0] * b[1] - a[1] * b[0]

    # Le point de l'arc le plus loin du rivet est dans la direction du centre : s'il est
    # entre les 2 extrémités, c'est lui
    turn = cross(first, last)
    if cross(first, outward) * turn >= 0 <= cross(outward, last) * turn:
        return distance + radius
    return max(hypot(*corner.start), hypot(*corner.end))


def window_reach() -> float:
    """
    Retourne la distance du rivet au point le plus éloigné de la fenêtre du pied.

    Ce point est sur l'un des 2 coins arrondis du bout de la fenêtre.
    """
    return max(arc_reach(corner) for corner in window_corners())


def window_limit() -> float:
    """
    Retourne la distance du rivet que le haut de la fenêtre du pied ne doit pas dépasser.

    Elle est à `EDGE_MARGIN` avant le bord du carton, sinon il resterait trop peu de
    matière, et au plus au bord des cadrans, sinon le trou se verrait depuis la face avant.
    """
    return min(u.dial_radius, top_arc_radius() - EDGE_MARGIN)


def check_window() -> None:
    """Vérifie que le haut de la fenêtre du pied reste à sa place, loin du bord."""
    if window_reach() > window_limit():
        message = (
            "La fenêtre du pied sort du diamètre des cadrans, ou est trop près du bord du "
            f"carton : son haut est à {window_reach():.1f} mm du rivet, pour "
            f"{window_limit():.1f} mm au plus"
        )
        raise ValueError(message)


def cut_foot(sheet: BuildSheet) -> None:
    """
    Découpe le pied dans le panneau arrière : une fenêtre dont le bas est le pli.

    Le pied est le milieu de son pli, à `foot.x` à gauche et `foot.y` sous le rivet. La
    découpe est un peu plus longue que lui, car le pli en consomme une partie à plat. Son
    bout suit celui du tenon, en biais, et son haut ne doit pas sortir du diamètre des
    cadrans, sinon le trou se verrait depuis la face avant.
    """
    check_window()
    half = c.merit_profile.foot.width / 2
    points = [
        window_point(-half, 0),
        window_point(half, 0),
        window_point(half, window_end_height(half)),
        window_point(-half, window_end_height(-half)),
    ]
    with BuildSketch(mode=Mode.PRIVATE) as window:
        Polygon(*points, align=None)
    z = back_panel_z(sheet)
    u.sketch_on(sheet, Plane((0, 0, z)), window.sketch, Mode.SUBTRACT)

    # Congés des 2 coins du bout de la découpe
    for corner in window_corners():
        vertex = sheet.vertices().sort_by_distance((*corner.vertex, z))[0]
        fillet([vertex], c.construction.fillet.large)


def trim_foot(sheet: BuildSheet) -> None:
    """Taille le bout du pied : son tenon, et ses coins arrondis."""
    foot = c.merit_profile.foot
    body, tab = foot_points()
    with BuildSketch(mode=Mode.PRIVATE) as full:
        Rectangle(foot_length(), foot.width, align=(Align.MIN, Align.CENTER))
    with BuildSketch(mode=Mode.PRIVATE) as kept:
        Polygon(*body, align=None)
        Polygon(*tab, align=None)
        # Les coins du corps ont l'arrondi des angles, ceux du tenon et ses épaulements de
        # petits arrondis
        for point in body[2:]:
            fillet(pick_vertex(kept, point), c.construction.fillet.large)
        for point in tab:
            fillet(pick_vertex(kept, point), c.construction.fillet.light)
    u.sketch_on(sheet, u.to_sheet(foot_plane()), full.sketch - kept.sketch, Mode.SUBTRACT)


def cut_notch(sheet: BuildSheet) -> None:
    """Perce l'encoche du cale-pied, où entre le tenon du pied."""
    junc = junction()
    with BuildSketch(mode=Mode.PRIVATE) as notch:
        with Locations(junc.point):
            Rectangle(notch_length(), junc.thickness, rotation=junc.angle)
        # L'encoche est étroite : les arrondis de ses petits côtés tiennent dans sa largeur
        fillet(notch.vertices(), notch_round(junc.thickness))
    u.sketch_on(sheet, u.to_sheet(wedge_plane()), notch.sketch, Mode.SUBTRACT)


def fold_foot(sheet: BuildSheet) -> None:
    """Plie le pied vers l'arrière, depuis le bas de sa découpe, et perce le cale-pied."""
    cut_foot(sheet)
    target = *foot_position(), back_panel_z(sheet)
    edge = sheet.rims().sort_by_distance(target)[0]

    # La découpe n'a pas d'épaisseur : le pli a la largeur du pied
    flange(edge, foot_length(), degrees(foot_angle()), length_from=LengthFrom.TANGENT)
    trim_foot(sheet)
    cut_notch(sheet)
