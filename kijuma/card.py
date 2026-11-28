"""La carte graduée, en papier fin, aux bouts arrondis, plaquée contre le rabat."""

from math import cos, radians, sin

from build123d import *

from . import utils as u
from . import values as v
from .base import wrap_fold, wrap_slot_drops


def card_centers_gap() -> float:
    """Retourne l'écart entre les centres des bouts : du rivet à la fente du bas."""
    return -min(wrap_slot_drops())


def card_outline() -> Face:
    """Construit le contour de la carte, debout, centré sur l'origine."""
    diameter = 2 * u.disc_radius
    with BuildSketch() as sketch:
        SlotOverall(card_centers_gap() + diameter, diameter, rotation=90)
    return sketch.sketch.face()


def tick_angles() -> list[float]:
    """Retourne les angles des traits de la graduation, répartis sur les 180° du haut."""
    count = v.card_tick_count
    return [180 * i / (count - 1) for i in range(count)] if count > 1 else [90.0]


def tick_ends(angle: float) -> tuple[tuple[float, float], ...]:
    """Retourne les bouts, intérieur puis extérieur, du trait radial à `angle` degrés."""
    # Les traits rayonnent depuis le rivet, centre du bout du haut de la carte
    center = 0, card_centers_gap() / 2
    outer = u.disc_radius - v.card_tick_margin
    radius = outer - v.card_tick_length, outer
    return tuple(
        (center[0] + r * cos(radians(angle)), center[1] + r * sin(radians(angle)))
        for r in radius
    )


def card_ticks() -> list[Wire]:
    """Construit les traits de la graduation, à graver, centrés comme le contour."""
    return [Wire([Edge.make_line(*tick_ends(angle))]) for angle in tick_angles()]


def card_location() -> Location:
    """
    Retourne la place de la carte sur l'assemblage.

    Elle est plaquée contre la face avant du rabat replié, et son bout du haut est centré
    sur le rivet : il épouse ainsi l'arrondi du disque des cadrans. Elle suit le rabat quand
    celui-ci est ouvert.
    """
    wrap_front = u.cover_offset + u.min_gap + v.cardboard_thickness
    folded = Location((0, -wrap_front, -card_centers_gap() / 2))
    return wrap_fold() * folded


def card() -> Compound:
    """Construit la carte graduée : le papier et sa graduation sur la face avant."""
    # Le plan XZ a sa normale vers -Y, vers l'avant : le papier va de y = -épaisseur à 0
    with BuildPart() as paper_builder:
        with BuildSketch(Plane.XZ.offset(v.paper_thickness)):
            insert(card_outline())
        extrude(amount=-v.paper_thickness)
    paper = paper_builder.part
    paper.label = v.card[0]
    paper.color = Color(*v.card[1])

    # Chaque trait est un petit rectangle, de la largeur de la gravure
    with BuildPart() as ticks_builder:
        with BuildSketch(Plane.XZ.offset(v.paper_thickness)):
            for angle in tick_angles():
                (x0, y0), (x1, y1) = tick_ends(angle)
                with Locations(((x0 + x1) / 2, (y0 + y1) / 2)):
                    Rectangle(v.card_tick_length, v.card_tick_width, rotation=angle)
        extrude(amount=v.paper_thickness / 10)
    ticks = ticks_builder.part
    ticks.label = v.card_ticks[0]
    ticks.color = Color(*v.card_ticks[1])

    group = Compound(label=v.card_group_label, children=[paper, ticks])
    group.locate(card_location())
    return group
