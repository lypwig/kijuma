"""Le libellé de la proposition, en papier fin, tenu par les fentes verticales du rabat."""

from build123d import *

from . import config as c
from . import utils as u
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


def proposal() -> Compound:
    """Construit le libellé : le papier et son texte sur la face avant."""
    paper = u.paper_sheet(label_outline())

    # Le texte est lu depuis l'avant, tracé d'un trait, sans épaisseur
    text = u.engrave(label_text(), Plane.XZ.offset(c.paper_thickness))

    group = Compound(label=c.proposal_group_label, children=[paper, text])
    group.locate(label_location())
    return group
