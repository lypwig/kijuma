"""Le livret : deux couvertures en carton et des pages en papier, fermés par un rivet."""

from build123d import *

from . import config as c
from . import utils as u
from .rivet import rivet


def stack_thickness() -> float:
    """Retourne l'épaisseur du livret fermé : les deux couvertures et les pages."""
    return 2 * c.cardboard_thickness + len(c.dials) * c.paper_thickness


def center_x() -> float:
    """Retourne l'abscisse du centre du livret, `booklet_distance` après le socle."""
    return u.base_half_width + c.booklet_distance + c.booklet_size / 2


def center_z() -> float:
    """Retourne la hauteur du centre du livret, dont le bas est celui du socle."""
    return c.booklet_size / 2 - u.base_half_width


def rivet_position() -> tuple[float, float]:
    """Retourne la position (x, z) du rivet, dans le coin haut gauche du livret."""
    corner = c.booklet_size / 2 - c.booklet_rivet_inset
    return center_x() - corner, center_z() + corner


def leaf(
    label: str,
    color: tuple[float, ...],
    depth: float,
    thickness: float,
    *,
    notched: bool = False,
) -> Part:
    """
    Construit une feuille carrée aux coins arrondis, percée pour le rivet.

    Le coin haut gauche, autour du rivet, est arrondi de `booklet_rivet_inset`.

    Avec `notched`, une encoche rectangulaire coupe son coin haut droit, sur toute sa
    largeur sauf `booklet_notch_inset`, et laisse voir les pages sous la couverture.

    `depth` est la distance de sa face arrière au plan XZ, vers l'avant (-Y). La feuille
    est dessinée autour de l'axe du rivet, qui est l'origine de son repère, puis placée
    sur le livret : l'animer tourne donc autour du rivet.
    """
    x, z = rivet_position()
    with BuildPart() as builder:
        # Le plan XZ a sa normale vers -Y : l'extrusion va de la face arrière vers l'avant
        with BuildSketch(Plane.XZ) as sketch:
            with Locations((center_x() - x, center_z() - z)):
                Rectangle(c.booklet_size, c.booklet_size)
            if notched:
                # L'encoche déborde de la feuille, pour ne laisser aucune arête au bord
                top, right = (
                    center_z() - z + c.booklet_size / 2,
                    center_x() - x + c.booklet_size / 2,
                )
                over = 1
                with Locations((right + over, top + over)):
                    Rectangle(
                        c.booklet_size - c.booklet_notch_inset + over,
                        c.booklet_notch_height + over,
                        align=(Align.MAX, Align.MAX),
                        mode=Mode.SUBTRACT,
                    )
            # Le coin haut gauche, concentrique au rivet, a son propre rayon. Les sommets
            # de l'esquisse sont dans le plan : (x, z) devient (x, y).
            top_left = Vector(
                center_x() - x - c.booklet_size / 2,
                center_z() - z + c.booklet_size / 2,
            )
            vertices = sketch.vertices().sort_by_distance(top_left)
            fillet(vertices[1:], c.fillet)
            fillet(sketch.vertices().sort_by_distance(top_left)[:1], c.booklet_rivet_inset)
            Circle(c.rivet_diam / 2, mode=Mode.SUBTRACT)
        extrude(amount=thickness)
    part = builder.part
    part.label = label
    part.color = Color(*color)
    part.locate(Location((x, -depth, z)))
    return part


def booklet() -> Compound:
    """
    Construit le livret, à droite du socle, aligné sur lui par le bas et par le dos.

    Son dos est dans le plan du dos du socle, son bas à la hauteur du bas du socle, et son
    bord gauche à `booklet_distance` du bord droit du socle. Les couvertures, encochées en
    haut à droite, encadrent les pages, une par cadran et du même nom. Le rivet est dans le
    coin haut gauche, tête avant contre la couverture avant.
    """
    # Le plan XZ a sa normale vers -Y : l'avant est à une profondeur positive
    depth = -u.base_back
    cover, cover_color = c.booklet_cover
    sheets = [
        (f"{cover} arrière", cover_color, c.cardboard_thickness, True),
        *((label, color, c.paper_thickness, False) for label, color in c.dials),
        (f"{cover} avant", cover_color, c.cardboard_thickness, True),
    ]
    leaves = []
    for label, color, thickness, notched in sheets:
        leaves.append(leaf(label, color, depth, thickness, notched=notched))
        depth += thickness

    # La tête arrière est derrière la couverture arrière, la tête avant devant l'autre
    x, z = rivet_position()
    pin = rivet(stack_thickness())
    pin.label = c.booklet_rivet[0]
    pin.color = Color(*c.booklet_rivet[1])
    pin.locate(Location((x, -depth, z), (90, 0, 0)))
    return Compound(label=c.booklet_group_label, children=[*leaves, pin])
