"""Le rivet, avec une tête à chaque bout."""

from build123d import *

from . import config as c


def rivet(length: float) -> Part:
    """Construit le rivet des cadrans au présentoir, avec une tête à chaque bout."""
    head_diam, head_thickness = c.rivet_head
    center = Align.CENTER, Align.CENTER
    with BuildPart() as builder:
        # Première tête, au-dessus du repère ; seconde tête identique, `length` plus bas
        for z, align in ((0, Align.MIN), (-length, Align.MAX)):
            with Locations((0, 0, z)):
                head = Cylinder(head_diam / 2, head_thickness, align=(*center, align))
            free_face = head.faces().sort_by(Axis.Z)[-1 if align == Align.MIN else 0]
            fillet(free_face.edges().filter_by(GeomType.CIRCLE), c.light_fillet)
        Cylinder(c.rivet_diam / 2, length, align=(*center, Align.MAX))

    part = builder.part
    part.label = c.rivet[0]
    part.color = Color(c.rivet[1])
    return part
