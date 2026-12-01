"""Le livret : une couverture en carton pliée et des pages en papier, fermées au rivet."""

from math import hypot, pi, sqrt
from typing import cast

from build123d import *

from . import config as c
from . import utils as u
from .rivet import rivet
from .smiley import mood, smiley_faces, smiley_lines

EPSILON = 1e-3  # mm, pour reconnaître un sommet de l'esquisse


def stack_thickness() -> float:
    """Retourne l'épaisseur du livret fermé : la couverture, les pages et leurs jeux."""
    return 2 * c.cardboard_thickness + inner_gap()


def center_x() -> float:
    """Retourne l'abscisse du centre du livret, `booklet_distance` après le présentoir."""
    return u.base_half_width + c.booklet_distance + c.booklet_size / 2


def center_z() -> float:
    """Retourne la hauteur du centre du livret, dont le bas est celui du présentoir."""
    return c.booklet_size / 2 - u.base_half_width


def rivet_position() -> tuple[float, float]:
    """Retourne la position (x, z) du rivet, dans le coin haut gauche du livret."""
    corner = c.booklet_size / 2 - c.booklet_rivet_inset
    return center_x() - corner, center_z() + corner


def pages_thickness() -> float:
    """Retourne l'épaisseur de la pile de pages."""
    return len(c.dials) * c.paper_thickness


def inner_gap() -> float:
    """Retourne l'écart entre les deux côtés de la couverture : les pages et leurs jeux."""
    return pages_thickness() + 2 * c.booklet_clearance


def fold_height() -> float:
    """Retourne la hauteur où la couverture quitte le pli, au-dessus du bas du livret."""
    return center_z() - c.booklet_size / 2 + c.cardboard_thickness + c.bend_radius


def notch_width() -> float:
    """Retourne la largeur de l'encoche, celle sur laquelle se répartissent les onglets."""
    return c.booklet_size - c.booklet_notch_inset


def spine_width() -> float:
    """Retourne la largeur de la tranche : la bande plane entre les deux quarts de tube."""
    return inner_gap() - 2 * c.bend_radius


def extend_arc(left: float, top: float, notch_start: float, notch_bottom: float) -> None:
    """
    Retire de l'esquisse en cours ce qui dépasse de l'arc du coin haut gauche, prolongé.

    L'arc est centré sur le rivet (l'origine) et de rayon `booklet_rivet_inset`. À gauche
    du rivet, il part de la hauteur du rivet, tangent au bord ; à droite, il descend
    jusqu'au bas de l'encoche, `notch_bottom`, avant `notch_start`, le début de l'encoche.
    """
    for west, east, low in ((left - 1, 0, 0), (0, notch_start, notch_bottom)):
        zone = Pos((west + east) / 2, (low + top + 1) / 2) * Rectangle(
            east - west,
            top + 1 - low,
            mode=Mode.PRIVATE,
        )
        insert(zone - Circle(c.booklet_rivet_inset, mode=Mode.PRIVATE), mode=Mode.SUBTRACT)


def foot_corner(notch_start: float, notch_bottom: float) -> Vector:
    """
    Retourne l'angle entre l'arc du rivet et le congé du pied de l'onglet n° 0.

    C'est l'intersection du cercle du rivet (l'origine, de rayon `booklet_rivet_inset`) et
    de celui du congé (de rayon `fillet`), la plus à droite des deux.
    """
    big, small = c.booklet_rivet_inset, c.fillet
    cx, cz = notch_start - small, notch_bottom + small
    dist = hypot(cx, cz)
    along = (big**2 - small**2 + dist**2) / (2 * dist)
    half = sqrt(big**2 - along**2)
    ux, uz = cx / dist, cz / dist
    points = [
        Vector(along * ux - sign * half * uz, along * uz + sign * half * ux)
        for sign in (1, -1)
    ]
    return max(points, key=lambda point: point.X)


def round_foot(notch_start: float, notch_bottom: float) -> None:
    """
    Ajoute à l'esquisse en cours le congé du pied de l'onglet n° 0, du côté de l'arc.

    Il est de `fillet` de rayon, comme celui de l'autre côté de l'onglet : il part du côté
    de l'onglet, à `fillet` au-dessus du bas de l'encoche. Le bas de l'encoche étant plus
    court que ce rayon, le congé coupe l'arc du rivet au lieu de rejoindre le bas.
    """
    radius = c.fillet
    corner = Pos(notch_start - radius / 2, notch_bottom + radius / 2) * Rectangle(
        radius,
        radius,
        mode=Mode.PRIVATE,
    )
    disc = Pos(notch_start - radius, notch_bottom + radius) * Circle(
        radius,
        mode=Mode.PRIVATE,
    )
    insert(corner - disc, mode=Mode.ADD)


def round_corners(
    sketch: BuildSketch,
    edges: dict[str, float],
    slot: int | None,
    *,
    rounded: bool,
) -> None:
    """
    Arrondit les coins de l'esquisse d'un feuillet, bordée par `edges` (left, top, etc.).

    Les sommets de l'esquisse sont dans le plan : (x, z) devient (x, y). Le coin haut gauche
    a son propre rayon, sauf s'il est `rounded` : l'arc, prolongé, touche alors le bord
    gauche sans angle. Le bas de la couverture reste vif : il se prolonge par le pli.
    """
    left, top, right, bottom = (edges[k] for k in ("left", "top", "right", "bottom"))
    notch_start = right - notch_width()
    notch_bottom = top - c.booklet_notch_height
    top_left = Vector(left, 0 if rounded else top)
    vertices = sketch.vertices().filter_by(
        lambda v: Vector(v.X, v.Y).sub(top_left).length > EPSILON,
    )
    if slot is None:
        vertices = vertices.filter_by(lambda v: bottom + EPSILON < v.Y)
    else:
        # Le bas de la page rejoint l'arc de la découpe en le touchant : pas d'angle
        vertices = vertices.filter_by(
            lambda v: Vector(v).sub(Vector(0, bottom)).length > EPSILON,
        )
        # Le congé du pied de l'onglet n° 0 est déjà dessiné, et ne s'arrondit pas de
        # nouveau : ni ses bouts, ni son angle avec l'arc
        if slot == 0:
            vertices = vertices.filter_by(
                lambda v: (
                    not (
                        0 < v.X < notch_start + EPSILON
                        and notch_bottom - EPSILON < v.Y < notch_bottom + c.fillet + EPSILON
                    )
                ),
            )
        # Les onglets sont arrondis à part : leurs coins ne dépendent pas des autres
        tabs = vertices.filter_by(
            lambda v: notch_bottom - EPSILON < v.Y and notch_start - EPSILON < v.X,
        )
        vertices = ShapeList(v for v in vertices if v not in tabs)
        if tabs:
            fillet(tabs, c.fillet)
            vertices = ShapeList(sketch.vertices().sort_by_distance(v)[0] for v in vertices)
    fillet(vertices, c.fillet)
    if slot == 0:
        corner = foot_corner(notch_start, notch_bottom)
        fillet(sketch.vertices().sort_by_distance(corner)[:1], c.light_fillet)
    if not rounded:
        fillet(sketch.vertices().sort_by_distance(top_left)[:1], c.booklet_rivet_inset)


def leaf(
    depth: float,
    thickness: float,
    *,
    slot: int | None = None,
    notched: bool = False,
) -> Part:
    """
    Construit un feuillet aux coins arrondis, percé pour le rivet.

    Le coin haut gauche, autour du rivet, est arrondi de `booklet_rivet_inset`.

    Sans `slot`, le feuillet est la couverture avant ou arrière : son bas, qui se prolonge
    par le pli, est droit et à la hauteur de son axe. Avec `notched`, une encoche
    rectangulaire coupe son coin haut droit, sur toute sa largeur sauf
    `booklet_notch_inset`.

    Avec `slot`, c'est une page : aussi haute que la couverture, elle repose sur le pli sans
    la traverser. Son bas gauche est découpé en arc de cercle autour du rivet, pour passer
    sans toucher le pli quand elle pivote. Sous l'encoche, elle est coupée, sauf son
    onglet n° `slot`. Les onglets se répartissent à égale largeur sur l'encoche, pour que
    toutes les pages se voient.

    `depth` est la distance de sa face arrière au plan XZ, vers l'avant (-Y). Le feuillet
    est dessiné autour de l'axe du rivet, qui est l'origine de son repère, puis placé
    sur le livret : l'animer tourne donc autour du rivet.
    """
    x, z = rivet_position()
    top = center_z() - z + c.booklet_size / 2
    bottom = fold_height() - z
    right = center_x() - x + c.booklet_size / 2
    with BuildPart() as builder:
        # Le plan XZ a sa normale vers -Y : l'extrusion va de la face arrière vers l'avant
        with BuildSketch(Plane.XZ) as sketch:
            with Locations((center_x() - x, (top + bottom) / 2)):
                Rectangle(c.booklet_size, top - bottom)
            if slot is not None:
                tab_width = notch_width() / len(c.dials)
                start = right - notch_width()
                # Avant et après l'onglet, la page est coupée sur la hauteur de l'encoche
                for left, end in (
                    (start, start + slot * tab_width),
                    (start + (slot + 1) * tab_width, right),
                ):
                    if end - left > EPSILON:
                        # La coupe déborde en haut, et à droite au bord de la page
                        reach = 1 if end == right else 0
                        with Locations((end + reach, top + 1)):
                            Rectangle(
                                end - left + reach,
                                c.booklet_notch_height + 1,
                                align=(Align.MAX, Align.MAX),
                                mode=Mode.SUBTRACT,
                            )
                # Le bas gauche, qui passe sous le rivet quand la page pivote, est coupé en
                # arc de cercle centré sur le rivet, tangent au bas de la page, pour ne pas
                # toucher le pli. La découpe déborde à gauche et en bas
                swing = -bottom
                side = center_x() - x - c.booklet_size / 2 - 1
                zone = Pos(side / 2, (bottom - 1 - 0) / 2) * Rectangle(
                    -side,
                    -bottom + 1,
                    mode=Mode.PRIVATE,
                )
                insert(zone - Circle(swing, mode=Mode.PRIVATE), mode=Mode.SUBTRACT)
            if notched:
                # L'encoche déborde du feuillet, pour ne laisser aucune arête au bord
                over = 1
                with Locations((right + over, top + over)):
                    Rectangle(
                        notch_width() + over,
                        c.booklet_notch_height + over,
                        align=(Align.MAX, Align.MAX),
                        mode=Mode.SUBTRACT,
                    )
            # Sous l'encoche, le coin haut gauche, concentrique au rivet, se prolonge par
            # son arc de cercle jusqu'au bas de l'encoche, au lieu de rejoindre le haut
            # de la page par un congé
            left = center_x() - x - c.booklet_size / 2
            edges = {"left": left, "top": top, "right": right, "bottom": bottom}
            if notched or slot is not None:
                extend_arc(left, top, right - notch_width(), top - c.booklet_notch_height)
            if slot == 0:
                round_foot(right - notch_width(), top - c.booklet_notch_height)
            round_corners(sketch, edges, slot, rounded=notched or slot is not None)
            Circle(c.rivet_diam / 2, mode=Mode.SUBTRACT)
        extrude(amount=thickness)
    part = builder.part
    part.locate(Location((x, -depth, z)))
    return part


def fold() -> Part:
    """
    Construit le pli de la couverture, qui relie ses deux côtés par le bas.

    Comme le présentoir, la tôle est pliée à `bend_radius` de rayon intérieur : un quart de
    tube de chaque côté, reliés par la tranche, une bande plane sous les pages. Il est
    aussi large que le livret.
    """
    thickness, radius = c.cardboard_thickness, c.bend_radius
    inner = u.base_back - thickness  # face intérieure de la couverture arrière
    behind, front = inner - radius, inner - inner_gap() + radius  # axes des plis
    bottom = fold_height() - radius - thickness  # bas du livret
    with BuildPart() as builder:
        # Le plan YZ a sa normale vers +X, et ses axes (Y, Z) dans cet ordre
        plane = Plane.YZ.offset(center_x() - c.booklet_size / 2)
        reach = radius + thickness
        for axis, align in ((behind, Align.MIN), (front, Align.MAX)):
            with BuildSketch(plane), Locations((axis, fold_height())):
                Circle(reach)
                Circle(radius, mode=Mode.SUBTRACT)
                # Le quart de tube du côté de la couverture, sous l'axe du pli
                Rectangle(
                    2 * reach,
                    2 * reach,
                    align=(align, Align.MAX),
                    mode=Mode.INTERSECT,
                )
            extrude(amount=c.booklet_size)
        with BuildSketch(plane), Locations(((behind + front) / 2, bottom + thickness / 2)):
            Rectangle(spine_width(), thickness)
        extrude(amount=c.booklet_size)
    return builder.part


def cover() -> Part:
    """Construit la couverture, d'une pièce : deux côtés reliés par le pli du bas."""
    cover_label, color = c.booklet_cover
    thickness = c.cardboard_thickness
    depth = -u.base_back
    front_depth = depth + stack_thickness() - thickness
    # Seule la couverture avant est encochée : les pages se voient de face
    flaps = [leaf(depth, thickness), leaf(front_depth, thickness, notched=True)]
    with BuildPart() as builder:
        for piece in (*flaps, fold()):
            insert(piece)
    part = builder.part
    part.label = cover_label
    part.color = Color(*color)
    return part


def smiley_centers() -> list[tuple[float, float]]:
    """Retourne les centres des smileys de la couverture avant, dans le plan (X, Z)."""
    count = len(c.dials)
    width = notch_width() / count
    start = center_x() + c.booklet_size / 2 - notch_width()
    top = center_z() + c.booklet_size / 2 - c.booklet_notch_height - c.booklet_smiley_gap
    return [
        (start + (rank + 0.5) * width, top - c.booklet_smiley_size / 2)
        for rank in range(count)
    ]


def smiley_outlines() -> list[Face]:
    """Retourne les faces des smileys de la couverture avant, dans le plan (X, Z)."""
    count = len(c.dials)
    return [
        face
        for rank, center in enumerate(smiley_centers())
        for face in smiley_faces(center, mood(rank, count), c.booklet_smiley_size)
    ]


def smiley_wires() -> list[Wire]:
    """Retourne les lignes des smileys de la couverture avant, dans le plan (X, Z)."""
    count = len(c.dials)
    return [
        line
        for rank, center in enumerate(smiley_centers())
        for line in smiley_lines(center, mood(rank, count), c.booklet_smiley_size)
    ]


def flat_face(part: Part) -> Face:
    """Retourne une face d'un feuillet, à plat dans le plan XY : (X, Z) devient (x, y)."""
    face = part.faces().filter_by(Plane.XZ)[0]
    local = cast("Face", Plane.XZ.to_local_coords(face))
    return local.moved(Location((0, 0, -local.center().Z)))


def bend_length() -> float:
    """Retourne la longueur dépliée d'un pli, à mi-épaisseur (fibre neutre)."""
    return pi / 2 * (c.bend_radius + c.cardboard_thickness / 2)


def flat_cover() -> tuple[Face, list[Wire]]:
    """
    Déplie la couverture en une bande : retourne son contour et ses smileys à plat.

    Le côté arrière est en haut, avec le bas à y = 0. Viennent ensuite le pli, la tranche,
    le pli, et le côté avant, retourné : il se prolonge vers le bas, comme à l'ouverture.
    L'abscisse est celle du livret, vu de dessus du côté arrière.
    """
    bend, spine = bend_length(), spine_width()
    total = 2 * bend + spine  # des bas des côtés, de l'un à l'autre
    thickness = c.cardboard_thickness
    shift = Location((0, -fold_height(), 0))
    back = flat_face(leaf(0, thickness)).moved(shift)
    front = flat_face(leaf(0, thickness, notched=True)).moved(shift)
    # Le côté avant est retourné autour du bas du livret, puis descendu au bout de la bande
    down = Location((0, -total, 0))
    front = front.mirror(Plane.XZ).moved(down)
    faces = [back]
    for start, length in ((0, bend), (bend, spine), (bend + spine, bend)):
        # Les faces se soudent si elles ont la même orientation, celle des feuillets (-Z)
        plane = Plane((center_x(), -start - length / 2, 0), (1, 0, 0), (0, 0, -1))
        faces.append(Face.make_rect(c.booklet_size, length, plane))
    faces.append(front)
    outline = faces[0]
    for face in faces[1:]:
        outline = outline.fuse(face).clean().face()
    smileys = [line.moved(shift).mirror(Plane.XZ).moved(down) for line in smiley_wires()]
    return outline, smileys


def smileys() -> Part:
    """Construit les smileys gravés sur la couverture avant, sous chaque onglet."""
    faces = smiley_outlines()
    # Le plan XZ a sa normale vers -Y : la gravure ressort de la face avant, vers l'avant
    front = u.base_back - stack_thickness()
    part = u.engrave(faces, Plane.XZ.offset(-front), c.cardboard_thickness / 10)
    part.label = c.booklet_smileys[0]
    part.color = Color(*c.booklet_smileys[1])
    return part


def booklet() -> Compound:
    """
    Construit le livret, à droite du présentoir, aligné sur lui par le bas et par le dos.

    Son dos est dans le plan du dos du présentoir, son bas à la hauteur du bas du
    présentoir, et son bord gauche à `booklet_distance` du bord droit du présentoir. Sa
    couverture, pliée en bas et dont la couverture avant est encochée en haut à droite,
    enferme les pages, une par cadran et du même nom. Le rivet est dans le coin haut gauche,
    tête avant contre la couverture avant.
    """
    # Le plan XZ a sa normale vers -Y : l'avant est à une profondeur positive
    depth = -u.base_back + c.cardboard_thickness + c.booklet_clearance
    pages = []
    for label, color in c.dials:
        page = leaf(depth, c.paper_thickness, slot=len(pages))
        page.label = label
        page.color = Color(*color)
        pages.append(page)
        depth += c.paper_thickness
    depth += c.booklet_clearance + c.cardboard_thickness

    # La tête arrière est derrière la couverture arrière, la tête avant devant l'autre
    x, z = rivet_position()
    pin = rivet(stack_thickness())
    pin.label = c.booklet_rivet[0]
    pin.color = Color(*c.booklet_rivet[1])
    pin.locate(Location((x, -depth, z), (90, 0, 0)))
    pages_group = Compound(label=c.booklet_pages_group_label, children=pages)
    cover_group = Compound(label=c.booklet_cover_group_label, children=[cover(), smileys()])
    return Compound(label=c.booklet_group_label, children=[cover_group, pages_group, pin])
