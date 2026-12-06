"""Le cadran de fond : un papier fixe derrière les cadrans, tenu par le tenon droit."""

from math import acos, atan2, cos, degrees, hypot, pi, radians, sin, sqrt
from typing import NamedTuple

from build123d import *

from . import config as c
from . import utils as u
from .strips import back_window_level, strips


class Slot(NamedTuple):
    """La fente du cadran de fond, où passe le mur du tenon droit."""

    center: tuple[float, float]  # centre du mur du tenon, dans le plan du présentoir
    angle: float  # direction du mur, en °
    length: float  # longueur de la fente, le long du mur
    width: float  # largeur de la fente, en travers du mur


def backdrop_slot() -> Slot:
    """
    Retourne où le mur du tenon droit traverse le papier de fond.

    Le tenon plie vers l'arrière depuis le bord libre du panneau avant, sous le bord de la
    découpe en V : son mur est un carton qui traverse la pile, derrière le dernier cadran,
    avant le panneau arrière. La fente le reçoit, avec `merit_profile.backdrop.slot_play`
    de jeu de chaque côté.
    """
    thickness, radius = c.materials.cardboard.thickness, c.construction.bend.radius
    play = c.merit_profile.backdrop.slot_play
    strip = strips()[0]

    # Le mur est à `rayon + demi-épaisseur` du bord libre, vers le bord de la découpe
    along = u.polar_point(1, strip.angle)
    normal = -along[1], along[0]
    reach = radius + thickness / 2
    center = strip.center[0] + normal[0] * reach, strip.center[1] + normal[1] * reach
    return Slot(center, strip.angle, strip.width + 2 * play, thickness + 2 * play)


def slot_lowest() -> float:
    """Retourne la hauteur du point le plus bas de la fente, par rapport au rivet."""
    slot = backdrop_slot()
    angle = radians(slot.angle)
    half = (slot.length / 2) * abs(sin(angle)) + (slot.width / 2) * abs(cos(angle))
    return slot.center[1] - half


def tangent_point(
    point: tuple[float, float],
    radius: float,
    side: int,
) -> tuple[float, float]:
    """
    Retourne où la tangente au cercle de centre le rivet, menée de `point`, le touche.

    `side` choisit la tangente qui passe sous le cercle, à gauche (-1) ou à droite (1) : le
    point de contact est du côté du bas du cercle.
    """
    distance = hypot(*point)
    angle = atan2(point[1], point[0]) % (2 * pi) + side * -acos(radius / distance)
    return radius * cos(angle), radius * sin(angle)


def backdrop_outline() -> Face:
    """
    Construit le contour du fond, sans le rivet ni la fente.

    C'est un disque du diamètre des cadrans, un peu plus que demi, et un anneau autour du
    rivet. Les bords du bas relient le disque à l'anneau en lui étant tangents, pour ne pas
    faire d'angle. À gauche, la tangente passe par le bord haut de la découpe du panneau
    arrière, à la limite du disque que ce panneau laisse intact, et elle est au-dessus
    au-delà. À droite, elle passe par le bord du disque, à `slot_margin` sous la fente.
    """
    radius, margin = u.dial_radius, c.merit_profile.backdrop.slot_margin
    ring = c.construction.rivets.diam / 2 + margin
    level = back_window_level()
    edge = -sqrt(u.tab_base_radius**2 - level**2), level
    low = min(level, slot_lowest() - margin)
    right = sqrt(radius**2 - low**2), low

    # À gauche, la tangente prolongée jusqu'au bord du disque
    touch_left = tangent_point(edge, ring, -1)
    along = (edge[0] - touch_left[0], edge[1] - touch_left[1])
    norm = hypot(*along)
    along = along[0] / norm, along[1] / norm
    half = edge[0] * along[0] + edge[1] * along[1]
    reach = -half + sqrt(half**2 - hypot(*edge) ** 2 + radius**2)
    left = edge[0] + reach * along[0], edge[1] + reach * along[1]
    touch_right = tangent_point(right, ring, 1)

    def angle(point: tuple[float, float]) -> float:
        return degrees(atan2(point[1], point[0]))

    wire = Wire(
        [
            Edge.make_line((*left, 0), (*touch_left, 0)),
            Edge.make_circle(
                ring,
                start_angle=angle(touch_left) % 360,
                end_angle=angle(touch_right) % 360,
            ),
            Edge.make_line((*touch_right, 0), (*right, 0)),
            Edge.make_circle(radius, start_angle=angle(right), end_angle=angle(left) % 360),
        ],
    )
    face = Face(wire)

    # Les 2 coins du bout du disque sont arrondis largement
    corners = [v for v in face.vertices() if hypot(v.X, v.Y) > radius - 1]
    return face.fillet_2d(c.construction.fillet.large, corners)


def backdrop_face() -> Face:
    """
    Construit le contour du cadran de fond, dans le plan du présentoir.

    C'est un demi-disque du diamètre des cadrans, qui ne couvre que la partie visible par la
    découpe en V du panneau avant, dont la fenêtre du pied. Il est maintenu par le rivet, et
    par le tenon droit, que reçoit une fente. Les bords du bas, tangents à l'anneau qui
    entoure le rivet, évitent les angles.
    """
    slot = backdrop_slot()
    with BuildSketch(mode=Mode.PRIVATE) as hole:
        Circle(c.construction.rivets.diam / 2)
    with BuildSketch(mode=Mode.PRIVATE) as window:
        with Locations(slot.center):
            Rectangle(slot.length, slot.width, rotation=slot.angle)

        # La fente est étroite : les arrondis de ses petits côtés tiennent dans sa largeur
        fillet(window.vertices(), min(c.construction.fillet.light, 0.45 * slot.width))
    return (backdrop_outline() - hole.sketch - window.sketch).face()


def backdrop() -> Part:
    """Construit le cadran de fond, en papier, sur le plan XZ comme les cadrans."""
    return u.paper_sheet(backdrop_face())
