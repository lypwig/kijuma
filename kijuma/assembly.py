"""Crée l'assemblage : le profil de mérite, le livret et les accessoires."""

from build123d import *
from build123d.topology import Shape

from . import config as c
from . import utils as u
from .backdrop import backdrop
from .base import base
from .booklet import booklet
from .card import card, card_counts, card_width, floor_card
from .dial import dial, dial_angle, engraving
from .label import floor_proposal, proposal, proposal_texts
from .pieces import calibration_piece
from .rivet import rivet
from .wrap import front_engraving, stand_engraving, wrap_lines


def bend_about[S: Shape](shape: S, x: float, angle: float, z: float = 0) -> S:
    """Relève la pièce de `angle` autour du pli, parallèle à Y, en (`x`, `z`)."""
    return shape.rotate(Axis((x, 0, z), (0, 1, 0)), -angle)


def bent_test_board() -> Compound:
    """
    Construit la platine de test pliée, à l'origine de son repère.

    C'est la pièce de l'export, en carton, gravée sur sa face du dessus : un côté porte le
    zigzag, l'autre les chiffres, et la tranche, entre les 2 traits, les smileys. C'est une
    tôle d'une seule pièce, comme le présentoir : la tranche reste à plat et chaque côté est
    plié de `test_board.fold_angle` par un pli arrondi, celui du zigzag vers le bas (pli
    vallée), celui des chiffres vers le haut (pli montagne). Les côtés sont aussi longs que
    ceux de la pièce à plat, mesurés depuis les traits de pliage, au niveau de la face du
    dessus.
    """
    piece = calibration_piece()
    thickness, angle = c.materials.cardboard.thickness, c.accessories.test_board.fold_angle
    first, second = sorted(
        fold.center().X for fold in [*piece.folds, *piece.mountain_folds]
    )
    reach = piece.outline.bounding_box()

    # La tranche est la tôle de départ, sous la face du dessus, au niveau des gravures.
    # Chaque côté est un rabat de la longueur de celui de la pièce à plat. Le coin vif de
    # la face du dessus est sur le trait de pliage : à l'extérieur du pli pour le pli
    # vallée, à l'intérieur pour le pli montagne.
    with BuildPart() as builder:
        with BuildSheet(
            Plane.XY.offset(thickness),
            thickness=thickness,
            bend_radius=c.construction.bend.radius,
        ) as sheet:
            with BuildSketch(), Locations(((first + second) / 2, reach.center().Y)):
                Rectangle(second - first, reach.size.Y)
            left, right = sheet.rims().filter_by(Axis.Y).sort_by(Axis.X)
            flange(
                left,
                first - reach.min.X,
                -angle,
                position=BendPosition.MATERIAL_OUTSIDE,
                length_from=LengthFrom.OUTER_SHARP,
            )
            flange(
                right,
                reach.max.X - second,
                angle,
                position=BendPosition.MATERIAL_INSIDE,
                length_from=LengthFrom.INNER_SHARP,
            )
            tips = sheet.vertices().sort_by(Axis.X)
            fillet([*tips[:2], *tips[-2:]], c.construction.fillet.large)
        thicken()
    board = u.painted(
        builder.part,
        c.materials.cardboard.label,
        c.materials.cardboard.color,
    )

    # Les gravures, tracées à plat sur la face du dessus, suivent le côté où elles sont
    zigzag, *others = piece.engravings
    numbers = [w for w in others if second < w.bounding_box().center().X]
    smileys = [w for w in others if first < w.bounding_box().center().X < second]
    top = Location((0, 0, thickness))
    lines = u.engrave(
        [
            bend_about(zigzag.moved(top), first, angle, thickness),
            *(
                bend_about(number.moved(top), second, angle, thickness)
                for number in numbers
            ),
            *(smiley.moved(top) for smiley in smileys),
        ],
        Plane.XY,
    )
    return Compound(label=piece.label, children=[board, lines])


def floor_test_board(right: float) -> Compound:
    """
    Construit la platine de test posée au sol, jusqu'à l'abscisse `right`.

    Elle repose sur le sol, au niveau du bas du présentoir, le long du plan avant.
    """
    group = bent_test_board()
    box = group.bounding_box()
    group.locate(Location((right - box.max.X, -box.min.Y, -u.base_half_width - box.min.Z)))
    return group


def merit_profile() -> Compound:
    """Construit le profil de mérite : présentoir, rivet, cadrans, jauge et libellé."""
    base_part = base()
    screw_part = rivet(c.merit_profile.general.rivet_length)

    # Présentoir : siège de la tête du rivet sur la face avant de la jauge, axe Z vers -Y
    RigidJoint("screw_seat", base_part, Location((0, -u.rivet_seat, 0), (90, 0, 0)))

    # Rivet : repère sous la tête
    RigidJoint("seat", screw_part, Location((0, 0, 0)))

    dials = []
    for i, color in enumerate(c.materials.colored_paper.colors):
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
                label=c.materials.colored_paper.labels[i],
                children=[dial_part, engraving_part],
            ),
        )
    dials_group = Compound(label=c.merit_profile.dials.group_label, children=groups)

    # Au repos, les cadrans sont au 0 de la jauge, à la marge de la course du bout gauche
    dials_group.location = (
        Location((0, 0, 0), (0, u.travel_margin, 0)) * dials_group.location
    )
    base_part.label = c.materials.cardboard.label

    # Le cadran de fond est fixe, derrière tous les autres, contre le panneau arrière
    backdrop_part = backdrop()
    backdrop_part.location = Location(
        (0, c.materials.cardboard.thickness + u.layers * u.dial_thickness, 0),
    )
    backdrop_group = Compound(
        label=c.merit_profile.backdrop.group_label,
        children=[backdrop_part],
    )

    # La 1ère jauge et la 1ère proposition sont sur le rabat, les autres à plat au sol, à
    # gauche du présentoir : d'abord les jauges, puis les propositions, plus loin
    first_count, *other_counts = card_counts()
    first, *others = proposal_texts()
    right = -u.base_right
    floor = []
    if other_counts:
        right -= c.assembly.positions.x_gap
        floor += [floor_card(count, rank, right) for rank, count in enumerate(other_counts)]
        right -= card_width()
    right -= c.assembly.positions.x_gap
    floor += [floor_proposal(text, rank, right) for rank, text in enumerate(others)]

    # La platine de test est posée à plat, à gauche des libellés
    if others:
        right -= c.accessories.proposal_sheets.width + c.assembly.positions.x_gap
    floor.append(floor_test_board(right))
    return Compound(
        label=c.merit_profile.general.group_label,
        children=[
            Compound(
                label=c.merit_profile.display_stand.group_label,
                children=[base_part, stand_engraving(), front_engraving(), wrap_lines()],
            ),
            screw_part,
            dials_group,
            backdrop_group,
            card(first_count),
            proposal(first),
        ],
    )


def accessories() -> Compound:
    """
    Construit les accessoires posés à plat au sol, à gauche du présentoir.

    La 1ère jauge et la 1ère proposition sont sur le rabat, avec le profil de mérite : les
    autres sont ici, d'abord les jauges, puis les propositions, plus loin, puis la platine
    de test. Chaque famille est un groupe, la platine en est un à elle seule.
    """
    _, *other_counts = card_counts()
    _, *others = proposal_texts()
    right = -u.base_right
    groups = []
    if other_counts:
        right -= c.assembly.positions.x_gap
        cards = [floor_card(count, rank, right) for rank, count in enumerate(other_counts)]
        groups.append(
            Compound(label=c.accessories.dipsticks.floor_group_label, children=cards),
        )
        right -= card_width()
    right -= c.assembly.positions.x_gap
    if others:
        sheets = [floor_proposal(text, rank, right) for rank, text in enumerate(others)]
        groups.append(
            Compound(
                label=c.accessories.proposal_sheets.floor_group_label,
                children=sheets,
            ),
        )
        # La platine de test est à gauche des libellés
        right -= c.accessories.proposal_sheets.width + c.assembly.positions.x_gap
    groups.append(floor_test_board(right))
    return Compound(label=c.accessories.general.group_label, children=groups)


def assembly() -> Compound:
    """Construit l'assemblage : le profil de mérite, le livret et les accessoires."""
    return Compound(
        label=c.assembly.general.group_label,
        children=[merit_profile(), booklet(), accessories()],
    )
