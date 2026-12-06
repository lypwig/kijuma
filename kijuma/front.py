"""Le panneau avant du présentoir : sa découpe et ses coins arrondis."""

from math import sqrt

from build123d import *

from . import config as c
from . import utils as u
from .layout import tab_line_end
from .wrap import (
    wrap_arc_start,
    wrap_band_start,
    wrap_hinge_point,
    wrap_tab_direction,
    wrap_tab_gap,
    wrap_tab_hinge,
    wrap_tab_limits,
    wrap_tab_out,
)


def front_cutter() -> Sketch:
    """
    Construit l'esquisse à retirer du carré du panneau avant, pour en faire le rabat.

    Le panneau garde la matière sous les bords de la découpe en V, avec le disque central,
    et la pointe prolongée à gauche jusqu'à la charnière du tenon gauche. À gauche, le bord
    de la découpe est prolongé jusqu'au cercle de la gravure des cadrans, que le panneau
    longe ensuite vers le bas. Les formes débordent du carré, pour ne pas longer ses bords.
    """
    half, over = u.base_half, 1
    left = half - c.merit_profile.display_stand.wrap_length
    first, second = wrap_tab_hinge()
    radius = u.tab_base_radius

    # Sous la droite de la charnière, le panneau est prolongé jusqu'à la pointe, assez dans
    # le panneau pour combler l'arrondi du coin rentrant. Cette droite prolonge la
    # charnière de part et d'autre du tenon : de l'arc au tenon, et du tenon au côté du
    # présentoir. Sous le tenon, le bord est celui du panneau arrière : le panneau descend
    # jusqu'au côté, qu'il déborde pour ne pas le longer.
    tip = left + c.construction.fillet.large + 1
    bottom, outer = -half - over, -half - over
    slope = (first[1] - second[1]) / (first[0] - second[0])

    def hinge(x: float) -> float:
        """Retourne la hauteur de la droite de la charnière à l'abscisse `x`."""
        return first[1] + slope * (x - first[0])

    with BuildSketch(mode=Mode.PRIVATE) as keep:
        # À gauche, le cercle de la gravure des cadrans : au-dessus de la droite de la
        # charnière, le rabat ne le dépasse pas. Au-dessus de la découpe en V, la matière
        # est retirée plus loin.
        Circle(radius)
        with Locations(((left + half + over) / 2, 0)):
            Rectangle(half + over - left, 2 * (half + over))
        Polygon(
            (tip, hinge(tip)),
            (outer, hinge(outer)),
            (outer, bottom),
            (tip, bottom),
            align=None,
        )

        # Entre le tenon et l'arc, le panneau monte jusqu'à la découpe oblique : la bande
        # qui sépare la charnière de la découpe recouvre le cadran. Son bout suit le
        # diamètre extérieur des cadrans, où elle s'arrête.
        nx, ny = wrap_tab_out()
        gap = wrap_tab_gap()
        sx, sy = wrap_hinge_point(wrap_tab_limits()[0] + 1)
        with BuildSketch(mode=Mode.PRIVATE) as band:
            Polygon(
                (sx, sy),
                (sx + gap * nx, sy + gap * ny),
                (0, 0),
                (-gap * nx, -gap * ny),
                align=None,
            )
            Circle(u.dial_radius, mode=Mode.INTERSECT)
        insert(band.sketch_local)

    # Sous les bords de la découpe en V : le secteur de la course, sauf le disque central
    reach = 2 * c.merit_profile.display_stand.size
    x, y = u.polar_point(reach, u.travel_margin)
    with BuildSketch(mode=Mode.PRIVATE) as cut:
        Polygon((0, 0), (x, y), (x, reach), (-x, reach), (-x, y), align=None)
        Circle(u.disc_radius, mode=Mode.SUBTRACT)

    # À droite, sous le bord de la découpe en V : tout ce qui dépasse du cercle du diamètre
    # des cadrans, au-dessus de la découpe oblique, symétrique de celle de gauche. Le
    # panneau y cache les onglets des cadrans, accessibles à gauche.
    dx, dy = wrap_tab_direction()
    with BuildSketch(mode=Mode.PRIVATE) as right:
        Polygon((0, 0), (-reach * dx, reach * dy), (reach, reach), (0, reach), align=None)
        Circle(u.dial_radius, mode=Mode.SUBTRACT)

    with BuildSketch() as sketch:
        Rectangle(
            4 * c.merit_profile.display_stand.size,
            4 * c.merit_profile.display_stand.size,
        )
        insert(keep.sketch_local, mode=Mode.SUBTRACT)
        insert(cut.sketch_local)
        insert(right.sketch_local)
    return sketch.sketch_local


def front_vertex(sheet: BuildSheet, point: tuple[float, float]) -> Vertex:
    """Retourne le sommet du panneau avant le plus proche du point (x, y), de face."""
    return sheet.vertices().sort_by_distance((*point, 0))[0]


def round_front(sheet: BuildSheet) -> None:
    """Arrondit les coins du panneau avant : sa découpe, son bord droit et son disque."""
    half = u.base_half

    # Le haut de l'arc, de chaque côté, où la découpe en V rejoint le cercle, et le pied de
    # celui de droite, où il rejoint la découpe oblique, qui prolonge le côté
    dx, dy = wrap_tab_direction()
    radius = u.dial_radius
    right = [u.polar_point(radius, u.travel_margin), (-radius * dx, radius * dy)]
    for corner in [wrap_arc_start(), *right, (half, tab_line_end()[1])]:
        fillet([front_vertex(sheet, corner)], c.construction.fillet.large)

    # Les coins de la bande qui recouvre le cadran : en haut, où son bord suit le cercle
    # du diamètre des cadrans, et en bas, où elle rejoint la charnière du tenon gauche.
    # Le bord de la charnière rejoint aussi le côté du présentoir, sous le tenon.
    dx, dy = wrap_tab_direction()
    corners = [wrap_band_start(), (u.dial_radius * dx, u.dial_radius * dy)]
    corners.append(wrap_hinge_point(wrap_tab_limits()[1]))

    # Le pied de la bande, où l'arc de la gravure rejoint la découpe oblique
    corners.append((u.tab_base_radius * dx, u.tab_base_radius * dy))

    # Le bas de la bande, où le cercle du diamètre des cadrans rejoint le bord gauche
    left = half - c.merit_profile.display_stand.wrap_length
    corners.append((left, -sqrt(u.dial_radius**2 - left**2)))
    for corner in corners:
        fillet([front_vertex(sheet, corner)], c.construction.fillet.large)

    # Mini arrondis des coins rentrants, de part et d'autre du disque, où il rejoint les
    # bords de la découpe. La sélection est refaite après chaque arrondi : les sommets
    # changent.
    for side in (-1, 1):
        x, y = u.polar_point(u.disc_radius, u.travel_margin)
        fillet([front_vertex(sheet, (side * x, y))], c.construction.fillet.light)
