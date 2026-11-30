"""Le libellé de la proposition, en papier fin, tenu par les fentes verticales du rabat."""

from build123d import *

from . import config as c
from . import utils as u
from .base import wrap_fold
from .text import stroke_face, text_strokes


def label_size() -> tuple[float, float]:
    """Retourne la largeur et la hauteur du papier du libellé."""
    return c.proposal_size


def label_outline() -> Face:
    """Construit le contour du libellé, centré sur l'origine."""
    width, height = label_size()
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

    Il est plaqué contre la face avant du rabat replié, et centré sur le rivet en
    largeur, entre les fentes verticales, et sur elles en hauteur.
    Il suit le rabat quand celui-ci est ouvert.
    """
    # La jauge est ailleurs sur le rabat : le libellé n'a rien entre lui et le rabat
    wrap_front = u.cover_offset + u.min_gap + c.cardboard_thickness
    folded = Location(
        (
            0,
            -wrap_front,
            -c.base_size / 2 + c.base_wrap_slot_v_height,
        ),
    )
    return wrap_fold() * folded


def proposal() -> Compound:
    """Construit le libellé : le papier et son texte sur la face avant."""
    # Le plan XZ a sa normale vers -Y, vers l'avant : le papier va de y = -épaisseur à 0
    with BuildPart() as paper_builder:
        with BuildSketch(Plane.XZ.offset(c.paper_thickness)):
            insert(label_outline())
        extrude(amount=-c.paper_thickness)
    paper = paper_builder.part
    paper.label = c.proposal_sheet[0]
    paper.color = Color(*c.proposal_sheet[1])

    # Le texte est lu depuis l'avant, tracé d'un trait, chaque trait épaissi à la largeur de
    # la gravure, bouts arrondis
    faces = [stroke_face(stroke) for stroke in label_text()]
    text = u.engrave(faces, Plane.XZ.offset(c.paper_thickness), c.paper_thickness / 10)
    text.label = c.proposal_text[0]
    text.color = Color(*c.proposal_text[1])

    group = Compound(label=c.proposal_group_label, children=[paper, text])
    group.locate(label_location())
    return group
