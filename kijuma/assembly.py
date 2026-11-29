"""Crée l'assemblage du profile de mérite, contenant le socle et les cadrans."""

from build123d import *

from . import config as c
from . import utils as u
from .base import base
from .card import card
from .dial import dial
from .label import proposal


def rivet(length: float) -> Part:
    """Construit le rivet des cadrans au socle, avec une tête à chaque bout."""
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


def assembly() -> Compound:
    """Construit l'assemblage."""
    base_part = base()
    screw_part = rivet(c.rivet_length)

    # Socle : siège de la tête du rivet sur la face avant de la carte, axe Z vers -Y
    RigidJoint("screw_seat", base_part, Location((0, -u.rivet_seat, 0), (90, 0, 0)))
    # Rivet : repère sous la tête
    RigidJoint("seat", screw_part, Location((0, 0, 0)))

    dials = []
    for i, (label, color) in enumerate(c.dials):
        flap_extra = (len(c.dials) - 1 - i) * c.cardboard_thickness
        dial_part = dial(i * c.dial_tab_step, i * c.dial_slot_step, flap_extra)
        dial_part.label = label
        dial_part.color = Color(*color)
        # Rivet : pivot du cadran, sous la tête : carte, rabat, volet, panneau, cadrans
        depth = u.rivet_seat + (i + 1) * c.cardboard_thickness
        axis = Axis((0, 0, -depth), (0, 0, 1))
        RevoluteJoint(f"pivot {i + 1}", screw_part, axis=axis)
        # Cadran : repère sur sa face avant (y = -épaisseur), axe Z vers -Y
        RigidJoint("pivot", dial_part, Location((0, -c.cardboard_thickness, 0), (90, 0, 0)))
        dials.append(dial_part)

    # Les joints sont tous créés avant d'attacher les pièces, qui déplace le rivet
    base_part.joints["screw_seat"].attach(screw_part.joints["seat"])
    for i, dial_part in enumerate(reversed(dials)):
        screw_part.joints[f"pivot {i + 1}"].attach(dial_part.joints["pivot"])

    dials_group = Compound(label=c.dials_group_label, children=dials)
    return Compound(
        label=c.assembly_label,
        children=[base_part, screw_part, dials_group, card(), proposal()],
    )
