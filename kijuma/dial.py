"""Construit le cadran servant à afficher le profil de mérite."""

from math import asin, degrees, hypot

from build123d import *

from . import config as c
from . import utils as u
from .smiley import mood, smiley_faces
from .smiley import smiley_lines as smiley_lines_at
from .text import stroke_face


def slot_angles(slot_extra: float) -> tuple[float, float]:
    """Retourne les angles du début et de la fin de la fenêtre au bout de la fente."""
    start = 180 + slot_extra
    return start, start + c.dial_slot_step


def slot_window(start: float, end: float) -> Sketch:
    """Construit le bout de la fente : le secteur entre les angles `start` et `end`."""
    outer, inner = u.slot_radii
    arcs = [Edge.make_circle(r, start_angle=start, end_angle=end) for r in (outer, inner)]
    sides = [Edge.make_line(arcs[0] @ t, arcs[1] @ t) for t in (0, 1)]
    with BuildSketch() as sketch:
        insert(Face(Wire([*arcs, *sides])))
    return sketch.sketch_local


def rounded_corners(
    vertices: ShapeList[Vertex],
    tab_angle: float,
    slot_ends: tuple[float, ...],
) -> list[Vertex]:
    """Retourne les sommets à arrondir : disque central, coins extérieurs et onglet."""
    # Pas d'arrondis sur les bouts de la fente, ni à gauche du disque, où le bord plat le
    # rejoint
    slot = [p for a in slot_ends for p in u.polar_vertices(vertices, a, u.slot_radii)]
    slot += u.polar_vertices(vertices, 180, (u.disc_radius,))
    center = [p for p in vertices if hypot(p.X, p.Y) < u.disc_radius + 1]
    tab_radii = u.dial_radius, u.tab_base_radius
    tab_end = u.polar_vertices(vertices, tab_angle - 180, tab_radii)
    corners = [p for p in center if p not in slot] + tab_end

    # Les coins extérieurs du bord plat : le départ de l'onglet, à gauche, et le bout de
    # l'arc extérieur, à droite. Le premier est déjà arrondi sur le cadran sans onglet.
    outer = u.polar_vertices(vertices, 180, (tab_radii[1],))
    outer += u.polar_vertices(vertices, 0, (tab_radii[0],))
    return corners + [p for p in outer if p not in corners]


def notch_corners() -> list[tuple[float, float]]:
    """Retourne les coins du bord plat qui bordent l'entrée des entailles."""
    half = u.notch_half(c.base_right_strip_width)
    return [
        (sign * u.base_right_strip_pos + side * half, 0)
        for sign in (-1, 1)
        for side in (-1, 1)
    ]


def dial_sheet(tab_angle: float, slot_extra: float = 0) -> tuple[Part, BuildSheet]:
    """
    Construit la tôle du cadran, côté +Y.

    Retourne la pièce épaissie et la tôle de référence, que l'on peut déplier.
    """
    slot_start, slot_end = slot_angles(slot_extra)
    thickness, radius = c.cardboard_thickness, c.bend_radius
    with BuildPart() as builder:
        with (
            BuildSheet(Plane.XZ, thickness=thickness, bend_radius=radius) as sheet,
            BuildSketch() as sketch,
        ):
            Circle(u.disc_radius)
            Circle(u.tab_base_radius, -180, None)
            Circle(u.dial_radius, -180 + tab_angle, None)

            with BuildSketch(Rotation(90, 0, 0), mode=Mode.SUBTRACT):
                Circle(u.disc_radius, slot_start, None)
                Circle(u.slot_radii[1], mode=Mode.SUBTRACT)
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(slot_window(slot_start, slot_end))

            slot_ends = slot_start, slot_end
            fillet(rounded_corners(sketch.vertices(), tab_angle, slot_ends), c.fillet)
            Circle(c.rivet_diam / 2, mode=Mode.SUBTRACT)

            # Entailles aux deux bouts du bord plat, pour dégager le tenon du
            # présentoir
            with Locations((u.base_right_strip_pos, 0), (-u.base_right_strip_pos, 0)):
                Rectangle(
                    2 * u.notch_half(c.base_right_strip_width),
                    u.base_right_strip_drop,
                    align=(Align.CENTER, Align.MAX),
                    mode=Mode.SUBTRACT,
                )
            fillet(u.point_vertices(sketch.vertices(), notch_corners()), c.light_fillet)

            with Locations((u.dial_radius - c.dial_stop_loc, 0)):
                SlotOverall(*c.dial_stop_size)
        thicken()
    return builder.part, sheet


def dial_args(rank: int) -> tuple[float, float]:
    """
    Retourne les paramètres de `dial` et `dial_sheet` du cadran n° `rank`.

    Ce sont le décalage de son onglet et celui de sa fente, en °.
    """
    return rank * c.dial_tab_step, rank * c.dial_slot_step


def dial(tab_angle: float, slot_extra: float = 0) -> Part:
    """
    Construit le cadran configuré pour l'angle d'onglet donné.

    La fente en arc de cercle démarre toujours à 0°, comme la fenêtre du panneau avant,
    et son extrémité est prolongée de `slot_extra` degrés.
    """
    sheet_part, _ = dial_sheet(tab_angle, slot_extra)

    # La tôle est construite côté +Y : on la retourne pour que la face gravée soit devant
    return Part(sheet_part.mirror(Plane.XZ))


def tab_start(rank: float) -> float:
    """
    Retourne l'angle, en °, où l'onglet du cadran n° `rank` commence dans l'esquisse.

    Le cadran n° 0 commence à 180° (côté gauche, vu de face), et chaque suivant, un pas
    d'onglet plus loin : un `rank` fractionnaire est une position dans la partie visible.
    """
    return 180 + rank * c.dial_tab_step


def smiley_placement(rank: int) -> tuple[tuple[float, float], float]:
    """
    Retourne le centre et l'angle du smiley du cadran n° `rank`, dans l'esquisse.

    Il est centré sur la partie visible de l'onglet, qui s'étend sur un pas angulaire à
    partir de 180° (côté gauche, vu de face), et tourné pour que sa bouche regarde le
    rivet.
    """
    angle = tab_start(rank + 0.5)
    center = u.polar_point(u.dial_radius - c.dial_tab_height / 2, angle)

    # La bouche est vers le bas du smiley : la tourner vers le rivet demande `angle - 90`
    return center, angle - 90


def smiley_lines(rank: int) -> list[Wire]:
    """Retourne les lignes du smiley du cadran n° `rank` : ses yeux, puis sa bouche."""
    center, angle = smiley_placement(rank)
    return smiley_lines_at(center, mood(rank, len(c.dials)), c.dial_smiley_size, angle)


def smiley_outlines(rank: int) -> list[Face]:
    """Retourne les faces du smiley du cadran n° `rank`, dans l'esquisse."""
    center, angle = smiley_placement(rank)
    return smiley_faces(center, mood(rank, len(c.dials)), c.dial_smiley_size, angle)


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
    return start - degrees(asin(c.fillet / (radius + c.fillet)))


def arc_material(rank: int) -> Face:
    """
    Retourne la matière du cadran n° `rank` autour de l'arc de la base des onglets.

    C'est le secteur qui va du départ de l'onglet jusqu'au bout du cadran, sans l'arrondi
    du pied de l'onglet.
    """
    radius = u.tab_base_radius
    start = arc_start(rank)
    with BuildSketch() as sketch:
        Circle(radius + c.line_width, start - 360, None)

        # Le pied de l'onglet est un arrondi, tangent au cercle avant le bord de l'onglet
        if rank:
            with Locations(u.polar_point(radius + c.fillet, start)):
                Circle(c.fillet, mode=Mode.SUBTRACT)
    return sketch.face()


def arc_outline(rank: int) -> Face:
    """
    Retourne l'arc gravé à la base de l'onglet du cadran n° `rank`, dans l'esquisse.

    Centré sur le rivet, de la base des onglets pour rayon, il suit le contour du cadran,
    de l'arrondi du pied de l'onglet jusqu'au bout du cadran, à 360°.
    """
    radius = u.tab_base_radius

    # Les bouts arrondis du trait débordent de la matière : on le rogne sur son contour
    stroke = stroke_face(Wire([Edge.make_circle(radius, start_angle=170, end_angle=360)]))
    return (stroke & arc_material(rank)).face()


def arc_line(rank: int) -> Wire:
    """Retourne la ligne médiane de l'arc gravé du cadran n° `rank`, dans l'esquisse."""
    radius = u.tab_base_radius
    return Wire([Edge.make_circle(radius, start_angle=arc_start(rank), end_angle=360)])


def width_mark_line(rank: int) -> Wire:
    """
    Retourne la ligne du trait de largeur de l'onglet du cadran n° `rank`, dans l'esquisse.

    Ce trait va vers le rivet, sur l'onglet, entre le bord du cadran et l'arc gravé. Il est
    à un pas d'onglet (`dial_tab_step`) du début de l'onglet, après le smiley : il montre
    la largeur de la partie visible de l'onglet.
    """
    angle = tab_start(rank + 1)
    inner = u.tab_base_radius
    return Wire(
        [Edge.make_line(u.polar_point(inner, angle), u.polar_point(u.dial_radius, angle))],
    )


def width_mark_outline(rank: int) -> Face:
    """Retourne le trait de largeur de l'onglet du cadran n° `rank`, épaissi."""
    return stroke_face(width_mark_line(rank))


def engraving_marks(rank: int) -> list[Face | Wire]:
    """
    Retourne les traits de gravure du patron du cadran n° `rank`.

    Son smiley, le trait de largeur de l'onglet, puis l'arc. Ce sont tous des lignes seules,
    que l'épaisseur du trait ne dédouble pas.
    """
    return [*smiley_lines(rank), width_mark_line(rank), arc_line(rank)]


def engraving_outlines(rank: int) -> list[Face]:
    """Retourne les faces gravées sur le cadran n° `rank` : smiley, trait, arc."""
    return [*smiley_outlines(rank), width_mark_outline(rank), arc_outline(rank)]


def engraving(rank: int) -> Part:
    """
    Construit la gravure de la face avant du cadran n° `rank` : smiley, trait et arc.

    Comme le cadran, elle est dans son repère local.
    """
    # Le plan XZ a sa normale vers -Y : la face avant du cadran est à y = -épaisseur
    plane = Plane.XZ.offset(c.cardboard_thickness)
    return u.engrave(engraving_outlines(rank), plane, c.cardboard_thickness / 10)
