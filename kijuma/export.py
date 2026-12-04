"""Exporte en SVG les patrons à plat de toutes les pièces, rangés sur une feuille."""

import argparse
import logging
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import replace
from math import atan2, cos, degrees, hypot, pi, sin
from pathlib import Path
from typing import NamedTuple
from unittest.mock import patch
from xml.etree import ElementTree as ET

from build123d import *
from build123d.sheet_utils import FaceMap, UnfoldedFace
from build123d.topology.shape_core import Shape

from . import card as card_module
from . import config as c
from . import utils as u
from .base import base_sheet, foot_frame, foot_strokes, is_foot_inner, wrap_cuts
from .booklet import bend_length, flat_cover, flat_face, leaf, smiley_wires, spine_width
from .card import card_digits, card_outline, card_ticks
from .dial import dial_angle, dial_sheet, engraving_marks
from .label import label_engraving, label_outline
from .nest import Piece, Placement, Sheet, end_line, nest, used_length
from .pdf import write_pdf
from .text import text_strokes

logger = logging.getLogger(__name__)

CARDBOARD_FILE = "carton.svg"
PAPER_FILE = "papier.svg"
PDF_FILE = "apercu.pdf"
END_GROUP = "Fin"  # groupe SVG de la ligne où s'arrête le rangement
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
PARALLEL = 0.999  # cosinus minimal entre deux directions considérées parallèles
FIT_TOLERANCE = 0.05  # écart de rayon toléré entre un sommet de la tôle et du développé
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
    Retourne les traits de découpe d'un développé.

    Ce sont tous les bords des faces dépliées, sauf ceux par lesquels elles se raccordent
    à un pliage. En particulier, les bords d'une face dépliée qui touchent le développé
    voisin sans en être reliés sont à découper, même s'ils ne sont plus un contour.
    """
    edges = [edge for face in flat.faces() for edge in face.edges()]
    pieces = edges[0].fuse(*edges[1:]).edges()  # coupés là où ils se chevauchent
    kept = [
        e for e in pieces if not any(j.distance_to(e.center()) < TOLERANCE for j in joints)
    ]
    return list(Wire.combine(kept))


def flat_placement(flat: Shape, faces: FaceMap[UnfoldedFace]) -> Location:
    """
    Retourne le déplacement de l'esquisse d'un cadran à son développé.

    C'est une rotation, puis une translation, qui amènent le trou du rivet (l'origine) à sa
    place.

    Le dépliage ne dit pas où il pose la face principale : on le déduit des centres de
    gravité de la face avant et de son développé, qui ne sont pas confondus avec le trou.
    """
    flat_face = next(
        f
        for f in flat.faces()
        if any(abs(w.length - pi * c.rivet_diam) < TOLERANCE for w in f.inner_wires())
    )
    hole_wire = next(
        w for w in flat_face.inner_wires() if abs(w.length - pi * c.rivet_diam) < TOLERANCE
    )
    hole = hole_wire.edges()[0].arc_center
    sketch = faces[flat_face].sheet_face.center()
    offset = flat_face.center() - hole
    angle = degrees(atan2(offset.Y, offset.X) - atan2(sketch.Y, sketch.X))
    return Location((hole.X, hole.Y, 0), (0, 0, angle))


class Panel(NamedTuple):
    """Tracés d'un panneau de la tôle : le panneau, ses gravures et ses fentes."""

    face: Callable[[Face], bool]  # reconnaît la face de la tôle repliée du panneau
    engravings: Sequence[Wire]  # lignes à graver, dans le repère de la tôle ou du `frame`
    slits: Sequence[Wire]  # fentes sans épaisseur, de simples traits de découpe
    frame: Plane | None = (
        None  # plan de la face du panneau, s'il n'est pas parallèle à la tôle
    )


def centroid(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Retourne le centre de gravité des points."""
    return sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points)


def panel_fit(
    sheet_face: Face,
    flat_face: Face,
    frame: Plane | None = None,
) -> Callable[[Wire], Wire]:
    """
    Retourne le placement sur le patron des tracés d'un panneau, donnés dans la tôle.

    Le développé d'un panneau est déplacé, et retourné si sa face de référence regarde vers
    l'arrière. On cherche le déplacement qui fait coïncider au mieux ses sommets avec ceux
    du panneau de la tôle repliée, avec et sans retournement.

    Un panneau oblique à la tôle est donné dans le plan `frame` de sa face, de normale
    celle de la face : le panneau déplié n'est jamais retourné. Sans cela, le retournement
    serait ambigu, la face étant symétrique.
    """
    if frame:
        source = [
            (p.X, p.Y)
            for p in (frame.to_local_coords(v.center()) for v in sheet_face.vertices())
        ]
    else:
        source = [(v.X, v.Y) for v in sheet_face.vertices()]
    target = [(v.X, v.Y) for v in flat_face.vertices()]
    mid_target = (
        sum(x for x, _ in target) / len(target),
        sum(y for _, y in target) / len(target),
    )
    best: tuple[float, int, float, tuple[float, float]] | None = None
    for flip in (1,) if frame else (1, -1):
        points = [(x, flip * y) for x, y in source]
        mid = (
            sum(x for x, _ in points) / len(points),
            sum(y for _, y in points) / len(points),
        )
        polar = [(x - mid[0], y - mid[1]) for x, y in points]

        # Le sommet le plus loin du centre doit tomber sur un sommet du développé
        anchor = max(polar, key=lambda p: hypot(*p))
        for x, y in target:
            tx, ty = x - mid_target[0], y - mid_target[1]
            if abs(hypot(tx, ty) - hypot(*anchor)) > FIT_TOLERANCE:
                continue
            angle = atan2(ty, tx) - atan2(anchor[1], anchor[0])
            cos_a, sin_a = cos(angle), sin(angle)
            moved = [
                (
                    mid_target[0] + px * cos_a - py * sin_a,
                    mid_target[1] + px * sin_a + py * cos_a,
                )
                for px, py in polar
            ]
            error = sum(min(hypot(mx - x, my - y) for x, y in target) for mx, my in moved)
            if best is None or error < best[0]:
                best = error, flip, degrees(angle), mid
    if best is None:
        message = "Le panneau déplié ne correspond pas à celui de la tôle"
        raise ValueError(message)
    _, flip, angle, mid = best
    place = (
        Location((mid_target[0], mid_target[1], 0))
        * Location((0, 0, 0), (0, 0, angle))
        * Location((-mid[0], -mid[1], 0))
    )
    return lambda wire: (wire.mirror(Plane.XZ) if flip < 0 else wire).moved(place)


def wire_of(shape: Face | Wire) -> Wire:
    """Retourne le trait à graver : le contour d'une face, ou la ligne elle-même."""
    return shape if isinstance(shape, Wire) else shape.outer_wire()


def flat_piece(
    label: str,
    sheet: BuildSheet,
    engravings: Sequence[Face | Wire] | None = None,
    locate: Callable[[Shape, FaceMap[UnfoldedFace]], Location] = flat_placement,
    panels: Sequence[Panel] = (),
) -> Piece:
    """
    Déplie la tôle, et retourne son patron : surface, traits de découpe et pliages.

    `engravings` sont les faces ou lignes à graver, dans le plan de l'esquisse de la tôle.
    `panels` sont les gravures et les fentes sans épaisseur des panneaux de la tôle, tracées
    dans son repère : les fentes sont de simples traits de découpe.
    """
    logger.info("Dépliage de %s", label)
    flat, faces = unfold(sheet.sheet_local, sheet_parameters=sheet.sheet_parameters)
    folds = [f.bend_line for f in faces.values() if f.is_bend and f.bend_line]
    cuts = cut_lines(flat, fold_joints(flat, folds))

    # Les plats et les pliages, fusionnés en une seule surface, servent au rangement
    parts = flat.faces()
    outline = parts[0].fuse(*parts[1:]).clean().face()
    box = outline.bounding_box()
    shift = Location((-box.min.X, -box.min.Y, 0))
    place = shift * locate(flat, faces) if engravings else shift
    marks: list[tuple[Panel, Callable[[Wire], Wire]]] = []
    for panel in panels:
        flat_face = next(
            f
            for f in flat.faces()
            if not faces[f].is_bend and panel.face(faces[f].sheet_face)
        )
        marks.append(
            (panel, panel_fit(faces[flat_face].sheet_face, flat_face, panel.frame)),
        )
    return Piece(
        label,
        outline.moved(shift),
        [*(cut.moved(shift) for cut in cuts)]
        + [fit(w).moved(shift) for panel, fit in marks for w in panel.slits],
        [fold.moved(shift) for fold in folds],
        [wire_of(shape).moved(place) for shape in engravings or []]
        + [fit(w).moved(shift) for panel, fit in marks for w in panel.engravings],
    )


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
        c.booklet_cover_group_label,
        outline.moved(shift),
        [wire.moved(shift) for wire in (outline.outer_wire(), *outline.inner_wires())],
        [fold.moved(shift) for fold in folds],
        [],
    )


def zigzag(x: float, length: float) -> Wire:
    """Retourne le zigzag, centré sur la verticale `x`, sur la longueur de la platine."""
    margin, step = c.test_piece_margin, c.test_piece_zigzag_step
    amplitude = c.test_piece_zigzag_amplitude
    count = round((length - 2 * margin) / step)
    points = [
        (x + amplitude * (-1) ** i, margin + i * (length - 2 * margin) / count)
        for i in range(count + 1)
    ]
    return Wire.make_polygon([Vector(px, py) for px, py in points], close=False)


def calibration_digits(x: float, length: float) -> list[Wire]:
    """Retourne les chiffres de 0 à 9, de bas en haut, centrés sur la verticale `x`."""
    size, margin = c.card_digit_size, c.test_piece_margin
    pitch = (length - 2 * margin - size) / 9
    return [
        stroke.moved(Location((x, margin + size / 2 + digit * pitch, 0)))
        for digit in range(10)
        for stroke in text_strokes(str(digit), size)
    ]


def calibration_piece() -> Piece:
    """
    Retourne la platine de test des paramètres de découpe.

    Un rectangle aux coins arrondis, plié sur sa longueur, au milieu. Une moitié porte un
    zigzag gravé, l'autre les chiffres de 0 à 9, de la taille de ceux de la jauge.
    """
    width, length = c.test_piece_size
    rect = Face.make_rect(width, length).moved(Location((width / 2, length / 2, 0)))
    outline = rect.fillet_2d(c.fillet, rect.vertices())
    fold = Edge.make_line((width / 2, 0, 0), (width / 2, length, 0))
    engravings = [zigzag(width / 4, length), *calibration_digits(3 * width / 4, length)]
    return Piece(c.test_piece_label, outline, [outline.outer_wire()], [fold], engravings)


def copies(piece: Piece, amount: int) -> list[Piece]:
    """Retourne `amount` exemplaires de la pièce, numérotés s'il y en a plusieurs."""
    if amount == 1:
        return [piece]
    return [replace(piece, label=f"{piece.label} {n}") for n in range(1, amount + 1)]


def calibration_pieces(amount: int | None = None) -> list[Piece]:
    """Retourne `amount` platines de test, sinon `export_test_pieces_amount`."""
    amount = c.export_test_pieces_amount if amount is None else amount
    return copies(calibration_piece(), amount) if amount else []


def flat_pieces(booklets: int | None = None) -> list[Piece]:
    """
    Retourne les patrons du présentoir et des couvertures du livret, en carton.

    Il y a une couverture par exemplaire du livret : `booklets`, sinon
    `export_booklets_amount`.
    """
    amount = c.export_booklets_amount if booklets is None else booklets
    logger.info("Construction de %s", c.base_group_label)
    _, sheet = base_sheet()
    pieces = [
        flat_piece(
            c.base_group_label,
            sheet,
            panels=[
                Panel(lambda f: abs(f.center().Z) < u.TOLERANCE, [], wrap_cuts()),
                Panel(is_foot_inner, foot_strokes(), [], foot_frame()),
            ],
        ),
    ]
    logger.info("Construction de %s", c.booklet_cover_group_label)
    return [*pieces, *(copies(cover_piece(), amount) if amount else [])]


def add_layer(svg: ExportSVG, name: str, line: tuple[float, str, str]) -> None:
    """Ajoute au SVG le calque `name`, de trait (épaisseur, couleur, pointillés)."""
    weight, color, _ = line
    svg.add_layer(name, line_color=color, line_weight=weight, line_type=LineType.CONTINUOUS)


def group_ids(pieces: list[Piece]) -> list[str]:
    """Retourne l'identifiant du groupe de chaque patron : son label, rendu unique."""
    seen: Counter[str] = Counter()
    ids = []
    for piece in pieces:
        seen[piece.label] += 1
        count = seen[piece.label]
        ids.append(piece.label if count == 1 else f"{piece.label} {count}")
    return ids


def finish_svg(
    path: str,
    groups: list[str],
    sheet: tuple[float, float],
    dashes: dict[str, str],
) -> None:
    """
    Regroupe les calques `groupe/type` du SVG `path` par pièce, et lui donne la feuille.

    Le document a la taille de la feuille (longueur, largeur), son coin en bas à gauche en
    (0, 0), comme les placements. `dashes` donne les pointillés de chaque type de calque,
    en `stroke-dasharray` SVG, vide pour un trait continu.
    """
    ET.register_namespace("", SVG_NAMESPACE)
    tree = ET.parse(path)  # noqa: S314
    root = tree.getroot()
    length, width = sheet
    root.set("width", f"{length:g}mm")
    root.set("height", f"{width:g}mm")
    root.set("viewBox", f"0 {-width:g} {length:g} {width:g}")

    # Le groupe qui englobait tout n'existe plus : chaque groupe de pièce, à la racine,
    # reprend sa transformation (axe Y vers le haut) et ses attributs de trait
    container = root[0]
    wrappers = {
        group: ET.Element("g", {"id": group, **container.attrib}) for group in groups
    }
    for layer in list(container):
        group = (layer.get("id") or "").rpartition("/")[0]
        kind = (layer.get("id") or "").rpartition("/")[2]
        if dash := dashes.get(kind):
            layer.set("stroke-dasharray", dash)
        else:
            layer.attrib.pop("stroke-dasharray", None)
        if group in wrappers:
            wrappers[group].append(layer)
    root.remove(container)
    root.extend(wrapper for wrapper in wrappers.values() if len(wrapper))
    ET.indent(tree, "  ")
    tree.write(path, encoding="utf-8", xml_declaration=True)


def export_svg(
    placements: list[Placement],
    path: str,
    sheet: tuple[float, float],
    *,
    mirror: bool = False,
) -> None:
    """
    Écrit le SVG de la feuille `sheet` (longueur, largeur) : un groupe par pièce.

    Le groupe d'une pièce, à la racine du SVG et portant son label, contient ses calques
    Decoupe, Pliage et Gravure, nommés `label/calque`. Leurs pointillés viennent de la
    config. Chaque pli est tracé par une ou deux lignes (`Piece.fold_marks`). Un dernier
    groupe, `Fin`, est la ligne verticale où le rangement s'arrête, à l'écart et dans les
    marges de la config, sauf s'il reste trop peu de feuille.

    Avec `mirror`, toute la feuille est retournée en miroir, d'avant en arrière : le carton
    se pose verso vers le haut, sans que les pièces sortent de la feuille.
    """
    length = sheet[0]
    moved = [p.placed() for p in placements]
    if mirror:
        moved = [piece.mirrored(length) for piece in moved]
    groups = group_ids(moved)
    kinds = (
        ("Decoupe", c.export_cut_line),
        ("Pliage", c.export_fold_line),
        ("Gravure", c.export_engrave_line),
        (END_GROUP, c.export_end_line),
    )
    svg = ExportSVG(unit=Unit.MM, margin=0)
    for group in groups:
        for kind, line in kinds[:-1]:
            add_layer(svg, f"{group}/{kind}", line)
    add_layer(svg, f"{END_GROUP}/{END_GROUP}", c.export_end_line)
    for group, piece in zip(groups, moved, strict=True):
        svg.add_shape(piece.cuts, f"{group}/Decoupe")
        svg.add_shape(piece.fold_marks(), f"{group}/Pliage")
        svg.add_shape(piece.engravings, f"{group}/Gravure")
    if ends := end_line(placements, sheet):
        line = Edge.make_line(*ends)
        if mirror:
            line = line.mirror(Plane.YZ).moved(Location((length, 0, 0)))
        svg.add_shape(line, f"{END_GROUP}/{END_GROUP}")
    svg.write(path)
    finish_svg(path, [*groups, END_GROUP], sheet, {k: line[2] for k, line in kinds})


def paper_piece(outline: Face, label: str, engravings: list[Wire] | None = None) -> Piece:
    """Retourne le patron d'une pièce en papier, découpée suivant son contour."""
    corner = outline.bounding_box().min
    shift = Location((-corner.X, -corner.Y, 0))
    return Piece(
        label,
        outline.moved(shift),
        [wire.moved(shift) for wire in (outline.outer_wire(), *outline.inner_wires())],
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


def dial_pieces() -> list[Piece]:
    """Retourne les patrons des cadrans, avec leur gravure."""
    pieces = []
    for i, (label, _) in enumerate(c.dials):
        logger.info("Construction de %s", label)
        _, sheet = dial_sheet(dial_angle(i))
        pieces.append(flat_piece(label, sheet, engraving_marks(i)))
    return pieces


def paper_pieces(
    proposals: list[str] | None = None,
    cards: list[int] | None = None,
    booklets: int | None = None,
) -> list[Piece]:
    """
    Retourne les patrons des cadrans, libellés, jauges et pages du livret.

    Il y a un libellé par proposition : sans `proposals`, un seul, avec le texte de
    `proposal_text_content`. Sans `cards`, il n'y a qu'une jauge, avec `PARTICIPANTS_AMOUNT`
    participants. Il y a les pages de `booklets` exemplaires du livret, ou de
    `export_booklets_amount`.
    """
    amount = c.export_booklets_amount if booklets is None else booklets
    texts = proposals or [c.proposal_text_content]
    pieces = dial_pieces()
    pieces += [
        paper_piece(
            label_outline(),
            f"{c.proposal_group_label} {text}",
            label_engraving(text),
        )
        for text in texts
    ]
    for count in cards or [sum(c.animated_votes)]:
        # La jauge lit `PARTICIPANTS_AMOUNT` : on le change le temps de la dessiner
        with patch.object(card_module, "PARTICIPANTS_AMOUNT", count):
            engravings = card_ticks() + card_digits()
            piece = paper_piece(card_outline(), f"{c.card_group_label} {count}", engravings)
            pieces.append(piece)

    # Les pages du livret, une par cadran, sont découpées avec leur trou de rivet
    for i, (label, _) in enumerate(c.dials):
        if amount:
            page = flat_face(leaf(0, u.PAPER_THICKNESS, slot=i))
            name = f"{c.booklet_pages_group_label} {label}"
            piece = paper_piece(page, name, smiley_wires(i))
            pieces.extend(copies(piece, amount))
    return pieces


def setup_logging() -> None:
    """Affiche les messages de ce module, mais pas ceux, très bavards, de build123d."""
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    package = logging.getLogger(__package__)
    package.addHandler(handler)
    package.setLevel(logging.INFO)


def parse_size(text: str) -> tuple[float, float] | None:
    """
    Retourne la taille (longueur, largeur) d'un texte comme "1000x700", ou `None` si vide.

    Lève ValueError si le texte n'est pas fait de deux dimensions positives.
    """
    if not text.strip():
        return None
    length, _, width = text.lower().partition("x")
    try:
        size = float(length), float(width)
    except ValueError:
        size = 0, 0
    if not all(side > 0 for side in size):
        msg = f"taille de feuille invalide : {text!r} (attendu : LONGUEURxLARGEUR, en mm)"
        raise ValueError(msg)
    return size


def sheet_path(path: Path, index: int, count: int) -> Path:
    """Retourne le fichier de la feuille `index` (de 0) parmi `count` : `path` si seule."""
    return path if count == 1 else path.with_stem(f"{path.stem}-{index + 1}")


def write_sheets(
    sheets: list[list[Placement]],
    path: Path,
    size: tuple[float, float],
    *,
    mirror: bool = False,
) -> list[Sheet]:
    """Écrit un SVG par feuille, numérotés si plusieurs, et retourne les feuilles."""
    paths = [sheet_path(path, i, len(sheets)) for i in range(len(sheets))]
    for sheet_file, placements in zip(paths, sheets, strict=True):
        logger.info("Écriture de %s", sheet_file)
        export_svg(placements, str(sheet_file), size, mirror=mirror)
    return [
        Sheet(sheet_file.stem, size, placements)
        for sheet_file, placements in zip(paths, sheets, strict=True)
    ]


def export_cardboard(
    path: Path,
    size: tuple[float, float] | None = None,
    booklets: int | None = None,
    test_pieces: int | None = None,
) -> list[Sheet]:
    """
    Range les patrons du présentoir et du livret sur du carton, et les écrit.

    Les platines de test sont sur la première feuille seulement. Les SVG sont en miroir
    si `export_cardboard_mirror`.
    """
    size = size or c.export_cardboard_sheet_size
    sheets = nest(
        flat_pieces(booklets),
        sheet=size,
        first_sheet=calibration_pieces(test_pieces),
    )
    written = write_sheets(sheets, path, size, mirror=c.export_cardboard_mirror)
    for placements in sheets:
        used = used_length(placements)
        area = sum(p.piece.outline.area for p in placements)
        logger.info("%d pièces, longueur utilisée %.0f mm", len(placements), used)
        logger.info(
            "Taux d'utilisation : %.0f %%",
            100 * area / (used * size[1]),
        )
    return written


def export_paper(  # noqa: PLR0913, PLR0917
    path: Path,
    proposals: list[str] | None = None,
    cards: list[int] | None = None,
    size: tuple[float, float] | None = None,
    booklets: int | None = None,
    test_pieces: int | None = None,
) -> list[Sheet]:
    """
    Range les cadrans, libellés, jauges et pages sur des feuilles de papier, et les écrit.

    Les platines de test sont sur la première feuille seulement.
    """
    size = size or c.export_paper_sheet_size
    pieces = paper_pieces(proposals, cards, booklets)
    sheets = nest(pieces, sheet=size, first_sheet=calibration_pieces(test_pieces))
    return write_sheets(sheets, path, size)


def main(argv: list[str] | None = None, prog: str | None = None) -> None:
    """Écrit les SVG du carton et du papier, dans le dossier donné en paramètre."""
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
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
        help="nombres de participants, une jauge chacun, séparés par des virgules ou "
        'en plage avec un tiret, comme "5,10-12,25" '
        "(remplace `PARTICIPANTS_AMOUNT`)",
    )
    parser.add_argument(
        "--booklets",
        type=int,
        default=None,
        metavar="N",
        help="nombre d'exemplaires du livret : N couvertures en carton et N jeux de pages "
        "en papier, 0 pour aucun (remplace `export_booklets_amount`)",
    )
    parser.add_argument(
        "--test-pieces",
        type=int,
        default=None,
        metavar="N",
        help="nombre de platines de test des paramètres de découpe, sur la première "
        "feuille de carton et de papier, 0 pour aucune "
        "(remplace `export_test_pieces_amount`)",
    )
    for name, key in (("cardboard", "carton"), ("paper", "papier")):
        parser.add_argument(
            f"--{name}-size",
            default="",
            metavar="LxL",
            help=f"longueur et largeur des feuilles de {key} en mm, comme 1000x700 "
            f"(remplace `export_{name}_sheet_size`)",
        )
    parser.add_argument(
        "--no-pdf",
        dest="pdf",
        action="store_false",
        help=f"ne pas écrire le PDF qui regroupe toutes les feuilles, {PDF_FILE}",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--cardboard", action="store_true", help="n'exporter que le carton")
    group.add_argument("--paper", action="store_true", help="n'exporter que le papier")
    args = parser.parse_args(argv)
    try:
        cards = parse_participants(args.cards)
        cardboard_size = parse_size(args.cardboard_size)
        paper_size = parse_size(args.paper_size)
    except ValueError as error:
        parser.error(str(error))
    if args.booklets is not None and args.booklets < 0:
        parser.error("--booklets : le nombre d'exemplaires ne peut pas être négatif")
    if args.test_pieces is not None and args.test_pieces < 0:
        parser.error("--test-pieces : le nombre d'exemplaires ne peut pas être négatif")

    setup_logging()
    args.folder.mkdir(parents=True, exist_ok=True)
    sheets: list[Sheet] = []
    if not args.paper:
        sheets += export_cardboard(
            args.folder / CARDBOARD_FILE,
            cardboard_size,
            args.booklets,
            args.test_pieces,
        )
    if not args.cardboard:
        proposals = parse_proposals(args.proposals)
        sheets += export_paper(
            args.folder / PAPER_FILE,
            proposals,
            cards,
            paper_size,
            args.booklets,
            args.test_pieces,
        )
    if args.pdf:
        write_pdf(sheets, args.folder / PDF_FILE)


if __name__ == "__main__":
    main()
