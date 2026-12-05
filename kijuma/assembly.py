"""Crée l'assemblage : le profil de mérite (présentoir, cadrans) et le livret."""

from build123d import *

from . import config as c
from . import utils as u
from .base import base, foot_engraving, wrap_lines
from .booklet import booklet
from .card import card, card_counts, card_width, floor_card
from .dial import dial, dial_angle, engraving
from .export import calibration_piece
from .label import floor_proposal, proposal, proposal_texts
from .rivet import rivet


def floor_test_board(right: float) -> Compound:
    """
    Construit la platine de test posée à plat au sol, jusqu'à l'abscisse `right`.

    C'est la pièce de l'export, non pliée : du carton, gravé sur sa face du dessus. Elle
    repose sur le sol, au niveau du bas du présentoir, le long du plan avant.
    """
    piece = calibration_piece()
    box = piece.outline.bounding_box()
    thickness = c.materials.cardboard.thickness
    board = u.painted(
        extrude(piece.outline, amount=thickness),
        c.materials.cardboard.label,
        c.materials.cardboard.color,
    )
    lines = u.engrave(piece.engravings, Plane.XY.offset(thickness))
    group = Compound(label=piece.label, children=[board, lines])
    group.locate(Location((right - box.max.X, -box.min.Y, -u.base_half_width)))
    return group


def merit_profile() -> Compound:
    """Construit le profil de mérite : présentoir, rivet, cadrans, jauge, libellé, etc."""
    base_part = base()
    screw_part = rivet(c.construction.rivets.length)

    # Présentoir : siège de la tête du rivet sur la face avant de la jauge, axe Z vers -Y
    RigidJoint("screw_seat", base_part, Location((0, -u.rivet_seat, 0), (90, 0, 0)))

    # Rivet : repère sous la tête
    RigidJoint("seat", screw_part, Location((0, 0, 0)))

    dials = []
    for i, color in enumerate(c.merit_profile.dials.colors):
        dial_part = u.painted(dial(dial_angle(i)), c.materials.paper.label, color)

        # Rivet : pivot du cadran, sous la tête : jauge, rabat (le panneau avant), cadrans
        depth = u.rivet_seat + c.materials.cardboard.thickness + i * u.dial_thickness
        axis = Axis((0, 0, -depth), (0, 0, 1))
        RevoluteJoint(f"pivot {i + 1}", screw_part, axis=axis)

        # Cadran : repère sur sa face avant (y = -épaisseur), axe Z vers -Y
        RigidJoint("pivot", dial_part, Location((0, -u.dial_thickness, 0), (90, 0, 0)))
        dials.append(dial_part)

    # Les joints sont tous créés avant d'attacher les pièces, qui déplace le rivet
    base_part.joints["screw_seat"].attach(screw_part.joints["seat"])
    for i, dial_part in enumerate(reversed(dials)):
        screw_part.joints[f"pivot {i + 1}"].attach(dial_part.joints["pivot"])

    # Chaque cadran forme un groupe avec sa gravure, qui suivent sa position dans le rivet
    groups = []
    for i, dial_part in enumerate(dials):
        engraving_part = engraving(i)
        engraving_part.location = dial_part.location
        groups.append(
            Compound(
                label=c.merit_profile.dials.labels[i],
                children=[dial_part, engraving_part],
            ),
        )
    dials_group = Compound(label=c.merit_profile.dials.group_label, children=groups)

    # Au repos, les cadrans sont au 0 de la jauge, à la marge de la course du bout gauche
    dials_group.location = (
        Location((0, 0, 0), (0, u.travel_margin, 0)) * dials_group.location
    )
    base_part.label = c.merit_profile.display_stand.group_label

    # La 1ère jauge et la 1ère proposition sont sur le rabat, les autres à plat au sol, à
    # gauche du présentoir : d'abord les jauges, puis les propositions, plus loin
    first_count, *other_counts = card_counts()
    first, *others = proposal_texts()
    right = -u.base_right
    floor = []
    if other_counts:
        right -= c.viewer.positions.x_gap
        floor += [floor_card(count, rank, right) for rank, count in enumerate(other_counts)]
        right -= card_width()
    right -= c.viewer.positions.x_gap
    floor += [floor_proposal(text, rank, right) for rank, text in enumerate(others)]

    # La platine de test est posée à plat, à gauche des libellés
    if others:
        right -= c.accessories.proposal_sheets.width + c.viewer.positions.x_gap
    floor.append(floor_test_board(right))
    return Compound(
        label=c.merit_profile.general.group_label,
        children=[
            base_part,
            foot_engraving(),
            wrap_lines(),
            screw_part,
            dials_group,
            card(first_count),
            proposal(first),
            *floor,
        ],
    )


def assembly() -> Compound:
    """Construit l'assemblage, qui contient le profil de mérite et le livret."""
    return Compound(
        label=c.assembly.general.group_label,
        children=[merit_profile(), booklet()],
    )
