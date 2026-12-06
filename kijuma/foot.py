"""Le pied du présentoir : un rabat du panneau arrière, qui entre dans le cale-pied."""

from math import atan2, cos, degrees, radians, sin
from typing import NamedTuple, cast

from build123d import *

from . import config as c
from . import utils as u
from .layout import back_panel_z, pick_vertex
from .wedge import bend_plane, wedge_length, wedge_plane

PARALLEL = 1e-3  # sinus minimal de l'angle entre le pied et le cale-pied, qui se croisent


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


def foot_angle() -> float:
    """Retourne l'angle du pli du pied, en radians."""
    return radians(c.merit_profile.foot.angle)


def foot_allowance() -> float:
    """Retourne la longueur plane que consomme le pli du pied, à plat."""
    return foot_angle() * (c.construction.bend.radius + c.materials.cardboard.thickness / 2)


def foot_axes() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les directions du pli et du pied, dans le plan du panneau arrière."""
    angle = radians(c.merit_profile.foot.rotation)
    return (cos(angle), sin(angle)), (-sin(angle), cos(angle))


def foot_plane() -> Plane:
    """
    Retourne le plan moyen du pied : x le long du pied, y le long de son pli.

    C'est celui d'un pied à plat vers le haut, amené à la position du pied, puis tourné
    autour de lui, dans le sens trigonométrique vu de face.
    """
    foot = c.merit_profile.foot
    plane = bend_plane(foot.y, foot_angle())
    pivot = Location((foot.x, 0, foot.y))
    turn = Location((0, 0, 0), (0, -foot.rotation, 0))
    return Plane(pivot * turn * pivot.inverse() * Location((foot.x, 0, 0)) * plane.location)


def junction() -> Junction:
    """Retourne où le tenon du pied traverse le cale-pied : de là, tout s'oriente."""
    foot, wedge = foot_plane(), wedge_plane()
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
    thickness += 2 * c.merit_profile.wedge.notch_play
    check_junction(reach, (center.X, center.Y), line, thickness)
    return Junction(
        reach,
        (line.dot(foot.x_dir), line.dot(foot.y_dir)),
        (center.X, center.Y),
        degrees(atan2(line.dot(wedge.y_dir), line.dot(wedge.x_dir))),
        thickness,
    )


def check_junction(
    reach: float,
    point: tuple[float, float],
    line: Vector,
    thickness: float,
) -> None:
    """Vérifie que l'encoche est à `wedge.notch_margin` des bords du cale-pied."""
    wedge = c.merit_profile.wedge
    along = wedge_plane().x_dir, wedge_plane().y_dir
    direction = line.dot(along[0]), line.dot(along[1])
    half_x = abs(direction[0]) * notch_length() / 2 + abs(direction[1]) * thickness / 2
    half_y = abs(direction[1]) * notch_length() / 2 + abs(direction[0]) * thickness / 2
    inside = (
        wedge.notch_margin <= point[0] - half_x
        and point[0] + half_x <= wedge_length() - wedge.notch_margin
        and abs(point[1]) + half_y <= wedge.width / 2 - wedge.notch_margin
    )
    if reach <= 0 or not inside:
        message = (
            "Le tenon du pied ne tombe pas dans l'encoche du cale-pied : il le traverse à "
            f"{point[0]:.1f} mm de son pli et {point[1]:.1f} mm de son axe "
            f"(cale-pied de {wedge_length()} sur {wedge.width} mm)"
        )
        raise ValueError(message)


def notch_length() -> float:
    """Retourne la longueur de l'encoche : celle du tenon, avec le jeu de chaque côté."""
    return c.merit_profile.foot.tab_width + 2 * c.merit_profile.wedge.notch_play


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


def cut_foot(sheet: BuildSheet) -> None:
    """
    Découpe le pied dans le panneau arrière : un rectangle dont le bas est le pli.

    Le pied est le milieu de son pli, à (`foot.x`, `foot.y`) du rivet. La découpe est un peu
    plus longue que lui, car le pli en consomme une partie à plat.
    """
    foot = c.merit_profile.foot
    height = foot_length() + foot_allowance()
    with BuildSketch(mode=Mode.PRIVATE) as window, Locations((foot.x, foot.y)):
        Rectangle(
            foot.width,
            height,
            rotation=foot.rotation,
            align=(Align.CENTER, Align.MIN),
        )
    z = back_panel_z(sheet)
    u.sketch_on(sheet, Plane((0, 0, z)), window.sketch, Mode.SUBTRACT)

    # Congés des 2 coins du bout de la découpe
    along, up = foot_axes()
    for side in (-1, 1):
        point = (
            foot.x + along[0] * side * foot.width / 2 + up[0] * height,
            foot.y + along[1] * side * foot.width / 2 + up[1] * height,
            z,
        )
        vertex = sheet.vertices().sort_by_distance(point)[0]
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
        fillet(notch.vertices(), min(c.construction.fillet.light, 0.45 * junc.thickness))
    u.sketch_on(sheet, u.to_sheet(wedge_plane()), notch.sketch, Mode.SUBTRACT)


def fold_foot(sheet: BuildSheet) -> None:
    """Plie le pied vers l'arrière, depuis le bas de sa découpe, et perce le cale-pied."""
    cut_foot(sheet)
    foot = c.merit_profile.foot
    target = foot.x, foot.y, back_panel_z(sheet)
    edge = sheet.rims().sort_by_distance(target)[0]

    # La découpe n'a pas d'épaisseur : le pli a la largeur du pied
    flange(edge, foot_length(), degrees(foot_angle()), length_from=LengthFrom.TANGENT)
    trim_foot(sheet)
    cut_notch(sheet)
