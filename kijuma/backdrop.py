"""Le cadran de fond : un papier fixe derrière les cadrans, tenu par le tenon droit."""

from math import cos, hypot, radians, sin
from typing import NamedTuple

from build123d import *

from . import config as c
from . import utils as u
from .strips import strips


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


def backdrop_face() -> Face:
    """
    Construit le contour du cadran de fond, dans le plan du présentoir.

    C'est un demi-disque du diamètre des cadrans, qui ne couvre que la partie visible par la
    découpe en V du panneau avant, dont la fenêtre du pied. Il est maintenu par le rivet, et
    par le tenon droit, que reçoit une fente. Son bord plat passe à
    `merit_profile.backdrop.slot_margin` sous la fente, et un anneau de la même largeur
    entoure le rivet.
    """
    radius, margin = u.dial_radius, c.merit_profile.backdrop.slot_margin
    low = slot_lowest() - margin
    ring = c.construction.rivets.diam / 2 + margin
    slot = backdrop_slot()
    with BuildSketch(mode=Mode.PRIVATE) as outline:
        Circle(radius)
        with Locations((0, low - radius)):
            Rectangle(4 * radius, 2 * radius, mode=Mode.SUBTRACT)
        Circle(ring)

        # Les coins du bord plat sont arrondis largement, ceux de l'anneau finement
        edge = [v for v in outline.vertices() if abs(v.Y - low) < u.TOLERANCE]
        corners = [v for v in edge if hypot(v.X, v.Y) > radius - 1]
        fillet(corners, c.construction.fillet.large)
        fillet([v for v in edge if v not in corners], c.construction.fillet.light)
        Circle(c.construction.rivets.diam / 2, mode=Mode.SUBTRACT)
    with BuildSketch(mode=Mode.PRIVATE) as window:
        with Locations(slot.center):
            Rectangle(slot.length, slot.width, rotation=slot.angle)

        # La fente est étroite : les arrondis de ses petits côtés tiennent dans sa largeur
        fillet(window.vertices(), min(c.construction.fillet.light, 0.45 * slot.width))
    return (outline.sketch - window.sketch).face()


def backdrop() -> Part:
    """Construit le cadran de fond, en papier, sur le plan XZ comme les cadrans."""
    return u.paper_sheet(backdrop_face())
