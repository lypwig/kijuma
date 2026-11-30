"""Le livret : deux couvertures en carton et des pages en papier, fermés par un rivet."""

from build123d import *

from . import config as c
from . import utils as u
from .rivet import rivet


def stack_thickness() -> float:
    """Retourne l'épaisseur du livret fermé : les deux couvertures et les pages."""
    return 2 * c.cardboard_thickness + c.booklet_pages * c.paper_thickness


def rivet_position() -> tuple[float, float]:
    """Retourne la position (x, z) du rivet, dans le coin haut gauche du livret centré."""
    corner = c.booklet_size / 2 - c.booklet_rivet_inset
    return -corner, corner


def leaf(label: str, color: tuple[float, ...], depth: float, thickness: float) -> Part:
    """
    Construit une feuille carrée aux coins arrondis, percée pour le rivet.

    `depth` est la distance de sa face arrière au plan XZ, vers l'avant (-Y).
    """
    x, z = rivet_position()
    with BuildPart() as builder:
        # Le plan XZ a sa normale vers -Y : l'extrusion va de la face arrière vers l'avant
        with BuildSketch(Plane.XZ.offset(depth)) as sketch:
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
    Construit le livret, sur le même axe que le socle, devant lui.

    Son dos est à `booklet_distance` du siège du rivet du socle, et il est centré sur
    l'axe des cadrans. Les couvertures encadrent les pages, et le rivet est dans le coin
    haut gauche, tête avant contre la couverture avant.
    """
    depth = u.rivet_seat + c.booklet_distance
    last = c.booklet_pages + 1
    leaves = []
    for number in range(last + 1):
        if number in (0, last):
            side = "arrière" if number == 0 else "avant"
            label, color = c.booklet_cover
            label, thickness = f"{label} {side}", c.cardboard_thickness
        else:
            label, color = c.booklet_page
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
