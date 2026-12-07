"""Le rabat du dos : une fenêtre du panneau arrière, dont le rabat se plie vers le bas."""

from math import cos, degrees, hypot, radians

from build123d import *

from . import config as c
from . import utils as u
from .layout import back_panel_z, pick_vertex, top_arc_radius
from .wedge import bend_plane

EDGE_MARGIN = 3  # mm, matière entre le haut de la fenêtre (le pli) et le bord du carton
TEXT_MARGIN = 3  # mm, matière entre le rabat plié et le texte du dos


def flap_angle() -> float:
    """Retourne l'angle du pli du rabat, en radians."""
    return radians(c.merit_profile.flap.angle)


def flap_allowance() -> float:
    """Retourne la longueur plane que consomme le pli du rabat, à plat."""
    return flap_angle() * (c.construction.bend.radius + c.materials.cardboard.thickness / 2)


def window_height() -> float:
    """Retourne la hauteur de la fenêtre : celle du rabat, et ce que le pli consomme."""
    return c.merit_profile.flap.height + flap_allowance()


def window_top() -> float:
    """Retourne la hauteur du haut de la fenêtre, au-dessus du rivet."""
    return c.merit_profile.flap.y + window_height()


def flap_bottom() -> float:
    """
    Retourne la hauteur du point le plus bas du rabat plié, au-dessus du rivet.

    À 180°, le rabat se couche vers le bas sur le dos : son bout est à `flap.height` sous
    le pli. Il ne peut pas être plus haut que le pli.
    """
    flap = c.merit_profile.flap
    return min(flap.y, flap.y + flap.height * cos(flap_angle()))


def flap_plane() -> Plane:
    """Retourne le plan moyen du rabat : x le long du rabat, y horizontal."""
    return bend_plane(c.merit_profile.flap.y, flap_angle())


def window_limit() -> float:
    """
    Retourne la distance du rivet que le haut de la fenêtre ne doit pas dépasser.

    Elle est à `EDGE_MARGIN` avant le bord du carton, sinon il resterait trop peu de
    matière, et au plus au bord des cadrans, sinon le trou se verrait de face.
    """
    return min(u.dial_radius, top_arc_radius() - EDGE_MARGIN)


def check_flap() -> None:
    """Vérifie que le haut de la fenêtre du rabat reste à sa place, loin du bord."""
    flap = c.merit_profile.flap
    reach = hypot(flap.width / 2, window_top())
    if reach > window_limit():
        message = (
            "La fenêtre du rabat sort du diamètre des cadrans, ou est trop près du bord du "
            f"carton : son haut est à {reach:.1f} mm du rivet, pour "
            f"{window_limit():.1f} mm au plus"
        )
        raise ValueError(message)
    # Le trou est dans le rabat, sans toucher son pli
    radius = flap.hole_diameter / 2
    if flap.height - flap.hole_distance - radius <= 0 or flap.hole_distance < radius:
        message = (
            f"Le trou du rabat (diamètre {flap.hole_diameter:.4g}, centré à "
            f"{flap.hole_distance:.4g} du bout) ne tient pas dans le rabat, haut de "
            f"{flap.height:.4g}"
        )
        raise ValueError(message)


def cut_flap(sheet: BuildSheet) -> None:
    """Découpe la fenêtre du rabat dans le panneau arrière : son pli en est le bas."""
    check_flap()
    width, height = c.merit_profile.flap.width, window_height()
    with (
        BuildSketch(mode=Mode.PRIVATE) as window,
        Locations((0, c.merit_profile.flap.y + height / 2)),
    ):
        Rectangle(width, height)
    z = back_panel_z(sheet)
    u.sketch_on(sheet, Plane((0, 0, z)), window.sketch, Mode.SUBTRACT)

    # Congés des 2 coins du haut de la fenêtre, au bout du rabat
    for side in (-1, 1):
        point = side * width / 2, window_top(), z
        vertex = sheet.vertices().sort_by_distance(point)[0]
        fillet([vertex], c.construction.fillet.large)


def cut_hole(sheet: BuildSheet) -> None:
    """Perce le trou du rabat, centré, à `merit_profile.flap.hole_distance` de son bout."""
    flap = c.merit_profile.flap
    with (
        BuildSketch(mode=Mode.PRIVATE) as hole,
        Locations(
            (flap.height - flap.hole_distance, 0),
        ),
    ):
        Circle(flap.hole_diameter / 2)
    u.sketch_on(sheet, u.to_sheet(flap_plane()), hole.sketch, Mode.SUBTRACT)


def trim_flap(sheet: BuildSheet) -> None:
    """Arrondit les 2 coins du bout du rabat."""
    length, width = c.merit_profile.flap.height, c.merit_profile.flap.width
    with BuildSketch(mode=Mode.PRIVATE) as full:
        Rectangle(length, width, align=(Align.MIN, Align.CENTER))
    with BuildSketch(mode=Mode.PRIVATE) as kept:
        Rectangle(length, width, align=(Align.MIN, Align.CENTER))
        for side in (-1, 1):
            fillet(
                pick_vertex(kept, (length, side * width / 2)),
                c.construction.fillet.large,
            )
    u.sketch_on(sheet, u.to_sheet(flap_plane()), full.sketch - kept.sketch, Mode.SUBTRACT)


def fold_flap(sheet: BuildSheet) -> None:
    """Plie le rabat vers l'arrière, depuis le bas de la fenêtre."""
    cut_flap(sheet)
    target = 0, c.merit_profile.flap.y, back_panel_z(sheet)
    edge = sheet.rims().filter_by(Axis.X).sort_by_distance(target)[0]

    # La fenêtre n'a pas d'épaisseur : le pli a la largeur du rabat
    flange(
        edge,
        c.merit_profile.flap.height,
        degrees(flap_angle()),
        length_from=LengthFrom.TANGENT,
    )
    trim_flap(sheet)
    cut_hole(sheet)
