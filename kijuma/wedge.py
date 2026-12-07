"""Le cale-pied du présentoir : sa découpe et son pli."""

from math import cos, degrees, radians, sin

from build123d import *

from . import config as c
from . import utils as u
from .layout import back_panel_z, pick_vertex


def wedge_angle() -> float:
    """Retourne l'angle du pli du cale-pied, en radians."""
    return radians(c.merit_profile.wedge.angle)


def wedge_hinge_z() -> float:
    """Retourne la hauteur du pli du cale-pied, dans le repère de la tôle."""
    return -u.base_half + c.merit_profile.wedge.inset


def fold_plane(center: tuple[float, float], angle: float, *, down: bool = False) -> Plane:
    """
    Retourne le plan moyen d'un rabat plié vers l'arrière, autour de l'axe `center`.

    `center` est la position (y, z) de l'axe du pliage, `angle` l'angle total du rabat en
    radians : à 0, le rabat prolonge le panneau vers le haut, à 90° il part à l'horizontale,
    à 180° il le longe vers le bas. L'axe x du plan est le long du rabat, y est horizontal,
    vers la droite, et son origine est à la fin du pli, sur le plan moyen du rabat : c'est
    de là que est mesurée sa longueur, ce qui reste valable de 0° à 180°.

    Avec `down`, le rabat part du pli vers le bas : à 0° il prolonge le panneau vers le
    bas, et à 180° il le longe vers le haut.
    """
    # `outward` est la normale extérieure du rabat
    sign = -1 if down else 1
    along = 0, sin(angle), sign * cos(angle)
    outward = 0, -cos(angle), sign * sin(angle)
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


def wedge_plane() -> Plane:
    """Retourne le plan moyen du cale-pied : x le long du cale-pied, y horizontal."""
    return bend_plane(wedge_hinge_z(), wedge_angle())


def wedge_length() -> float:
    """Retourne la longueur du cale-pied, de la fin de son pli à son extrémité."""
    return c.merit_profile.wedge.height


def cut_wedge(sheet: BuildSheet) -> None:
    """Découpe en U du cale-pied, en bas du panneau arrière : son pli en est le bas."""
    # À plat, le cale-pied est un peu plus long : le pli en consomme une partie
    allowance = wedge_angle() * (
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
    """Arrondit les 2 coins de l'extrémité du cale-pied."""
    length, width = wedge_length(), c.merit_profile.wedge.width
    with BuildSketch(mode=Mode.PRIVATE) as full:
        Rectangle(length, width, align=(Align.MIN, Align.CENTER))
    with BuildSketch(mode=Mode.PRIVATE) as kept:
        Rectangle(length, width, align=(Align.MIN, Align.CENTER))
        for side in (-1, 1):
            fillet(
                pick_vertex(kept, (length, side * width / 2)),
                c.construction.fillet.large,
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
        degrees(wedge_angle()),
        length_from=LengthFrom.TANGENT,
    )
    trim_wedge(sheet)
