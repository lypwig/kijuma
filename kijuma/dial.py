"""Construit le cadran servant à afficher le profil de mérite."""

from math import asin, degrees, hypot

from build123d import *

from . import config as c
from . import utils as u
from .smiley import mood
from .smiley import smiley_lines as smiley_lines_at


def disc_corners(vertices: ShapeList[Vertex]) -> list[Vertex]:
    """Retourne les sommets à arrondir finement : de part et d'autre du disque central."""
    return [p for p in vertices if hypot(p.X, p.Y) < u.disc_radius + 1]


def rounded_corners(vertices: ShapeList[Vertex], tab_angle: float) -> list[Vertex]:
    """Retourne les sommets à arrondir largement : coins extérieurs et onglet."""
    tab_radii = u.dial_radius, u.tab_base_radius
    tab_end = u.polar_vertices(vertices, tab_angle - 180, tab_radii)
    corners = tab_end

    # Les coins extérieurs du bord plat : le départ de l'onglet, à gauche, et le bout de
    # l'arc extérieur, à droite. Le premier est déjà arrondi sur le cadran sans onglet.
    outer = u.polar_vertices(vertices, 180, (tab_radii[1],))
    outer += u.polar_vertices(
        vertices,
        c.merit_profile.dials.outer_angle - 180,
        (tab_radii[0],),
    )
    return corners + [p for p in outer if p not in corners]


def window_face() -> Face:
    """
    Construit la fenêtre circulaire du disque central, dans l'esquisse du cadran.

    C'est un secteur d'anneau de largeur `merit_profile.dials.window_width`, concentrique
    au rivet, dont le bord extérieur est à `merit_profile.dials.window_margin` du bord du
    disque. Il s'étend sur `merit_profile.dials.window_angle`, centré à 270° : vers le
    demi-cercle extérieur, sous le bord plat. Ses coins sont arrondis, en large.
    """
    outer = u.disc_radius - c.merit_profile.dials.window_margin
    inner = outer - c.merit_profile.dials.window_width
    start = 270 - c.merit_profile.dials.window_angle / 2
    end = 270 + c.merit_profile.dials.window_angle / 2
    edges = [
        Edge.make_circle(outer, start_angle=start, end_angle=end),
        Edge.make_line(u.polar_point(outer, end), u.polar_point(inner, end)),
        Edge.make_circle(inner, start_angle=start, end_angle=end).reversed(),
        Edge.make_line(u.polar_point(inner, start), u.polar_point(outer, start)),
    ]
    face = Face(Wire(edges))
    return face.fillet_2d(c.construction.fillet.large, face.vertices())


def dial_sheet(tab_angle: float) -> tuple[Part, BuildSheet]:
    """
    Construit la tôle du cadran, côté +Y.

    Retourne la pièce épaissie et la tôle de référence, que l'on peut déplier.
    """
    thickness, radius = u.dial_thickness, c.construction.bend.radius
    with BuildPart() as builder:
        with (
            BuildSheet(
                Plane.XZ,
                thickness=thickness,
                bend_radius=radius,
            ) as sheet,
            BuildSketch() as sketch,
        ):
            Circle(u.disc_radius)
            Circle(u.tab_base_radius, -180, None)
            Circle(u.dial_radius, -180 + tab_angle, None)
            Circle(u.dial_radius, c.merit_profile.dials.outer_angle - 180, None)

            fillet(disc_corners(sketch.vertices()), c.construction.fillet.light)
            fillet(
                rounded_corners(sketch.vertices(), tab_angle),
                c.construction.fillet.large,
            )
            Circle(c.construction.rivets.diam / 2, mode=Mode.SUBTRACT)
            insert(window_face(), mode=Mode.SUBTRACT)
        thicken()
    return builder.part, sheet


def dial_angle(rank: int) -> float:
    """Retourne le décalage de l'onglet du cadran n° `rank`, en °, pour `dial`."""
    return rank * u.tab_step_angle


def dial(tab_angle: float) -> Part:
    """Construit le cadran configuré pour l'angle d'onglet donné."""
    sheet_part, _ = dial_sheet(tab_angle)

    # La tôle est construite côté +Y : on la retourne pour que la face gravée soit devant
    return Part(sheet_part.mirror(Plane.XZ))


def tab_start(rank: float) -> float:
    """
    Retourne l'angle, en °, où l'onglet du cadran n° `rank` commence dans l'esquisse.

    Le cadran n° 0 commence à 180° (côté gauche, vu de face), et chaque suivant, un pas
    d'onglet plus loin : un `rank` fractionnaire est une position dans la partie visible.
    """
    return 180 + rank * u.tab_step_angle


def smiley_placement(rank: int) -> tuple[tuple[float, float], float]:
    """
    Retourne le centre et l'angle du smiley du cadran n° `rank`, dans l'esquisse.

    Il est centré sur la partie visible de l'onglet, qui s'étend sur un pas angulaire à
    partir de 180° (côté gauche, vu de face), et tourné pour que sa bouche regarde le
    rivet.
    """
    angle = tab_start(rank + 0.5)
    center = u.polar_point(u.dial_radius - c.merit_profile.dials.tab_height / 2, angle)

    # La bouche est vers le bas du smiley : la tourner vers le rivet demande `angle - 90`
    return center, angle - 90


def smiley_lines(rank: int) -> list[Wire]:
    """Retourne les lignes du smiley du cadran n° `rank` : ses yeux, puis sa bouche."""
    center, angle = smiley_placement(rank)
    return smiley_lines_at(
        center,
        mood(rank, len(c.merit_profile.dials.labels)),
        c.merit_profile.dials.smiley_size,
        angle,
    )


def arc_start(rank: int) -> float:
    """
    Retourne l'angle de départ de l'arc gravé du cadran n° `rank`, en °.

    C'est le début de l'onglet, ou celui de l'arrondi de son pied, qui quitte le cercle un
    peu avant. Le cadran sans onglet démarre à 180°.
    """
    start = tab_start(rank)
    if not rank:
        return start
    radius = u.tab_base_radius
    return start - degrees(
        asin(c.construction.fillet.large / (radius + c.construction.fillet.large)),
    )


def arc_line(rank: int) -> Wire:
    """Retourne la ligne médiane de l'arc gravé du cadran n° `rank`, dans l'esquisse."""
    radius = u.tab_base_radius
    return Wire([Edge.make_circle(radius, start_angle=arc_start(rank), end_angle=360)])


def width_mark_line(rank: int) -> Wire:
    """
    Retourne la ligne du trait de largeur de l'onglet du cadran n° `rank`, dans l'esquisse.

    Ce trait va vers le rivet, sur l'onglet, entre le bord du cadran et l'arc gravé. Il est
    à un pas d'onglet (`tab_step_angle`) du début de l'onglet, après le smiley : il montre
    la largeur de la partie visible de l'onglet.
    """
    angle = tab_start(rank + 1)
    inner = u.tab_base_radius
    return Wire(
        [Edge.make_line(u.polar_point(inner, angle), u.polar_point(u.dial_radius, angle))],
    )


def engraving_marks(rank: int) -> list[Wire]:
    """
    Retourne les traits de gravure du patron du cadran n° `rank`.

    Son smiley, le trait de largeur de l'onglet, puis l'arc. Ce sont tous des lignes seules,
    que l'épaisseur du trait ne dédouble pas.
    """
    return [*smiley_lines(rank), width_mark_line(rank), arc_line(rank)]


def engraving(rank: int) -> Compound:
    """
    Construit la gravure de la face avant du cadran n° `rank` : smiley, trait et arc.

    Comme le cadran, elle est dans son repère local.
    """
    # Le plan XZ a sa normale vers -Y : la face avant du cadran est à y = -épaisseur
    plane = Plane.XZ.offset(u.dial_thickness)
    return u.engrave(engraving_marks(rank), plane)
