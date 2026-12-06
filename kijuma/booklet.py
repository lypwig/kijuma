"""Le livret : une couverture en carton pliée et des pages en papier, fermées au rivet."""

from math import pi, sqrt
from typing import cast

from build123d import *

from . import config as c
from . import utils as u
from .rivet import rivet
from .smiley import mood, smiley_lines

EPSILON = 1e-3  # mm, pour reconnaître un sommet de l'esquisse


def stack_thickness() -> float:
    """Retourne l'épaisseur du livret fermé : la couverture et les pages, sans jeu."""
    return 2 * c.materials.cardboard.thickness + pages_thickness()


def center_x() -> float:
    """Retourne l'abscisse du centre du livret, à `x_gap` du présentoir."""
    return u.base_right + c.assembly.positions.x_gap + width() / 2


def center_z() -> float:
    """Retourne la hauteur du centre du livret, dont le bas est celui du présentoir."""
    return c.booklet.general.height / 2 - u.base_half_width


def rivet_position() -> tuple[float, float]:
    """Retourne la position (x, z) du rivet, dans le coin haut gauche du livret."""
    inset = c.booklet.general.rivet_inset
    return center_x() - (width() / 2 - inset), center_z() + (
        c.booklet.general.height / 2 - inset
    )


def pages_thickness() -> float:
    """Retourne l'épaisseur de la pile de pages."""
    return len(c.materials.colored_paper.labels) * u.PAPER_THICKNESS


def inner_gap() -> float:
    """Retourne l'écart entre les deux côtés de la couverture : celui des pages."""
    return pages_thickness()


def back_gap() -> float:
    """
    Retourne le jeu entre la tête arrière du rivet et le dos de la couverture.

    C'est ce qui reste de la longueur du rivet une fois la couverture et les pages posées.
    Lève ValueError si le rivet est trop court pour les contenir.
    """
    length = c.booklet.general.rivet_length
    gap = length - stack_thickness()
    if gap < 0:
        msg = (
            f"booklet.general.rivet_length ({length}) est trop court : "
            f"la couverture et les pages font {stack_thickness():.3g}"
        )
        raise ValueError(msg)
    return gap


def fold_height() -> float:
    """Retourne la hauteur où la couverture quitte le pli, au-dessus du bas du livret."""
    return (
        center_z()
        - c.booklet.general.height / 2
        + c.materials.cardboard.thickness
        + c.construction.bend.radius
    )


def leaf_height() -> float:
    """Retourne la hauteur d'un feuillet : celle du livret, moins le pli."""
    return (
        c.booklet.general.height
        - c.materials.cardboard.thickness
        - c.construction.bend.radius
    )


def width() -> float:
    """Retourne la largeur du livret, réglée indépendamment de sa hauteur."""
    return c.booklet.general.width


def tabs_length() -> float:
    """Retourne la longueur du bord gauche que se répartissent les onglets, jusqu'au pli."""
    return leaf_height() - c.booklet.tabs.position


def notch_radius() -> float:
    """Retourne le rayon des encoches des couvertures, qui sont des demi-cercles."""
    return (tab_pitch() - c.booklet.cover.notch_rib) / 2


def mouth_radius() -> float:
    """
    Retourne le rayon de l'arrondi de l'entrée des encoches : de quoi consommer le bord.

    Entre deux encoches, le bord droit fait `booklet.cover.notch_rib`, soit deux moitiés. Un
    arrondi de la moitié de cet espace laisse un petit bout droit, car l'encoche, ronde,
    s'écarte du bord : le rayon qui rejoint exactement le milieu est un peu plus grand.
    """
    half = c.booklet.cover.notch_rib / 2
    return half + half**2 / (2 * notch_radius())


def tab_pitch() -> float:
    """Retourne la hauteur d'un onglet : la longueur des onglets, divisée par page."""
    return tabs_length() / len(c.materials.colored_paper.labels)


def spine_width() -> float:
    """Retourne la largeur de la tranche : la bande plane entre les deux quarts de tube."""
    return inner_gap() - 2 * c.construction.bend.radius


def round_corners(sketch: BuildSketch, edges: dict[str, float], slot: int | None) -> None:
    """
    Arrondit les coins de l'esquisse d'un feuillet, bordée par `edges` (left, top, etc.).

    Les sommets de l'esquisse sont dans le plan : (x, z) devient (x, y). Le coin haut gauche
    a son propre rayon, `booklet.general.rivet_inset`, pour être concentrique au rivet. Le
    bas de la couverture reste vif : il se prolonge par le pli.
    """
    left, top, bottom = (edges[k] for k in ("left", "top", "bottom"))
    tabs_end = left + c.booklet.tabs.height
    tabs_top = top - c.booklet.tabs.position
    top_left = Vector(left, top)

    vertices = sketch.vertices().filter_by(
        lambda v: Vector(v.X, v.Y).sub(top_left).length > EPSILON,
    )
    if slot is None:
        # Le bas reste vif. L'entrée des encoches, sur le bord gauche, est arrondie : il ne
        # reste du bord que des arcs
        vertices = vertices.filter_by(lambda v: bottom + EPSILON < v.Y)
        mouths = vertices.filter_by(lambda v: abs(v.X - left) < EPSILON)
        vertices = ShapeList(v for v in vertices if v not in mouths)
        if mouths:
            fillet(mouths, mouth_radius())
            vertices = ShapeList(sketch.vertices().sort_by_distance(v)[0] for v in vertices)
    else:
        # Le bas de la page rejoint l'arc de la découpe en le touchant : pas d'angle
        vertices = vertices.filter_by(
            lambda v: Vector(v).sub(Vector(0, bottom)).length > EPSILON,
        )

        # Les onglets ont de petits congés à part : leurs coins ne dépendent pas des autres
        tabs = vertices.filter_by(
            lambda v: tabs_end + EPSILON > v.X and tabs_top + EPSILON > v.Y,
        )
        # Sauf les coins qui ont un congé large : celui où l'arc du rivet rejoint le bord
        # de la coupe, et ceux de la base de l'onglet, où il rejoint le bord de la coupe
        wide = [
            Vector(tabs_end, tabs_top - rank * tab_pitch()) for rank in (slot, slot + 1)
        ]
        if slot:
            wide.append(
                Vector(tabs_end, -sqrt(c.booklet.general.rivet_inset**2 - tabs_end**2)),
            )
        tabs = tabs.filter_by(
            lambda v: all(Vector(v.X, v.Y).sub(corner).length > EPSILON for corner in wide),
        )
        vertices = ShapeList(v for v in vertices if v not in tabs)
        if tabs:
            fillet(tabs, c.construction.fillet.light)
            vertices = ShapeList(sketch.vertices().sort_by_distance(v)[0] for v in vertices)
    fillet(vertices, c.construction.fillet.large)
    fillet(sketch.vertices().sort_by_distance(top_left)[:1], c.booklet.general.rivet_inset)


def leaf(
    depth: float,
    thickness: float,
    *,
    slot: int | None = None,
    notched: bool = False,
) -> Part:
    """
    Construit un feuillet aux coins arrondis, percé pour le rivet.

    Le coin haut gauche, autour du rivet, est arrondi de `booklet.general.rivet_inset`.

    Sans `slot`, le feuillet est la couverture avant ou arrière : son bas, qui se prolonge
    par le pli, est droit et à la hauteur de son axe. Avec `notched`, une encoche en
    demi-cercle coupe son bord gauche devant chaque onglet, à `booklet.cover.notch_rib` de
    la suivante. Les arrondis des entrées (`mouth_radius`) consomment cet espace : il ne
    reste que des arcs de cercle.

    Avec `slot`, c'est une page : aussi haute que la couverture, elle repose sur le pli sans
    la traverser. Son bas gauche est découpé en arc de cercle autour du rivet, pour passer
    sans toucher le pli quand elle pivote. Sur la longueur des onglets, son bord gauche est
    coupé sur `booklet.tabs.height`, sauf son onglet n° `slot`. Les onglets se répartissent
    à égale hauteur sur le bord gauche, depuis `booklet.tabs.position` sous le haut jusqu'au
    pli, pour que toutes les pages se voient.

    `depth` est la distance de sa face arrière au plan XZ, vers l'avant (-Y). Le feuillet
    est dessiné autour de l'axe du rivet, qui est l'origine de son repère, puis placé
    sur le livret : l'animer tourne donc autour du rivet.
    """
    x, z = rivet_position()
    top = center_z() - z + c.booklet.general.height / 2
    bottom = fold_height() - z
    left = center_x() - x - width() / 2
    right = left + width()
    reach = c.booklet.tabs.height
    pitch = tab_pitch()
    tabs_top = top - c.booklet.tabs.position

    with BuildPart() as builder:
        # Le plan XZ a sa normale vers -Y : l'extrusion va de la face arrière vers l'avant
        with BuildSketch(Plane.XZ) as sketch:
            with Locations((center_x() - x, (top + bottom) / 2)):
                Rectangle(width(), top - bottom)
            if slot is not None:
                # Au-dessus et au-dessous de l'onglet, la page est coupée sur la profondeur
                # des onglets, depuis son bord gauche, sans entamer le disque de rayon
                # `rivet_inset` autour du rivet
                for rank, (high, low) in enumerate(
                    (
                        (tabs_top, tabs_top - slot * pitch),
                        (tabs_top - (slot + 1) * pitch, bottom),
                    ),
                ):
                    if high - low > EPSILON:
                        # Au-dessus de l'onglet, la coupe monte jusqu'au niveau du rivet,
                        # où l'arrondi du coin finit : le bord ne garde pas de ressaut
                        top_cut = max(high, 0) if rank == 0 else high
                        # La coupe déborde à gauche, et en bas au pli
                        below = 1 if low == bottom else 0
                        # Elle laisse un arc de cercle autour du rivet, de `rivet_inset`
                        cut = Pos(left - 1, low - below) * Rectangle(
                            reach + 1,
                            top_cut - low + below,
                            align=(Align.MIN, Align.MIN),
                            mode=Mode.PRIVATE,
                        )
                        spare = Circle(c.booklet.general.rivet_inset, mode=Mode.PRIVATE)
                        insert(cut - spare, mode=Mode.SUBTRACT)

                # Le bas gauche, qui passe sous le rivet quand la page pivote, est coupé en
                # arc de cercle centré sur le rivet, tangent au bas de la page, pour ne pas
                # toucher le pli. La découpe déborde à gauche et en bas
                swing = -bottom
                side = left - 1
                zone = Pos(side / 2, (bottom - 1) / 2) * Rectangle(
                    -side,
                    -bottom + 1,
                    mode=Mode.PRIVATE,
                )
                insert(zone - Circle(swing, mode=Mode.PRIVATE), mode=Mode.SUBTRACT)

            if notched:
                # Une encoche en demi-cercle devant chaque onglet, sur le bord gauche
                for rank in range(len(c.materials.colored_paper.labels)):
                    with Locations((left, tabs_top - (rank + 0.5) * pitch)):
                        Circle(notch_radius(), mode=Mode.SUBTRACT)

            edges = {"left": left, "top": top, "right": right, "bottom": bottom}
            round_corners(sketch, edges, slot)
            Circle(c.materials.rivets.diam / 2, mode=Mode.SUBTRACT)
        extrude(amount=thickness)

    part = builder.part
    part.locate(Location((x, -depth, z)))
    return part


def fold() -> Part:
    """
    Construit le pli de la couverture, qui relie ses deux côtés par le bas.

    Comme le présentoir, la tôle est pliée à `construction.bend.radius` de rayon intérieur
    : un quart de tube de chaque côté, reliés par la tranche, une bande plane sous les
    pages. Il est aussi large que le livret.
    """
    thickness, radius = c.materials.cardboard.thickness, c.construction.bend.radius
    inner = u.base_back - thickness  # face intérieure de la couverture arrière
    behind, front = inner - radius, inner - inner_gap() + radius  # axes des plis
    bottom = fold_height() - radius - thickness  # bas du livret
    with BuildPart() as builder:
        # Le plan YZ a sa normale vers +X, et ses axes (Y, Z) dans cet ordre
        plane = Plane.YZ.offset(center_x() - width() / 2)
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
            extrude(amount=width())
        with BuildSketch(plane), Locations(((behind + front) / 2, bottom + thickness / 2)):
            Rectangle(spine_width(), thickness)
        extrude(amount=width())
    return builder.part


def cover() -> Part:
    """Construit la couverture, d'une pièce : deux côtés reliés par le pli du bas."""
    thickness = c.materials.cardboard.thickness
    depth = -u.base_back
    front_depth = depth + stack_thickness() - thickness

    # Les deux côtés sont encochés : les onglets des pages se voient de chaque côté
    flaps = [
        leaf(depth, thickness, notched=True),
        leaf(front_depth, thickness, notched=True),
    ]
    with BuildPart() as builder:
        for piece in (*flaps, fold()):
            insert(piece)
    return u.painted(builder.part, c.materials.cardboard.label, c.materials.cardboard.color)


def smiley_center(rank: int) -> tuple[float, float]:
    """Retourne le centre du smiley de la page n° `rank`, sur son onglet, dans (X, Z)."""
    left = center_x() - width() / 2
    top = center_z() + c.booklet.general.height / 2 - c.booklet.tabs.position
    x = left + c.booklet.pages.smiley_gap + c.booklet.pages.smiley_size / 2
    return x, top - (rank + 0.5) * tab_pitch()


def smiley_wires(rank: int) -> list[Wire]:
    """Retourne les lignes du smiley de la page n° `rank`, dans le plan (X, Z)."""
    mood_of_rank = mood(rank, len(c.materials.colored_paper.labels))
    return smiley_lines(smiley_center(rank), mood_of_rank, c.booklet.pages.smiley_size)


def flat_face(part: Part) -> Face:
    """Retourne une face d'un feuillet, à plat dans le plan XY : (X, Z) devient (x, y)."""
    face = part.faces().filter_by(Plane.XZ)[0]
    local = cast("Face", Plane.XZ.to_local_coords(face))
    return local.moved(Location((0, 0, -local.center().Z)))


def bend_length() -> float:
    """Retourne la longueur dépliée d'un pli, à mi-épaisseur (fibre neutre)."""
    return pi / 2 * (c.construction.bend.radius + c.materials.cardboard.thickness / 2)


def flat_cover() -> Face:
    """
    Déplie la couverture en une bande : retourne son contour à plat.

    Le côté arrière est en haut, avec le bas à y = 0. Viennent ensuite le pli, la tranche,
    le pli, et le côté avant, retourné : il se prolonge vers le bas, comme à l'ouverture.
    L'abscisse est celle du livret, vu de dessus du côté arrière.
    """
    bend, spine = bend_length(), spine_width()
    total = 2 * bend + spine  # des bas des côtés, de l'un à l'autre
    thickness = c.materials.cardboard.thickness
    shift = Location((0, -fold_height(), 0))
    back = flat_face(leaf(0, thickness, notched=True)).moved(shift)
    front = flat_face(leaf(0, thickness, notched=True)).moved(shift)

    # Le côté avant est retourné autour du bas du livret, puis descendu au bout de la bande
    down = Location((0, -total, 0))
    front = front.mirror(Plane.XZ).moved(down)
    faces = [back]
    for start, length in ((0, bend), (bend, spine), (bend + spine, bend)):
        # Les faces se soudent si elles ont la même orientation, celle des feuillets (-Z)
        plane = Plane((center_x(), -start - length / 2, 0), (1, 0, 0), (0, 0, -1))
        faces.append(Face.make_rect(width(), length, plane))
    faces.append(front)
    outline = faces[0]
    for face in faces[1:]:
        outline = outline.fuse(face).clean().face()
    return outline


def smiley(rank: int, depth: float) -> Compound:
    """Construit le smiley gravé sur la face avant de la page n° `rank`, à `depth`."""
    # Le plan XZ a sa normale vers -Y : la face avant est à une profondeur positive
    return u.engrave(smiley_wires(rank), Plane.XZ.offset(depth + u.PAPER_THICKNESS))


def booklet() -> Compound:
    """
    Construit le livret, à droite du présentoir, aligné sur lui par le bas et par le dos.

    Son dos est dans le plan du dos du présentoir, son bas à la hauteur du bas du
    présentoir, et son bord gauche à `assembly.positions.x_gap` du bord droit du
    présentoir. Sa couverture, pliée en bas et dont les deux côtés sont encochés à gauche
    devant chaque onglet, enferme les pages, une par cadran et du même nom. Le rivet est
    dans le coin haut gauche, tête avant contre la couverture avant. Les pages remplissent
    la couverture : le jeu que laisse la longueur du rivet est entre sa tête arrière et le
    dos de la couverture.
    """
    # Le plan XZ a sa normale vers -Y : l'avant est à une profondeur positive
    depth = -u.base_back + c.materials.cardboard.thickness
    x, z = rivet_position()

    # Chaque page est un groupe avec son smiley, gravé sur son onglet. Son origine est sur
    # l'axe du rivet, autour duquel l'animation la fait tourner : ses pièces sont donc
    # exprimées dans ce repère, et le groupe est placé sur le livret.
    pivot = Location((x, 0, z))
    pages = []
    for label, color in zip(
        c.materials.colored_paper.labels,
        c.materials.colored_paper.colors,
        strict=True,
    ):
        rank = len(pages)
        page = u.painted(
            leaf(depth, u.PAPER_THICKNESS, slot=rank),
            c.materials.paper.label,
            color,
        )
        parts = [page, smiley(rank, depth)]
        group = Compound(
            label=label,
            children=[part.moved(pivot.inverse()) for part in parts],
        )
        group.locate(pivot)
        pages.append(group)
        depth += u.PAPER_THICKNESS
    depth += c.materials.cardboard.thickness

    # La tête avant est devant la couverture avant, la tête arrière à `back_gap` derrière
    pin = rivet(c.booklet.general.rivet_length)
    pin.locate(Location((x, -depth, z), (90, 0, 0)))
    pages_group = Compound(label=c.booklet.pages.group_label, children=pages)
    cover_group = Compound(label=c.booklet.cover.group_label, children=[cover()])
    return Compound(
        label=c.booklet.general.group_label,
        children=[cover_group, pages_group, pin],
    )
