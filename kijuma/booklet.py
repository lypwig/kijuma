"""Le livret : deux couvertures en carton et des pages en papier, fermés par un rivet."""

from build123d import *

from . import config as c
from . import utils as u
from .rivet import rivet


def stack_thickness() -> float:
    """Retourne l'épaisseur du livret fermé : les deux couvertures et les pages."""
    return 2 * c.cardboard_thickness + c.booklet_pages * c.paper_thickness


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


def leaf(label: str, color: tuple[float, ...], depth: float, thickness: float) -> Part:
    """
    Construit une feuille carrée aux coins arrondis, percée pour le rivet.

    `depth` est la distance de sa face arrière au plan XZ, vers l'avant (-Y). Elle est
    centrée à `center_x` en largeur et à `center_z` en hauteur.
    """
    x, z = rivet_position()
    with BuildPart() as builder:
        # Le plan XZ a sa normale vers -Y : l'extrusion va de la face arrière vers l'avant
        with BuildSketch(Plane.XZ.offset(depth)) as sketch:
            with Locations((center_x(), center_z())):
                Rectangle(c.booklet_size, c.booklet_size)
            fillet(sketch.vertices(), c.fillet)
            with Locations((x, z)):
                Circle(c.rivet_diam / 2, mode=Mode.SUBTRACT)
        extrude(amount=thickness)
    part = builder.part
    part.label = label
    part.color = Color(*color)
    return part


def booklet() -> Compound:
    """
    Construit le livret, à droite du socle, aligné sur lui par le bas et par le dos.

    Son dos est dans le plan du dos du socle, son bas à la hauteur du bas du socle, et son
    bord gauche à `booklet_distance` du bord droit du socle. Les couvertures encadrent les
    pages, et le rivet est dans le coin haut gauche, tête avant contre la couverture
    avant.
    """
    # Le plan XZ a sa normale vers -Y : l'avant est à une profondeur positive
    depth = -u.base_back
    last = c.booklet_pages + 1
    leaves = []
    for number in range(last + 1):
        if number in (0, last):
            side = "arrière" if number == 0 else "avant"
            label, color = c.booklet_cover
            label, thickness = f"{label} {side}", c.cardboard_thickness
        else:
            # Les pages ont les couleurs des cadrans, reprises dans l'ordre
            label, (_, color) = c.booklet_page, c.dials[(number - 1) % len(c.dials)]
            label, thickness = f"{label} {number}", c.paper_thickness
        leaves.append(leaf(label, color, depth, thickness))
        depth += thickness

    # La tête arrière est derrière la couverture arrière, la tête avant devant l'autre
    x, z = rivet_position()
    pin = rivet(stack_thickness())
    pin.label = c.booklet_rivet[0]
    pin.color = Color(*c.booklet_rivet[1])
    pin.locate(Location((x, -depth, z), (90, 0, 0)))
    return Compound(label=c.booklet_group_label, children=[*leaves, pin])
