"""Le label de la proposition, en papier fin, tenu par les fentes verticales du rabat."""

from build123d import *
from HersheyFonts import HersheyFonts

from . import utils as u
from . import values as v
from .base import wrap_fold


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


def label_text() -> list[Wire]:
    """Construit les traits du texte du label, d'une seule ligne, centrés sur l'origine."""
    font = HersheyFonts()
    font.load_default_font(v.proposal_font)
    font.normalize_rendering(v.proposal_font_size)
    # La police donne des segments : on enchaîne ceux qui se suivent en un seul trait
    strokes: list[list[tuple[float, float]]] = []
    for start, end in font.lines_for_text(v.proposal_text_content):
        if strokes and strokes[-1][-1] == start:
            strokes[-1].append(end)
        else:
            strokes.append([start, end])
    points = [p for stroke in strokes for p in stroke]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    center = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return [
        Wire.make_polygon(
            [Vector(x - center[0], y - center[1]) for x, y in stroke],
            close=False,
        )
        for stroke in strokes
    ]


def stroke_face(stroke: Wire) -> Face:
    """Épaissit un trait à la largeur de la gravure, bouts arrondis, sans le remplir."""
    half = v.proposal_stroke_width / 2
    face = Face(stroke.offset_2d(half, kind=Kind.ARC))
    # Un trait fermé (le « o ») devient un anneau : on retire l'intérieur
    if stroke.is_closed:
        return (face - Face(stroke.offset_2d(-half, kind=Kind.ARC))).face()
    return face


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
