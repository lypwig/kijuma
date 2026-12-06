"""Le panneau avant du présentoir : sa découpe et ses coins arrondis."""

from build123d import *

from . import config as c
from . import utils as u
from .layout import tab_line_end
from .wrap import wrap_arc_start, wrap_tab_direction


def front_cutter() -> Sketch:
    """
    Construit l'esquisse à retirer du carré du panneau avant, pour en faire le rabat.

    Le panneau garde la matière sous les bords de la découpe en V, avec le disque central,
    et la pointe prolongée à gauche jusqu'à la découpe oblique. À gauche, le bord de la
    découpe est prolongé jusqu'au cercle de la gravure des cadrans, que le panneau longe
    ensuite vers le bas, jusqu'à la découpe oblique. Les formes débordent du carré, pour
    ne pas longer ses bords.
    """
    half, over = u.base_half, 1
    radius = u.tab_base_radius

    # Sous la droite oblique, qui passe par le rivet, le panneau descend jusqu'au côté,
    # qu'il déborde pour ne pas le longer
    bottom, outer, end = -half - over, -half - over, half + over
    dx, dy = wrap_tab_direction()
    slope = dy / dx

    with BuildSketch(mode=Mode.PRIVATE) as keep:
        # À gauche, le cercle de la gravure des cadrans : au-dessus de la droite oblique,
        # le rabat ne le dépasse pas. Au-dessus de la découpe en V, la matière est retirée
        # plus loin.
        Circle(radius)
        Polygon(
            (end, slope * end),
            (outer, slope * outer),
            (outer, bottom),
            (end, bottom),
            align=None,
        )

    # Sous les bords de la découpe en V : le secteur de la course, sauf le disque central
    reach = 2 * c.merit_profile.display_stand.width
    x, y = u.polar_point(reach, u.travel_margin)
    with BuildSketch(mode=Mode.PRIVATE) as cut:
        Polygon((0, 0), (x, y), (x, reach), (-x, reach), (-x, y), align=None)
        Circle(u.disc_radius, mode=Mode.SUBTRACT)

    # À droite, sous le bord de la découpe en V : tout ce qui dépasse du cercle du diamètre
    # des cadrans, au-dessus de la découpe oblique, symétrique de celle de gauche. Le
    # panneau y cache les onglets des cadrans, accessibles à gauche.
    with BuildSketch(mode=Mode.PRIVATE) as right:
        Polygon((0, 0), (-reach * dx, reach * dy), (reach, reach), (0, reach), align=None)
        Circle(u.dial_radius, mode=Mode.SUBTRACT)

    with BuildSketch() as sketch:
        Rectangle(
            4 * c.merit_profile.display_stand.width,
            4 * c.merit_profile.display_stand.width,
        )
        insert(keep.sketch_local, mode=Mode.SUBTRACT)
        insert(cut.sketch_local)
        insert(right.sketch_local)
    return sketch.sketch_local


def front_vertex(sheet: BuildSheet, point: tuple[float, float]) -> Vertex:
    """Retourne le sommet du panneau avant le plus proche du point (x, y), de face."""
    return sheet.vertices().sort_by_distance((*point, 0))[0]


def round_front(sheet: BuildSheet) -> None:
    """Arrondit les coins du panneau avant : sa découpe, ses côtés et son disque."""
    half = u.base_half

    # Le haut de l'arc, de chaque côté, où la découpe en V rejoint le cercle, et son pied,
    # où il rejoint la découpe oblique, qui prolonge le côté
    dx, dy = wrap_tab_direction()
    radius = u.dial_radius
    right = [u.polar_point(radius, u.travel_margin), (-radius * dx, radius * dy)]
    left = [(u.tab_base_radius * dx, u.tab_base_radius * dy), (-half, tab_line_end()[1])]
    for corner in [wrap_arc_start(), *right, (half, tab_line_end()[1]), *left]:
        fillet([front_vertex(sheet, corner)], c.construction.fillet.large)

    # Mini arrondis des coins rentrants, de part et d'autre du disque, où il rejoint les
    # bords de la découpe. La sélection est refaite après chaque arrondi : les sommets
    # changent.
    for side in (-1, 1):
        x, y = u.polar_point(u.disc_radius, u.travel_margin)
        fillet([front_vertex(sheet, (side * x, y))], c.construction.fillet.light)
