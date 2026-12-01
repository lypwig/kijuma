"""Construit le cadran servant à afficher le profil de mérite."""

from functools import cache
from itertools import pairwise
from math import acos, asin, atan2, ceil, cos, degrees, floor, hypot, radians, sin, tan

from build123d import *

from . import config as c
from . import utils as u
from .smiley import mood, smiley_faces
from .smiley import smiley_lines as smiley_lines_at
from .text import stroke_face


def pawl_angles(slot_extra: float) -> tuple[float, float]:
    """Retourne les angles du début et de la fin de la fenêtre du cliquet."""
    start = 180 + slot_extra
    return start, start + c.dial_slot_step


def pawl_hinge(start: float, end: float) -> tuple[float, float, float]:
    """Retourne l'angle médian, le demi-angle et le rayon de la corde du cliquet."""
    half = radians((end - start) / 2)
    return radians((start + end) / 2), half, u.disc_radius * cos(half)


def pawl_window(start: float, end: float) -> Sketch:
    """Construit le bout de la fente, dont le bord extérieur est une corde et non un arc."""
    outer, inner = u.slot_radii
    points = [
        u.polar_point(r, a)
        for r, a in ((inner, start), (outer, start), (outer, end), (inner, end))
    ]
    with BuildSketch() as sketch:
        Polygon(*points, align=None)
    return sketch.sketch_local


def fold_pawl(sheet: BuildSheet, edge: Edge | ShapeList[Edge], depth: float) -> None:
    """Plie le cliquet vers l'avant depuis le bord, puis rabat son bout vers le centre."""
    flange(edge, depth, -90, gaps=c.dial_pawl_gap, length_from=LengthFrom.INNER_SHARP)
    tip = sheet.rims().filter_by(GeomType.LINE).sort_by(Axis.Z)[0]
    flange(tip, c.dial_pawl_fold, 90)


def pawl_span(depth: float) -> tuple[float, float]:
    """Retourne la longueur développée du cliquet et son retrait une fois replié."""
    # Mesuré sur une tôle d'essai pliée comme le cadran : le dépliage tient compte des
    # rayons de pliage, et le retrait est la distance entre la charnière et le bout.
    size = 10
    thickness, radius = c.cardboard_thickness, c.bend_radius
    with BuildSheet(Plane.XZ, thickness=thickness, bend_radius=radius) as sheet:
        with BuildSketch():
            Rectangle(size, size)
        fold_pawl(sheet, sheet.rims().group_by(Axis.Y)[0], depth)
        reach = -size / 2 - min(p.Y for p in sheet.vertices())
        flat, _ = unfold()
    box = flat.bounding_box()
    return box.max.Y - box.min.Y - size, reach


def pawl_pocket(pawl_start: float, end: float, depth: float) -> Sketch:
    """Construit l'empreinte du cliquet déplié, à retirer du disque central."""
    # Déplié, le cliquet repartirait de sa charnière vers le centre du cadran, sur le
    # disque : sans ce vide, le développé se superposerait à lui-même. Le bout rabattu est
    # taillé selon les côtés radiaux du secteur, l'empreinte suit donc le même trapèze.
    mid, half, hinge = pawl_hinge(pawl_start, end)
    slope = tan(half)  # demi-largeur du secteur par unité de rayon
    width = u.disc_radius * sin(half) - c.dial_pawl_gap  # le pli est retiré à chaque bout
    length, reach = pawl_span(depth)

    # Le bout rabattu rétrécit dès que le secteur devient plus étroit que le cliquet
    bend = max(0, length - reach + c.dial_pawl_gap / slope)
    tip = min(width, (hinge - reach) * slope)  # demi-largeur au bout du cliquet
    outline = [
        (0, width),
        (bend, width),
        (length, tip),
        (length, -tip),
        (bend, -width),
        (0, -width),
    ]
    points = [
        (
            (hinge - s) * cos(mid) - h * sin(mid),
            (hinge - s) * sin(mid) + h * cos(mid),
        )
        for s, h in outline
    ]
    with BuildSketch() as sketch:
        Polygon(*points, align=None)
    return sketch.sketch_local


@cache
def cover_disc_diam() -> float:
    """
    Retourne le diamètre du disque denté du battant, aux dents épousant celles des cliquets.

    Les sommets des dents du cliquet, au plus près du centre, tombent dans les creux du
    disque, et les sommets du disque dans les creux du cliquet, plus profonds d'une dent :
    le rayon du disque est donc celui du bout du cliquet, plus une profondeur de dent.
    """
    start, end = pawl_angles(0)
    _, _, hinge = pawl_hinge(start, end)
    _, reach = pawl_span(c.dial_pawl_depth)
    return 2 * (hinge - reach + c.teeth_depth)


def pawl_teeth_points(start: float, end: float, depth: float) -> list[tuple[float, float]]:
    """Retourne les points (abscisse, profondeur) du zigzag des dents du bout rabattu."""
    # Le bout rabattu est un segment perpendiculaire à la direction médiane du secteur,
    # à la distance `charnière - retrait` du centre, aussi large que le secteur à ce rayon
    mid, half, hinge = pawl_hinge(start, end)
    _, reach = pawl_span(depth)
    radius = hinge - reach
    width = 2 * radius * tan(half)
    tooth = c.teeth_depth

    # Les dents s'emboîtent dans celles du disque denté, dont les sommets sont sur les
    # crans : les sommets du bout sont entre deux crans, et ses creux sur les crans. Une
    # dent est à l'abscisse `distance * tan(angle - direction médiane)`, la distance étant
    # celle de son sommet au centre, ou celle de son creux, plus profond d'une dent.
    step = radius * radians(u.notch_step)  # pas approché, au milieu du bout

    def across(notch: float, distance: float) -> float:
        return distance * tan(radians(notch * u.notch_step) - mid)

    # Dents entières seulement, à une dent de chaque bord : le zigzag y finit par une
    # demi-dent descendante, qui se prolonge à fond de dent jusqu'au bord du cliquet
    notches = [
        k
        for k in range(
            floor((degrees(mid) - 90) / u.notch_step),
            ceil((degrees(mid) + 90) / u.notch_step),
        )
        if abs(across(k + 0.5, radius)) <= width / 2 - step
    ]
    if not notches:
        return []
    edge = width / 2 + 1  # au-delà du bord du cliquet, pour couper franchement
    deep = radius + tooth
    points = [(-edge, tooth), (across(notches[0], deep), tooth)]
    for k in notches:
        points += [(across(k + 0.5, radius), 0), (across(k + 1, deep), tooth)]
    return [*points, (edge, tooth)]


def pawl_teeth(start: float, end: float, depth: float) -> Sketch | None:
    """Construit la matière à retirer du bout du cliquet pour y faire des dents."""
    points = pawl_teeth_points(start, end, depth)
    if not points:
        return None
    mid, _, hinge = pawl_hinge(start, end)
    radius = hinge - pawl_span(depth)[1]  # distance du bout du cliquet au centre

    # Les dents sont creusées vers la charnière, le zigzag est refermé côté extérieur
    def place(offset: float, across: float) -> tuple[float, float]:
        along = radius + offset
        return (
            along * cos(mid) - across * sin(mid),
            along * sin(mid) + across * cos(mid),
        )

    zigzag = [place(tooth, across) for across, tooth in points]
    outline = zigzag + [place(-1, across) for across, _ in reversed(points)]
    with BuildSketch(mode=Mode.PRIVATE) as sketch:
        Polygon(*outline, align=None)
    return sketch.sketch_local


def pawl_clip(start: float, end: float) -> Sketch:
    """Construit la matière à retirer du bout du cliquet, hors du secteur."""
    # Les côtés du secteur sont radiaux : les bouts rabattus de deux cliquets voisins,
    # qui convergent vers le centre, se touchent ainsi sur toute leur longueur.
    size = c.dial_diam
    points = [(0, 0)] + [u.polar_point(size, a) for a in (start, (start + end) / 2, end)]
    with BuildSketch(mode=Mode.PRIVATE) as sketch:
        Rectangle(4 * size, 4 * size)
        Polygon(*points, align=None, mode=Mode.SUBTRACT)
    return sketch.sketch_local


def trim_pawl(sheet: BuildSheet, start: float, end: float, depth: float) -> None:
    """Taille le bout rabattu du cliquet en trapèze, et y fait les dents."""
    # Le bout rabattu est la face de la tôle la plus éloignée du disque, et parallèle à lui
    tip = max(sheet.flats(), key=lambda f: abs(f.center().Z))
    mid = Plane((0, 0, tip.center().Z), x_dir=(1, 0, 0), z_dir=(0, 0, 1))
    u.sketch_on(sheet, mid, pawl_clip(start, end), Mode.SUBTRACT)
    teeth = pawl_teeth(start, end, depth)
    if teeth is not None:
        u.sketch_on(sheet, mid, teeth, Mode.SUBTRACT)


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


def pawl_corner_cut(sketch: BuildSketch, pawl_start: float) -> Face:
    """
    Construit la matière à retirer pour arrondir le coin du cliquet (`light_fillet`).

    Le coin est sur le rayon intérieur de la fente, là où le bord de l'empreinte du cliquet
    la rejoint, juste avant le bout de la fenêtre. Il est trop proche du pli du bord de
    l'empreinte pour que `fillet` l'arrondisse : l'arrondi est construit à la main, tangent
    à l'arc de la fente et au premier bord droit assez long pour le porter.
    """
    inner, radius = u.slot_radii[1], c.light_fillet

    def angle(v: Vertex) -> float:
        return degrees(atan2(v.Y, v.X)) % 360

    corner = next(
        Vector(v.X, v.Y)
        for v in sketch.vertices()
        if abs(hypot(v.X, v.Y) - inner) < u.TOLERANCE / 10
        and 0 < pawl_start - angle(v) < u.notch_step
    )

    # Le long de l'arc de la fente, vers l'extérieur de la fenêtre
    a = atan2(corner.Y, corner.X)
    along_arc = Vector(sin(a), -cos(a))

    # Le premier bord droit du cliquet est à suivre depuis le coin, jusqu'à ce qu'un bord
    # soit assez long pour que l'arrondi s'y arrête
    lines = [e for e in sketch.edges() if e.geom_type == GeomType.LINE]
    here, reach, along_edge, start = corner, 0.0, None, corner
    path = [corner]  # les bouts des bords trop courts, que le retrait longe
    while along_edge is None:
        edge = min(lines, key=lambda e: min((e @ 0 - here).length, (e @ 1 - here).length))
        ends = sorted((edge @ 0, edge @ 1), key=lambda p: (p - here).length)
        near, far = ends
        direction = (far - near).normalized()
        gap = (near - here).length
        if reach == 0 and gap > u.TOLERANCE:
            break

        # Avance jusqu'au bout du bord, sauf s'il porte déjà l'arrondi
        angle_between = acos(max(-1, min(1, along_arc.dot(direction))))
        tangent = radius / tan(angle_between / 2)
        if reach + (far - near).length >= tangent:
            along_edge, start = direction, near
        else:
            reach += (far - near).length
            lines.remove(edge)
            here = far
            path.append(far)
    assert along_edge is not None, "le bord du cliquet ne part pas du coin"

    # Le coin est reporté sur la droite du bord qui porte l'arrondi
    apex = start + along_edge * (corner - start).dot(along_edge)
    angle_between = acos(along_arc.dot(along_edge))
    tangent = radius / tan(angle_between / 2)
    bisector = (along_arc + along_edge).normalized()
    center = apex + bisector * (radius / sin(angle_between / 2))
    first, last = apex + along_arc * tangent, apex + along_edge * tangent
    middle = center - bisector * radius

    # Du coin, le long des bords courts, puis l'arrondi, et retour au coin
    path.append(last)
    edges = [Edge.make_line(a, b) for a, b in pairwise(path)]
    edges += [
        Edge.make_three_point_arc(last, middle, first),
        Edge.make_line(first, path[0]),
    ]
    return Face(Wire(edges))


def notch_corners() -> list[tuple[float, float]]:
    """Retourne les coins du bord plat qui bordent l'entrée des entailles."""
    half = u.notch_half(c.base_right_strip_width)
    return [
        (sign * u.base_right_strip_pos + side * half, 0)
        for sign in (-1, 1)
        for side in (-1, 1)
    ]


def dial_sheet(
    tab_angle: float,
    slot_extra: float = 0,
    pawl_extra: float = 0,
) -> tuple[Part, BuildSheet]:
    """
    Construit la tôle du cadran, côté +Y.

    Retourne la pièce épaissie et la tôle de référence, que l'on peut déplier.
    """
    pawl_start, slot_length = pawl_angles(slot_extra)
    depth = c.dial_pawl_depth + pawl_extra
    thickness, radius = c.cardboard_thickness, c.bend_radius
    with BuildPart() as builder:
        with BuildSheet(Plane.XZ, thickness=thickness, bend_radius=radius) as sheet:
            with BuildSketch() as sketch:
                Circle(u.disc_radius)
                Circle(u.tab_base_radius, -180, None)
                Circle(u.dial_radius, -180 + tab_angle, None)

                with BuildSketch(Rotation(90, 0, 0), mode=Mode.SUBTRACT):
                    Circle(u.disc_radius, pawl_start, None)
                    Circle(u.slot_radii[1], mode=Mode.SUBTRACT)
                with BuildSketch(mode=Mode.SUBTRACT):
                    insert(pawl_window(pawl_start, slot_length))

                slot_ends = pawl_start, slot_length
                fillet(rounded_corners(sketch.vertices(), tab_angle, slot_ends), c.fillet)
                Circle(c.rivet_diam / 2, mode=Mode.SUBTRACT)

                # Vide du disque central où le cliquet se déplierait, sans arrondis
                with BuildSketch(mode=Mode.SUBTRACT):
                    insert(pawl_pocket(pawl_start, slot_length, depth))
                with BuildSketch(mode=Mode.SUBTRACT):
                    insert(pawl_corner_cut(sketch, pawl_start))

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

            # Cliquet plié à 90° vers l'avant, sur la corde qui ferme le bout de la fente
            mid, _, hinge = pawl_hinge(pawl_start, slot_length)
            edge = (
                sheet.rims()
                .filter_by(GeomType.LINE)
                .sort_by_distance((hinge * cos(mid), hinge * sin(mid), 0))[0]
            )
            fold_pawl(sheet, edge, depth)
            trim_pawl(sheet, pawl_start, slot_length, depth)
        thicken()
    return builder.part, sheet


def dial_args(rank: int) -> tuple[float, float, float]:
    """
    Retourne les paramètres de `dial` et `dial_sheet` du cadran n° `rank`.

    Ce sont le décalage de son onglet et celui de sa fente, en °, puis l'allongement de son
    cliquet : l'épaisseur des cadrans placés devant lui, de sorte que le second pli des
    cliquets soit au même niveau.
    """
    pawl_extra = (len(c.dials) - 1 - rank) * c.cardboard_thickness
    return rank * c.dial_tab_step, rank * c.dial_slot_step, pawl_extra


def dial(tab_angle: float, slot_extra: float = 0, pawl_extra: float = 0) -> Part:
    """
    Construit le cadran configuré pour l'angle d'onglet donné.

    La fente en arc de cercle démarre toujours à 0°, comme la fenêtre du panneau avant,
    et son extrémité est prolongée de `slot_extra` degrés. Un cliquet est plié vers
    l'avant au bout de la fente : sa place est prise sur la fente, d'où l'allongement.
    Son bout est lui-même replié vers le centre du cadran ; `pawl_extra` allonge le
    cliquet pour compenser l'épaisseur des cadrans placés devant, de sorte que ce
    second pli soit au même niveau pour tous les cadrans.
    """
    sheet_part, _ = dial_sheet(tab_angle, slot_extra, pawl_extra)

    # La tôle est construite côté +Y : on la retourne pour que le cliquet soit à l'avant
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
