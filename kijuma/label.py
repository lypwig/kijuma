"""Le label de la proposition, en papier fin, tenu par les fentes verticales du rabat."""

from build123d import *

from . import utils as u
from . import values as v
from .base import wrap_fold
from .text import stroke_face, text_strokes


def label_size() -> tuple[float, float]:
    """Retourne la largeur et la hauteur du papier du label."""
    return v.proposal_size


def label_outline() -> Face:
    """Construit le contour du label, centré sur l'origine."""
    width, height = label_size()
    with BuildSketch() as sketch:
        Rectangle(width, height)
        fillet(sketch.vertices(), v.fillet)
    return sketch.sketch.face()


def label_text(text: str | None = None) -> list[Wire]:
    """
    Construit les traits du texte du label, d'une seule ligne, centrés sur l'origine.

    Sans `text`, c'est le texte défini dans les valeurs.
    """
    return text_strokes(
        v.proposal_text_content if text is None else text,
        v.proposal_font_size,
    )


def label_location() -> Location:
    """
    Retourne la place du label sur l'assemblage.

    Il est plaqué contre la face avant du rabat replié, et centré sur le rivet en
    largeur, entre les fentes verticales, et sur elles en hauteur.
    Il suit le rabat quand celui-ci est ouvert.
    """
    # La carte graduée est entre le rabat et le label
    wrap_front = u.cover_offset + u.min_gap + v.cardboard_thickness + v.paper_thickness
    folded = Location(
        (
            0,
            -wrap_front,
            -v.base_size / 2 + v.base_wrap_slot_v_height,
        ),
    )
    return wrap_fold() * folded


def proposal() -> Compound:
    """Construit le label : le papier et son texte sur la face avant."""
    # Le plan XZ a sa normale vers -Y, vers l'avant : le papier va de y = -épaisseur à 0
    with BuildPart() as paper_builder:
        with BuildSketch(Plane.XZ.offset(v.paper_thickness)):
            insert(label_outline())
        extrude(amount=-v.paper_thickness)
    paper = paper_builder.part
    paper.label = v.proposal_sheet[0]
    paper.color = Color(*v.proposal_sheet[1])

    # Le texte est lu depuis l'avant, tracé d'un trait
    with BuildPart() as text_builder:
        with BuildSketch(Plane.XZ.offset(v.paper_thickness)):
            # Chaque trait est épaissi à la largeur de la gravure, bouts arrondis
            for stroke in label_text():
                insert(stroke_face(stroke))
        extrude(amount=v.paper_thickness / 10)
    text = text_builder.part
    text.label = v.proposal_text[0]
    text.color = Color(*v.proposal_text[1])

    group = Compound(label=v.proposal_group_label, children=[paper, text])
    group.locate(label_location())
    return group
