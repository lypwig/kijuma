"""Exporte en SVG les patrons à plat de toutes les pièces, rangés sur une feuille."""

import argparse
import logging
from pathlib import Path
from unittest.mock import patch

from build123d import *
from build123d.topology.shape_core import Shape

from . import values as v
from .base import base_sheet
from .card import card_digits, card_outline, card_ticks
from .dial import dial_sheet
from .label import label_outline, label_text
from .nest import Piece, Placement, nest

logger = logging.getLogger(__name__)

CARDBOARD_FILE = "carton.svg"
PAPER_FILE = "papier.svg"

PARALLEL = 0.999  # cosinus minimal entre deux directions considérées parallèles
TOLERANCE = 1e-3  # distance en dessous de laquelle deux points sont confondus, en mm


def fold_joints(flat: Shape, folds: list[Edge]) -> list[Edge]:
    """Retourne les bords des pliages par lesquels ils se raccordent aux faces voisines."""
    joints = []
    for fold in folds:
        # Le pliage est la face dépliée qui contient sa ligne médiane
        bend = min(flat.faces(), key=lambda f: f.distance_to(fold.center()))
        direction = fold.tangent_at(0.5)
        joints += [
            e for e in bend.edges() if abs(e.tangent_at(0.5).dot(direction)) > PARALLEL
        ]
    return joints


def cut_lines(flat: Shape, joints: list[Edge]) -> list[Wire]:
    """
    Retourne les traits de découpe d'une tôle dépliée.

    Ce sont tous les bords des faces dépliées, sauf ceux par lesquels elles se raccordent
    à un pliage. En particulier, les bords d'une languette dépliée, qui touchent la tôle
    voisine sans en être reliés, sont à découper, même s'ils ne sont plus un contour.
    """
    edges = [edge for face in flat.faces() for edge in face.edges()]
    pieces = edges[0].fuse(*edges[1:]).edges()  # coupés là où ils se chevauchent
    kept = [
        e for e in pieces if not any(j.distance_to(e.center()) < TOLERANCE for j in joints)
    ]
    return list(Wire.combine(kept))


def flat_piece(label: str, sheet: BuildSheet) -> Piece:
    """Déplie la tôle, et retourne son patron : surface, traits de découpe et pliages."""
    logger.info("Dépliage de %s", label)
    flat, faces = unfold(sheet.sheet_local, sheet_parameters=sheet.sheet_parameters)
    folds = [f.bend_line for f in faces.values() if f.is_bend and f.bend_line]
    cuts = cut_lines(flat, fold_joints(flat, folds))
    # Les plats et les pliages, fusionnés en une seule surface, servent au rangement
    parts = flat.faces()
    outline = parts[0].fuse(*parts[1:]).clean().face()
    box = outline.bounding_box()
    shift = Location((-box.min.X, -box.min.Y, 0))
    return Piece(
        label,
        outline.moved(shift),
        [cut.moved(shift) for cut in cuts],
        [fold.moved(shift) for fold in folds],
    )


def flat_pieces() -> list[Piece]:
    """Retourne les patrons du socle et des cadrans."""
    logger.info("Construction de %s", v.base[0])
    _, sheet = base_sheet()
    pieces = [flat_piece(v.base[0], sheet)]
    for i, (label, _) in enumerate(v.dials):
        extra = (len(v.dials) - 1 - i) * v.cardboard_thickness
        logger.info("Construction de %s", label)
        _, sheet = dial_sheet(i * v.dial_tab_step, i * v.dial_slot_step, extra)
        pieces.append(flat_piece(label, sheet))
    return pieces


def add_layer(svg: ExportSVG, name: str, line: tuple[float, str, str]) -> None:
    """Ajoute au SVG le calque `name`, dont le trait est (épaisseur, couleur, type)."""
    weight, color, kind = line
    svg.add_layer(name, line_color=color, line_weight=weight, line_type=LineType[kind])


def export_svg(placements: list[Placement], path: str) -> None:
    """Écrit le SVG : la découpe, les pliages, et un cadre autour des découpes."""
    svg = ExportSVG(unit=Unit.MM, margin=v.export_margin)
    add_layer(svg, "Cadre", v.export_frame_line)
    add_layer(svg, "Decoupe", v.export_cut_line)
    add_layer(svg, "Pliage", v.export_fold_line)
    add_layer(svg, "Gravure", v.export_engrave_line)
    moved = [p.placed() for p in placements]
    # Le cadre entoure la boîte englobante des découpes, avec la marge
    box = Compound([piece.outline for piece in moved]).bounding_box()
    margin = v.export_margin
    frame = Rectangle(box.size.X + 2 * margin, box.size.Y + 2 * margin, align=Align.MIN)
    svg.add_shape(
        frame.wire().moved(Location((box.min.X - margin, box.min.Y - margin, 0))),
        "Cadre",
    )
    for piece in moved:
        svg.add_shape(piece.cuts, "Decoupe")
        svg.add_shape(piece.folds, "Pliage")
        svg.add_shape(piece.engravings, "Gravure")
    svg.write(path)


def paper_piece(outline: Face, label: str, engravings: list[Wire] | None = None) -> Piece:
    """Retourne le patron d'une pièce en papier, découpée suivant son contour."""
    corner = outline.bounding_box().min
    shift = Location((-corner.X, -corner.Y, 0))
    return Piece(
        label,
        outline.moved(shift),
        [outline.outer_wire().moved(shift)],
        [],
        [wire.moved(shift) for wire in engravings or []],
    )


def parse_proposals(text: str) -> list[str]:
    """Retourne les propositions d'un texte séparé par des virgules, sans les vides."""
    return [proposal for part in text.split(",") if (proposal := part.strip())]


def parse_participants(text: str) -> list[int]:
    """
    Retourne les nombres de participants d'un texte, comme une plage d'impression.

    Les valeurs sont séparées par des virgules, et une plage s'écrit avec un tiret :
    "5,10-12,25" donne 5, 10, 11, 12 et 25. Lève ValueError si le texte est invalide.
    """
    counts: list[int] = []
    for raw in text.split(","):
        part = raw.strip()
        if not part:
            continue
        first, dash, last = part.partition("-")
        try:
            start, end = int(first), int(last) if dash else int(first)
        except ValueError:
            msg = f"nombre de participants invalide : {part!r}"
            raise ValueError(msg) from None
        if not 0 < start <= end:
            msg = f"plage de participants invalide : {part!r}"
            raise ValueError(msg)
        counts += range(start, end + 1)
    return counts


def paper_pieces(
    proposals: list[str] | None = None,
    cards: list[int] | None = None,
) -> list[Piece]:
    """
    Retourne les patrons d'un label par proposition et d'une carte par effectif.

    Sans `proposals`, il n'y a qu'un label, avec le texte défini dans les valeurs. Sans
    `cards`, il n'y a qu'une carte, avec le nombre de participants défini dans les valeurs.
    """
    texts = proposals or [v.proposal_text_content]
    pieces = [
        paper_piece(
            label_outline(),
            f"{v.proposal_sheet[0]} {text}",
            list(label_text(text)),
        )
        for text in texts
    ]
    for count in cards or [v.participants_amount]:
        # La carte lit le nombre de participants des valeurs, changé le temps de la dessiner
        with patch.object(v, "participants_amount", count):
            engravings = card_ticks() + card_digits()
            pieces.append(paper_piece(card_outline(), f"{v.card[0]} {count}", engravings))
    return pieces


def setup_logging() -> None:
    """Affiche les messages de ce module, mais pas ceux, très bavards, de build123d."""
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    package = logging.getLogger(__package__)
    package.addHandler(handler)
    package.setLevel(logging.INFO)


def export_cardboard(path: Path) -> None:
    """Range les patrons du socle et des cadrans sur la feuille de carton, et les écrit."""
    placements = nest(flat_pieces())
    logger.info("Écriture de %s", path)
    export_svg(placements, str(path))
    used = max(p.placed().outline.bounding_box().max.X for p in placements)
    area = sum(p.piece.outline.area for p in placements)
    logger.info("%d pièces, longueur utilisée %.0f mm", len(placements), used)
    logger.info(
        "Taux d'utilisation : %.0f %%",
        100 * area / (used * v.export_cardboard_sheet_size[1]),
    )


def export_paper(
    path: Path,
    proposals: list[str] | None = None,
    cards: list[int] | None = None,
) -> None:
    """Range les labels et les cartes graduées sur la feuille de papier, et les écrit."""
    placements = nest(paper_pieces(proposals, cards), sheet=v.export_paper_sheet_size)
    logger.info("Écriture de %s", path)
    export_svg(placements, str(path))


def main(argv: list[str] | None = None) -> None:
    """Écrit les SVG du carton et du papier, dans le dossier donné en paramètre."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder",
        nargs="?",
        default="export",
        type=Path,
        help="dossier de sortie",
    )
    parser.add_argument(
        "--proposals",
        default="",
        metavar="TEXTE",
        help="noms des propositions, séparés par des virgules, un label chacune "
        "(remplace le texte de `proposal_text_content`)",
    )
    parser.add_argument(
        "--cards",
        default="",
        metavar="PLAGE",
        help="nombres de participants, une carte chacun, séparés par des virgules ou "
        'en plage avec un tiret, comme "5,10-12,25" '
        "(remplace `participants_amount`)",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--cardboard", action="store_true", help="n'exporter que le carton")
    group.add_argument("--paper", action="store_true", help="n'exporter que le papier")
    args = parser.parse_args(argv)
    try:
        cards = parse_participants(args.cards)
    except ValueError as error:
        parser.error(str(error))

    setup_logging()
    args.folder.mkdir(parents=True, exist_ok=True)
    if not args.paper:
        export_cardboard(args.folder / CARDBOARD_FILE)
    if not args.cardboard:
        export_paper(args.folder / PAPER_FILE, parse_proposals(args.proposals), cards)


if __name__ == "__main__":
    main()
