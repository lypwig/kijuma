"""Le libellé de la proposition, en papier fin, tenu par les fentes verticales du rabat."""

from build123d import *

from . import config as c
from . import utils as u
from .text import text_strokes
from .wrap import wrap_slits


def label_outline() -> Face:
    """Construit le contour du libellé, centré sur l'origine."""
    width, height = (
        c.accessories.proposal_sheets.width,
        c.accessories.proposal_sheets.height,
    )
    with BuildSketch() as sketch:
        Rectangle(width, height)
        fillet(sketch.vertices(), c.construction.fillet.large)
    return sketch.sketch.face()


def proposal_texts() -> list[str]:
    """Retourne les `proposal_sheets.propositions` de la config, au moins une (vide)."""
    return [
        proposal
        for text in c.accessories.proposal_sheets.propositions
        if (proposal := text.strip())
    ] or [
        "",
    ]


def label_text(text: str | None = None) -> list[Wire]:
    """
    Construit les traits du texte du libellé, d'une seule ligne, centrés sur l'origine.

    Sans `text`, c'est la 1ère proposition de `accessories.proposal_sheets.propositions`.
    """
    return text_strokes(
        proposal_texts()[0] if text is None else text,
        c.accessories.proposal_sheets.text_size,
    )


def label_location() -> Location:
    """
    Retourne la place du libellé sur l'assemblage.

    Il est plaqué contre la face avant du rabat, qui est à y = 0, et centré sur le rivet
    en largeur, entre les fentes verticales, et sur elles en hauteur.
    """
    return Location(
        (
            0,
            0,
            -u.base_half + c.merit_profile.proposal_slots.height,
        ),
    )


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


def proposal(text: str | None = None) -> Compound:
    """Construit le libellé : le papier, son texte et les traits des fentes, devant."""
    paper = u.paper_sheet(label_outline())

    # Les traits sont lus depuis l'avant, tracés d'un seul trait, sans épaisseur
    lines = u.engrave(label_engraving(text), Plane.XZ.offset(u.PAPER_THICKNESS))

    group = Compound(
        label=c.accessories.proposal_sheets.group_label,
        children=[paper, lines],
    )
    group.locate(label_location())
    return group


def floor_proposal(text: str, rank: int, right: float) -> Compound:
    """
    Construit le libellé de `text` posé à plat au sol, jusqu'à l'abscisse `right`.

    Les libellés du rang `rank` (de 0) se suivent vers l'arrière, le 1er partant du plan
    avant du présentoir. Le texte se lit d'en haut, depuis l'avant.
    """
    group = proposal(text)
    group.label = f"{c.accessories.proposal_sheets.group_label} {text}"
    width, height = (
        c.accessories.proposal_sheets.width,
        c.accessories.proposal_sheets.height,
    )

    # Tourner de -90° autour de X couche le libellé : sa face avant est vers le haut, et
    # son haut vers l'arrière. Il repose sur le sol, au niveau du bas du présentoir.
    x = right - width / 2
    y = height / 2 + rank * (height + c.assembly.positions.y_gap)
    group.locate(Location((x, y, -u.base_half_width), (-90, 0, 0)))
    return group
