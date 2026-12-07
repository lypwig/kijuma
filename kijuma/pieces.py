"""Les patrons des pièces : présentoir, livret, platines de test, cadrans et papier."""

import logging
from dataclasses import replace

from build123d import *

from . import config as c
from . import utils as u
from .backdrop import backdrop_face
from .base import base_sheet
from .booklet import bend_length, flat_cover, flat_face, leaf, smiley_wires, spine_width
from .card import (
    card_counts,
    card_digits,
    card_outline,
    card_ticks,
    participants,
)
from .dial import dial_angle, dial_sheet, engraving_marks
from .flat import Panel, flat_piece, inverted
from .label import label_outline, label_text, proposal_texts
from .layout import back_panel_z
from .nest import (
    Piece,
)
from .smiley import mood, smiley_lines
from .text import text_strokes
from .wrap import back_sheet_strokes, wrap_corner_marks, wrap_cuts

logger = logging.getLogger(__name__)


def cover_piece() -> Piece:
    """
    Retourne le patron de la couverture du livret : une bande d'une pièce, pliée deux fois.

    Les côtés sont reliés par la tranche, entre deux plis. Les trous du rivet sont à
    découper.
    """
    outline = flat_cover()
    box = outline.bounding_box()

    # Les plis sont tracés à mi-longueur des bandes qui relient les côtés à la tranche
    bend, spine = bend_length(), spine_width()
    folds = [
        Edge.make_line((box.min.X, y, 0), (box.max.X, y, 0))
        for y in (-bend / 2, -bend - spine - bend / 2)
    ]
    shift = Location((-box.min.X, -box.min.Y, 0))
    return Piece(
        c.booklet.cover.group_label,
        outline.moved(shift),
        [wire.moved(shift) for wire in (outline.outer_wire(), *outline.inner_wires())],
        [],
        [],
        mountain_folds=[fold.moved(shift) for fold in folds],
        mountain_angles=[90.0] * len(folds),  # les 2 plis de la tranche sont à angle droit
    )


def zigzag(x: float, length: float) -> Wire:
    """Retourne le zigzag, centré sur la verticale `x`, sur la longueur de la platine."""
    margin, step = c.accessories.test_board.margin, c.accessories.test_board.zigzag_step
    amplitude = c.accessories.test_board.zigzag_amplitude
    count = round((length - 2 * margin) / step)
    points = [
        (x + amplitude * (-1) ** i, margin + i * (length - 2 * margin) / count)
        for i in range(count + 1)
    ]
    return Wire.make_polygon([Vector(px, py) for px, py in points], close=False)


def calibration_digits(x: float, length: float) -> list[Wire]:
    """Retourne les chiffres de 9 à 0, de bas en haut, centrés sur la verticale `x`."""
    size, margin = c.accessories.dipsticks.digit_size, c.accessories.test_board.margin
    pitch = (length - 2 * margin - size) / 9
    return [
        stroke.moved(Location((x, margin + size / 2 + (9 - digit) * pitch, 0)))
        for digit in range(10)
        for stroke in text_strokes(str(digit), size)
    ]


def calibration_smileys(x: float, length: float) -> list[Wire]:
    """Retourne les smileys de tous les types, de haut en bas, centrés sur `x`."""
    size, margin = c.booklet.pages.smiley_size, c.accessories.test_board.margin
    count = len(c.materials.colored_paper.mentions)
    pitch = (length - 2 * margin - size) / (count - 1) if count > 1 else 0
    return [
        wire
        for rank in range(count)
        for wire in smiley_lines(
            (x, length - margin - size / 2 - rank * pitch),
            mood(rank, count),
            size,
        )
    ]


def calibration_piece() -> Piece:
    """
    Retourne la platine de test des paramètres de découpe.

    Un rectangle aux coins arrondis, plié sur sa longueur par 2 traits parallèles au
    milieu, espacés de `accessories.test_board.fold_gap` : un pli vallée, puis un pli
    montagne. Un côté porte un zigzag gravé, l'autre les chiffres de 0 à 9, de la taille de
    ceux de la jauge, et entre les plis, les smileys de tous les types, du sourire à la
    colère.
    """
    length, width = c.accessories.test_board.width, c.accessories.test_board.height
    rect = Face.make_rect(width, length).moved(Location((width / 2, length / 2, 0)))
    outline = rect.fillet_2d(c.construction.fillet.large, rect.vertices())

    # Les 2 plis encadrent la tranche : chaque côté est large de la moitié du reste
    side = (width - c.accessories.test_board.fold_gap) / 2
    valley, mountain = (
        Edge.make_line((x, 0, 0), (x, length, 0)) for x in (side, width - side)
    )
    engravings = [
        zigzag(side / 2, length),
        *calibration_digits(width - side / 2, length),
        *calibration_smileys(width / 2, length),
    ]
    return Piece(
        c.accessories.test_board.group_label,
        outline,
        [outline.outer_wire()],
        [valley],
        engravings,
        mountain_folds=[mountain],
        fold_angles=[c.accessories.test_board.fold_angle],
        mountain_angles=[c.accessories.test_board.fold_angle],
    )


def copies(piece: Piece, amount: int) -> list[Piece]:
    """Retourne `amount` exemplaires de la pièce, numérotés s'il y en a plusieurs."""
    if amount == 1:
        return [piece]
    return [replace(piece, label=f"{piece.label} {n}") for n in range(1, amount + 1)]


def repeated(piece: Piece, amount: int) -> list[Piece]:
    """Retourne `amount` exemplaires de `piece`, numérotés s'il y en a plusieurs."""
    return [piece] if amount == 1 else copies(piece, amount)


def merit_profiles_amount(amount: int | None) -> int:
    """Retourne `amount` profils de mérite, sinon `merit_profile.general.amount`."""
    return c.merit_profile.general.amount if amount is None else amount


def calibration_pieces(amount: int | None = None) -> list[Piece]:
    """Retourne `amount` platines de test, sinon `accessories.test_board.amount`."""
    amount = c.accessories.test_board.amount if amount is None else amount
    return copies(calibration_piece(), amount) if amount else []


def flat_pieces(booklets: int | None = None, profiles: int | None = None) -> list[Piece]:
    """
    Retourne les patrons du présentoir et des couvertures du livret, en carton.

    Il y a une couverture par exemplaire du livret : `booklets`, sinon
    `booklet.general.amount`. Il y a un présentoir par profil de mérite : `profiles`,
    sinon `merit_profile.general.amount`.
    """
    amount = c.booklet.general.amount if booklets is None else booklets
    logger.info("Construction de %s", c.merit_profile.display_stand.group_label)
    _, sheet = base_sheet()
    back_z = back_panel_z(sheet)

    def back_face(face: Face) -> bool:
        return abs(face.center().Z - back_z) < u.TOLERANCE

    # Le carton est retourné : ses faces extérieures sont au-dessus pendant la découpe, et
    # on y grave le texte. Ses plis vallée sont donc vus de l'autre côté. Les coins de la
    # feuille de proposition ne sont pas gravés sur le patron : ils ne sont que dans la vue.
    stand = inverted(
        flat_piece(
            c.merit_profile.display_stand.group_label,
            sheet,
            panels=[
                Panel(
                    lambda f: abs(f.center().Z) < u.TOLERANCE,
                    wrap_corner_marks(),
                    wrap_cuts(),
                ),
                Panel(back_face, back_sheet_strokes(), []),
            ],
        ),
    )
    pieces = repeated(stand, merit_profiles_amount(profiles))
    logger.info("Construction de %s", c.booklet.cover.group_label)
    return [*pieces, *(copies(cover_piece(), amount) if amount else [])]


def paper_piece(
    outline: Face,
    label: str,
    engravings: list[Wire] | None = None,
    back: list[Wire] | None = None,
) -> Piece:
    """
    Retourne le patron d'une pièce en papier, découpée suivant son contour.

    `back` est la gravure de l'autre face, telle qu'on la lit de ce côté-là : le patron
    la garde retournée, comme elle se voit à travers le papier depuis le recto.
    """
    corner = outline.bounding_box().min
    shift = Location((-corner.X, -corner.Y, 0))
    axis = Plane.YZ.offset(outline.bounding_box().size.X / 2)
    return Piece(
        label,
        outline.moved(shift),
        [wire.moved(shift) for wire in (outline.outer_wire(), *outline.inner_wires())],
        [],
        [wire.moved(shift) for wire in engravings or []],
        back=[wire.moved(shift).mirror(axis) for wire in back or []],
    )


def card_pairs(counts: list[int]) -> list[tuple[int, int | None]]:
    """
    Retourne les jauges de `counts` rangées 2 par 2, par nombre de participants croissant.

    Chaque papier a le 1er nombre au recto et le 2e au verso, qui manque au dernier si
    leur nombre est impair : `[5, 10, 11, 12]` donne `[(5, 10), (11, 12)]`.
    """
    ordered = sorted(counts)
    return [
        (ordered[i], ordered[i + 1] if i + 1 < len(ordered) else None)
        for i in range(0, len(ordered), 2)
    ]


def card_marks(count: int) -> list[Wire]:
    """Retourne la graduation et les chiffres de la jauge de `count` participants."""
    # La jauge lit `PARTICIPANTS_AMOUNT` : on le change le temps de la dessiner
    with participants(count):
        return card_ticks() + card_digits()


def dial_pieces(profiles: int | None = None) -> list[Piece]:
    """Retourne les patrons des cadrans, avec leur gravure, pour `profiles` profils."""
    amount = merit_profiles_amount(profiles)
    pieces = []
    for i, label in enumerate(u.dial_labels()):
        logger.info("Construction de %s", label)
        _, sheet = dial_sheet(dial_angle(i))
        piece = replace(flat_piece(label, sheet, engraving_marks(i)), color=label)
        pieces.extend(repeated(piece, amount) if amount else [])
    return pieces


def backdrop_pieces(profiles: int | None = None) -> list[Piece]:
    """Retourne les patrons des cadrans de fond, en papier, pour `profiles` profils."""
    amount = merit_profiles_amount(profiles)
    piece = paper_piece(backdrop_face(), c.merit_profile.backdrop.group_label)
    return repeated(piece, amount) if amount else []


def paper_pieces(
    proposals: list[str] | None = None,
    cards: list[int] | None = None,
    booklets: int | None = None,
    profiles: int | None = None,
) -> list[Piece]:
    """
    Retourne les patrons des cadrans, cadrans de fond, libellés, jauges et pages du livret.

    Il y a les cadrans et le cadran de fond de `profiles` profils de mérite, ou de
    `merit_profile.general.amount`.

    Il y a un libellé par proposition : sans `proposals`, ceux de
    `accessories.proposal_sheets.propositions`. Sans `cards`, il n'y a qu'une jauge, avec
    `PARTICIPANTS_AMOUNT` participants. Il y a les pages de `booklets` exemplaires du
    livret, ou de `booklet.general.amount`.
    """
    amount = c.booklet.general.amount if booklets is None else booklets
    texts = proposals or proposal_texts()
    pieces = dial_pieces(profiles)
    pieces += backdrop_pieces(profiles)
    pieces += [
        paper_piece(
            label_outline(),
            f"{c.accessories.proposal_sheets.group_label} {text}",
            label_text(text),  # sans les traits des fentes, que la vue seule montre
        )
        for text in texts
    ]
    group = c.accessories.dipsticks.group_label
    if c.export.paper_sheet.double_sided:
        # Chaque papier porte 2 jauges : l'une au recto, l'autre au verso
        for front, back in card_pairs(cards or card_counts()):
            label = f"{group} {front}" + (f"-{back}" if back else "")
            marks = card_marks(back) if back else None
            pieces.append(paper_piece(card_outline(), label, card_marks(front), marks))
    else:
        pieces += [
            paper_piece(card_outline(), f"{group} {count}", card_marks(count))
            for count in cards or card_counts()
        ]

    # Les pages du livret, une par cadran, sont découpées avec leur trou de rivet
    for i, label in enumerate(u.dial_labels()):
        if amount:
            page = flat_face(leaf(0, u.PAPER_THICKNESS, slot=i))
            name = f"{c.booklet.pages.group_label} {label}"
            piece = replace(paper_piece(page, name, smiley_wires(i)), color=label)
            pieces.extend(copies(piece, amount))
    return pieces
