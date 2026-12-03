"""Le libellé de la proposition, en papier fin, tenu par les fentes verticales du rabat."""

from build123d import *

from . import config as c
from . import utils as u
from .base import wrap_slits
from .text import text_strokes


def label_outline() -> Face:
    """Construit le contour du libellé, centré sur l'origine."""
    width, height = c.proposal_size
    with BuildSketch() as sketch:
        Rectangle(width, height)
        fillet(sketch.vertices(), c.fillet)
    return sketch.sketch.face()


def label_text(text: str | None = None) -> list[Wire]:
    """
    Construit les traits du texte du libellé, d'une seule ligne, centrés sur l'origine.

    Sans `text`, c'est `proposal_text_content`.
    """
    return text_strokes(
        c.proposal_text_content if text is None else text,
        c.proposal_text_size,
    )


def label_location() -> Location:
    """
    Retourne la place du libellé sur l'assemblage.

    Il est plaqué contre la face avant du rabat, qui est à y = 0, et centré sur le rivet
    en largeur, entre les fentes verticales, et sur elles en hauteur.
    """
    return Location((0, 0, -c.base_size / 2 + c.base_wrap_slot_v_height))


def is_vertical(edge: Edge) -> bool:
    """Retourne si l'arête est un segment vertical, dans le repère de l'esquisse."""
    return abs(edge.start_point().X - edge.end_point().X) < u.TOLERANCE


def label_slits() -> list[Wire]:
    """
    Retourne les traits qui épousent les fentes verticales du rabat, centrés sur l'origine.

    Ce sont les fentes elles-mêmes (trait vertical et congés), ramenées dans le repère du
    libellé : gravées sur le papier, elles montrent où il se tient. Les prolongements
    horizontaux sont laissés de côté : ils ne sont que dans les découpes du rabat.
    """
    shift = Location((0, -label_location().position.Z, 0))
    wires = []
    for slit in wrap_slits():
        edges = [e for e in slit.edges() if e.geom_type != GeomType.LINE or is_vertical(e)]
        wires.append(Wire(edges).moved(shift))
    return wires


def label_engraving(text: str | None = None) -> list[Wire]:
    """Retourne tous les traits gravés sur le libellé : son texte et les fentes."""
    return [*label_text(text), *label_slits()]


def proposal() -> Compound:
    """Construit le libellé : le papier, son texte et les traits des fentes, devant."""
    paper = u.paper_sheet(label_outline())

    # Les traits sont lus depuis l'avant, tracés d'un seul trait, sans épaisseur
    lines = u.engrave(label_engraving(), Plane.XZ.offset(u.PAPER_THICKNESS))

    group = Compound(label=c.proposal_group_label, children=[paper, lines])
    group.locate(label_location())
    return group
