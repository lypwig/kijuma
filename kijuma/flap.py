"""Le rabat du présentoir : une fenêtre à rabat du panneau arrière, à droite du rivet."""

from math import cos, degrees, radians, sin

from build123d import *

from . import config as c
from . import utils as u
from .layout import back_panel_z, pick_vertex
from .wedge import bend_plane


def flap_angle() -> float:
    """Retourne l'angle du pli du rabat, en radians."""
    return radians(c.merit_profile.flap.angle)


def flap_allowance() -> float:
    """Retourne la longueur plane que consomme le pli du rabat, à plat."""
    return flap_angle() * (c.construction.bend.radius + c.materials.cardboard.thickness / 2)


def flap_axes() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les directions du pli et du rabat, dans le plan du panneau arrière."""
    angle = radians(c.merit_profile.flap.rotation)
    return (cos(angle), sin(angle)), (-sin(angle), cos(angle))


def flap_plane() -> Plane:
    """
    Retourne le plan moyen du rabat : x le long du rabat, y le long de son pli.

    C'est celui d'un rabat à plat vers le haut, amené au pied du rabat, puis tourné autour
    de lui, dans le sens trigonométrique vu de face.
    """
    flap = c.merit_profile.flap
    plane = bend_plane(flap.y, flap_angle())
    pivot = Location((flap.x, 0, flap.y))
    turn = Location((0, 0, 0), (0, -flap.rotation, 0))
    return Plane(pivot * turn * pivot.inverse() * Location((flap.x, 0, 0)) * plane.location)


def cut_flap(sheet: BuildSheet) -> None:
    """
    Découpe le rabat dans le panneau arrière : un rectangle dont le bas est le pli.

    Le pied du rabat est le milieu de son pli, à (`flap.x`, `flap.y`) du rivet. La découpe
    est un peu plus longue que le rabat, car le pli en consomme une partie à plat.
    """
    flap = c.merit_profile.flap
    height = flap.height + flap_allowance()
    with (
        BuildSketch(mode=Mode.PRIVATE) as window,
        Locations((flap.x, flap.y)),
    ):
        Rectangle(
            flap.width,
            height,
            rotation=flap.rotation,
            align=(Align.CENTER, Align.MIN),
        )
    z = back_panel_z(sheet)
    u.sketch_on(sheet, Plane((0, 0, z)), window.sketch, Mode.SUBTRACT)

    # Congés des 2 coins du bout de la découpe
    along, up = flap_axes()
    for side in (-1, 1):
        point = (
            flap.x + along[0] * side * flap.width / 2 + up[0] * height,
            flap.y + along[1] * side * flap.width / 2 + up[1] * height,
            z,
        )
        vertex = sheet.vertices().sort_by_distance(point)[0]
        fillet([vertex], c.construction.fillet.large)


def trim_flap(sheet: BuildSheet) -> None:
    """Arrondit les 2 coins du bout du rabat."""
    flap = c.merit_profile.flap
    with BuildSketch(mode=Mode.PRIVATE) as full:
        Rectangle(flap.height, flap.width, align=(Align.MIN, Align.CENTER))
    with BuildSketch(mode=Mode.PRIVATE) as kept:
        Rectangle(flap.height, flap.width, align=(Align.MIN, Align.CENTER))
        for side in (-1, 1):
            fillet(
                pick_vertex(kept, (flap.height, side * flap.width / 2)),
                c.construction.fillet.large,
            )
    u.sketch_on(sheet, u.to_sheet(flap_plane()), full.sketch - kept.sketch, Mode.SUBTRACT)


def fold_flap(sheet: BuildSheet) -> None:
    """Plie le rabat vers l'arrière, depuis le bas de sa découpe."""
    cut_flap(sheet)
    flap = c.merit_profile.flap
    target = flap.x, flap.y, back_panel_z(sheet)
    edge = sheet.rims().sort_by_distance(target)[0]

    # La découpe n'a pas d'épaisseur : le pli a la largeur du rabat
    flange(edge, flap.height, degrees(flap_angle()), length_from=LengthFrom.TANGENT)
    trim_flap(sheet)
