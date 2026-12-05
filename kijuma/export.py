"""Exporte en SVG les patrons à plat de toutes les pièces, rangés sur une feuille."""

import logging
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import replace
from math import atan2, cos, degrees, hypot, pi, sin
from pathlib import Path
from typing import NamedTuple, cast
from xml.etree import ElementTree as ET

from build123d import *
from build123d.sheet_utils import FaceMap, UnfoldedFace
from build123d.topology import Shape

from . import config as c
from . import utils as u
from .base import (
    back_arc,
    back_panel_z,
    base_sheet,
    foot_frame,
    foot_strokes,
    is_foot_inner,
    wrap_cuts,
)
from .booklet import bend_length, flat_cover, flat_face, leaf, smiley_wires, spine_width
from .card import (
    card_counts,
    card_digits,
    card_outline,
    card_ticks,
    participants,
)
from .dial import dial_angle, dial_sheet, engraving_marks
from .label import label_engraving, label_outline, proposal_texts
from .nest import (
    Piece,
    Placement,
    Sheet,
    end_line,
    line_style,
    nest,
    sheet_size,
    used_length,
)
from .pdf import write_pdf
from .smiley import mood, smiley_lines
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
        if any(
            abs(w.length - pi * c.construction.rivets.diam) < TOLERANCE
            for w in f.inner_wires()
        )
    )
    hole_wire = next(
        w
        for w in flat_face.inner_wires()
        if abs(w.length - pi * c.construction.rivets.diam) < TOLERANCE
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
    middle = Vector(sheet_face.center())
    local = cast("Vector", frame.to_local_coords(middle)) if frame else middle
    center = local.X, local.Y
    if frame:
        source = [
            (p.X, p.Y)
            for p in (
                cast("Vector", frame.to_local_coords(v.center()))
                for v in sheet_face.vertices()
            )
        ]
    else:
        source = [(v.X, v.Y) for v in sheet_face.vertices()]
    target = [(v.X, v.Y) for v in flat_face.vertices()]
    flat_middle = Vector(flat_face.center())
    mid_target = flat_middle.X, flat_middle.Y
    best: tuple[float, int, float, tuple[float, float]] | None = None
    for flip in (1,) if frame else (1, -1):
        points = [(x, flip * y) for x, y in source]
        mid = (center[0], flip * center[1])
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
    bends = [f for f in faces.values() if f.is_bend and f.bend_line]
    # Un pli qui relève la feuille vers le dessus du patron est un pli montagne
    folds = [f.bend_line for f in bends if not f.up and f.bend_line]
    mountains = [f.bend_line for f in bends if f.up and f.bend_line]
    cuts = cut_lines(flat, fold_joints(flat, [*folds, *mountains]))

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
        mountain_folds=[fold.moved(shift) for fold in mountains],
    )


def flipped(piece: Piece, text: int = 0) -> Piece:
    """
    Retourne le patron en miroir, de gauche à droite : la tôle se plie dans l'autre sens.

    Les `text` premières gravures sont du texte : il garde son sens de lecture, gravé de la
    face qu'on voit alors, et seul son emplacement suit le patron. Les autres sont des
    traits, retournés avec lui.
    """
    width = piece.outline.bounding_box().size.X
    axis = Plane.YZ.offset(width / 2)
    outline = piece.outline.mirror(axis)
    # Le miroir retourne la face : on la remet à l'endroit
    outline = outline if outline.normal_at().Z > 0 else -outline
    words, lines = piece.engravings[:text], piece.engravings[text:]
    marks = Compound(words).bounding_box() if words else None
    # Le bloc de texte n'est pas retourné, il est seulement placé à l'opposé
    carry = Location((width - 2 * marks.center().X, 0, 0)) if marks else Location()
    return Piece(
        piece.label,
        outline,
        [wire.mirror(axis) for wire in piece.cuts],
        [fold.mirror(axis) for fold in piece.folds],
        [mark.moved(carry) for mark in words] + [line.mirror(axis) for line in lines],
        mountain_folds=[fold.mirror(axis) for fold in piece.mountain_folds],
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
        c.booklet.cover.group_label,
        outline.moved(shift),
        [wire.moved(shift) for wire in (outline.outer_wire(), *outline.inner_wires())],
        [],
        [],
        mountain_folds=[fold.moved(shift) for fold in folds],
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
    count = len(c.merit_profile.dials.labels)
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
    """Retourne `amount` profils de mérite, sinon `export.pieces_amount.merit_profiles`."""
    return c.export.pieces_amount.merit_profiles if amount is None else amount


def calibration_pieces(amount: int | None = None) -> list[Piece]:
    """Retourne `amount` platines de test, sinon `export.pieces_amount.test_boards`."""
    amount = c.export.pieces_amount.test_boards if amount is None else amount
    return copies(calibration_piece(), amount) if amount else []


def flat_pieces(booklets: int | None = None, profiles: int | None = None) -> list[Piece]:
    """
    Retourne les patrons du présentoir et des couvertures du livret, en carton.

    Il y a une couverture par exemplaire du livret : `booklets`, sinon
    `export.pieces_amount.booklets`. Il y a un présentoir par profil de mérite : `profiles`,
    sinon `export.pieces_amount.merit_profiles`.
    """
    amount = c.export.pieces_amount.booklets if booklets is None else booklets
    logger.info("Construction de %s", c.merit_profile.display_stand.group_label)
    _, sheet = base_sheet()
    back_z = back_panel_z(sheet)

    def back_face(face: Face) -> bool:
        return abs(face.center().Z - back_z) < u.TOLERANCE

    stand = flipped(
        flat_piece(
            c.merit_profile.display_stand.group_label,
            sheet,
            panels=[
                Panel(lambda f: abs(f.center().Z) < u.TOLERANCE, [], wrap_cuts()),
                Panel(is_foot_inner, foot_strokes(), [], foot_frame()),
                Panel(back_face, [back_arc()], []),
            ],
        ),
        text=len(foot_strokes()),
    )
    pieces = repeated(stand, merit_profiles_amount(profiles))
    logger.info("Construction de %s", c.booklet.cover.group_label)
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
    Decoupe, Vallee, Montagne et Gravure, nommés `label/calque`. Leurs pointillés viennent
    de la config. Chaque pli est tracé par une ou deux lignes (`Piece.valley_marks`). Un
    dernier groupe, `Fin`, est la ligne verticale où le rangement s'arrête, à l'écart et
    dans les marges de la config, sauf s'il reste trop peu de feuille.

    Avec `mirror`, toute la feuille est retournée en miroir, d'avant en arrière : le carton
    se pose verso vers le haut, sans que les pièces sortent de la feuille.
    """
    length = sheet[0]
    moved = [p.placed() for p in placements]
    if mirror:
        moved = [piece.mirrored(length) for piece in moved]
    groups = group_ids(moved)
    kinds = (
        ("Decoupe", line_style("cut")),
        ("Vallee", line_style("valley")),
        ("Montagne", line_style("mountain")),
        ("Gravure", line_style("engrave")),
        (END_GROUP, line_style("end")),
    )
    svg = ExportSVG(unit=Unit.MM, margin=0)
    for group in groups:
        for kind, line in kinds[:-1]:
            add_layer(svg, f"{group}/{kind}", line)
    add_layer(svg, f"{END_GROUP}/{END_GROUP}", line_style("end"))
    for group, piece in zip(groups, moved, strict=True):
        svg.add_shape(piece.cuts, f"{group}/Decoupe")
        svg.add_shape(piece.valley_marks(), f"{group}/Vallee")
        svg.add_shape(piece.mountain_marks(), f"{group}/Montagne")
        svg.add_shape(piece.engravings, f"{group}/Gravure")
    if ends := end_line(placements, sheet):
        line = Edge.make_line(*ends)
        if mirror:
            line = line.mirror(Plane.YZ).moved(Location((length, 0, 0)))
        svg.add_shape(line, f"{END_GROUP}/{END_GROUP}")
    svg.write(path)
    finish_svg(path, [*groups, END_GROUP], sheet, {k: line[2] for k, line in kinds})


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
    for i, label in enumerate(c.merit_profile.dials.labels):
        logger.info("Construction de %s", label)
        _, sheet = dial_sheet(dial_angle(i))
        piece = replace(flat_piece(label, sheet, engraving_marks(i)), color=label)
        pieces.extend(repeated(piece, amount) if amount else [])
    return pieces


def paper_pieces(
    proposals: list[str] | None = None,
    cards: list[int] | None = None,
    booklets: int | None = None,
    profiles: int | None = None,
) -> list[Piece]:
    """
    Retourne les patrons des cadrans, libellés, jauges et pages du livret.

    Il y a les cadrans de `profiles` profils de mérite, ou de
    `export.pieces_amount.merit_profiles`.

    Il y a un libellé par proposition : sans `proposals`, ceux de
    `viewer.ballot.propositions`. Sans `cards`, il n'y a qu'une jauge, avec
    `PARTICIPANTS_AMOUNT` participants. Il y a les pages de `booklets` exemplaires du
    livret, ou de `export.pieces_amount.booklets`.
    """
    amount = c.export.pieces_amount.booklets if booklets is None else booklets
    texts = proposals or proposal_texts()
    pieces = dial_pieces(profiles)
    pieces += [
        paper_piece(
            label_outline(),
            f"{c.accessories.proposal_sheets.group_label} {text}",
            label_engraving(text),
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
    for i, label in enumerate(c.merit_profile.dials.labels):
        if amount:
            page = flat_face(leaf(0, u.PAPER_THICKNESS, slot=i))
            name = f"{c.booklet.pages.group_label} {label}"
            piece = replace(paper_piece(page, name, smiley_wires(i)), color=label)
            pieces.extend(copies(piece, amount))
    return pieces


def setup_logging() -> None:
    """Affiche les messages de ce module, mais pas ceux, très bavards, de build123d."""
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    package = logging.getLogger(__package__)
    package.addHandler(handler)
    package.setLevel(logging.INFO)


def sheet_path(path: Path, index: int, count: int) -> Path:
    """Retourne le fichier de la feuille `index` (de 0) parmi `count` : `path` si seule."""
    return path if count == 1 else path.with_stem(f"{path.stem}-{index + 1}")


def write_sheets(  # noqa: PLR0913
    sheets: list[list[Placement]],
    path: Path,
    size: tuple[float, float],
    *,
    mirror: bool = False,
    color: str = "",
    paths: list[Path] | None = None,
) -> list[Sheet]:
    """
    Écrit un SVG par feuille, numérotés si plusieurs, et retourne les feuilles.

    `color` est celle de la matière des feuilles, que le PDF prend pour fond. Les
    fichiers sont `paths` s'ils sont donnés, sinon ceux de `path` numérotés.
    """
    paths = paths or [sheet_path(path, i, len(sheets)) for i in range(len(sheets))]
    for sheet_file, placements in zip(paths, sheets, strict=True):
        logger.info("Écriture de %s", sheet_file)
        export_svg(placements, str(sheet_file), size, mirror=mirror)
    return [
        Sheet(sheet_file.stem, size, placements, color)
        for sheet_file, placements in zip(paths, sheets, strict=True)
    ]


def verso_placements(placements: list[Placement], length: float) -> list[Placement]:
    """
    Retourne les gravures du verso des patrons rangés, sans découpe, et en miroir.

    La feuille de `length` est retournée autour de son axe vertical pour graver l'autre
    face : chaque gravure est symétrique de sa place au recto, mais reste lisible.
    """
    versos = []
    for placement in placements:
        placed = placement.placed()
        if placed.back:
            piece = Piece(placed.label, placed.outline, [], [], placed.back)
            versos.append(Placement(piece.mirrored(length), (0, 0)))
    return versos


def write_double_sided(
    sheets: list[list[Placement]],
    path: Path,
    size: tuple[float, float],
    color: str,
) -> list[Sheet]:
    """
    Écrit les feuilles `-recto` avec leur découpe, puis les feuilles `-verso`.

    Une feuille `-verso` n'a que les gravures de l'autre face des pièces de la feuille
    `-recto` de même numéro, en miroir et sans découpe : elle ne manque que si la feuille
    n'a aucune pièce à 2 faces.
    """
    recto, verso = (path.with_stem(f"{path.stem}-{side}") for side in ("recto", "verso"))
    written = write_sheets(sheets, recto, size, color=color)
    backs = [(i, verso_placements(s, size[0])) for i, s in enumerate(sheets)]
    backs = [(i, placements) for i, placements in backs if placements]
    paths = [sheet_path(verso, i, len(sheets)) for i, _ in backs]
    return written + write_sheets(
        [placements for _, placements in backs],
        verso,
        size,
        color=color,
        paths=paths,
    )


def export_cardboard(
    path: Path,
    size: tuple[float, float] | None = None,
    booklets: int | None = None,
    test_pieces: int | None = None,
) -> list[Sheet]:
    """
    Range les patrons du présentoir et du livret sur du carton, et les écrit.

    Les platines de test sont sur la première feuille seulement. Les SVG sont en miroir
    si `export.cardboard_sheet.mirror`.
    """
    size = size or sheet_size("cardboard")
    sheets = nest(
        flat_pieces(booklets),
        sheet=size,
        first_sheet=calibration_pieces(test_pieces),
    )
    written = write_sheets(
        sheets,
        path,
        size,
        mirror=c.export.cardboard_sheet.mirror,
        color=c.materials.cardboard.color,
    )
    for placements in sheets:
        used = used_length(placements)
        area = sum(p.piece.outline.area for p in placements)
        logger.info("%d pièces, longueur utilisée %.0f mm", len(placements), used)
        logger.info(
            "Taux d'utilisation : %.0f %%",
            100 * area / (used * size[1]),
        )
    return written


def color_size(rank: int) -> tuple[float, float]:
    """Retourne la largeur et la hauteur de la feuille de la couleur de rang `rank`."""
    sheet = c.export.color_sheets.sizes[rank]
    return sheet["width"], sheet["height"]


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

    Les platines de test sont sur la première feuille seulement. Avec
    `export.paper_sheet.by_color`, chaque couleur de cadran a ses feuilles, avec les pages
    du livret de cette couleur, dans un fichier à son nom, de la taille de
    `export.color_sheets.sizes` : les autres pièces sont à part, sur `export.paper_sheet`.

    Avec `export.paper_sheet.double_sided`, les jauges sont 2 par papier. Les feuilles de ce
    papier sont `-recto`, avec la gravure du recto et les découpes, et `-verso`, avec la
    seule gravure du verso, en miroir : on la grave après avoir retourné la feuille.
    """
    given = size is not None
    size = size or sheet_size("paper")
    pieces = paper_pieces(proposals, cards, booklets)
    tests = calibration_pieces(test_pieces)
    write = write_double_sided if c.export.paper_sheet.double_sided else write_sheets
    if not c.export.paper_sheet.by_color:
        sheets = nest(pieces, sheet=size, first_sheet=tests)
        return write(sheets, path, size, color=c.materials.paper.color)
    written: list[Sheet] = []
    names = [*c.merit_profile.dials.labels, ""]
    for rank, name in enumerate(names):
        group = [p for p in pieces if p.color == name]
        if group:
            stem = f"{path.stem}-{name.lower().replace(' ', '-')}" if name else path.stem
            # Les platines de test sont sur la première feuille, la 1ère couleur
            fit = size
            if name and not given:
                fit = color_size(rank)
            sheets = nest(group, sheet=fit, first_sheet=tests if not written else ())
            # La feuille d'une couleur est de cette couleur, les autres de papier
            color = c.merit_profile.dials.colors[rank] if name else c.materials.paper.color
            # Les pièces à 2 faces sont celles du papier, sans couleur
            write_group = write if not name else write_sheets
            written += write_group(sheets, path.with_stem(stem), fit, color=color)
    return written


def check_config() -> set[str]:
    """
    Vérifie la config et retourne ce qui est exporté : `cardboard`, `paper` et `pdf`.

    Lève ValueError s'il n'y a ni carton ni papier exporté, s'il n'y a pas une taille de
    feuille de couleur par couleur, ou si un nombre d'exemplaires est négatif.
    """
    exported = {
        sheet
        for sheet, chosen in (
            ("cardboard", c.export.cardboard_sheet.enable),
            ("paper", c.export.paper_sheet.enable),
            ("pdf", c.export.pdf.enable),
        )
        if chosen
    }
    if not exported & {"cardboard", "paper"}:
        msg = (
            "il faut exporter au moins le carton (export.cardboard_sheet.enable) "
            "ou le papier (export.paper_sheet.enable)"
        )
        raise ValueError(msg)
    if len(c.export.color_sheets.sizes) != len(c.merit_profile.dials.labels):
        msg = (
            "export.color_sheets.sizes doit avoir une taille par couleur "
            "(merit_profile.dials.labels)"
        )
        raise ValueError(msg)
    for name, amount in vars(c.export.pieces_amount).items():
        if amount < 0:
            msg = f"export.pieces_amount.{name} ne peut pas être négatif"
            raise ValueError(msg)
    return exported


def export(folder: Path) -> None:
    """Écrit dans `folder` ce que dit la config : SVG du carton et du papier, PDF."""
    exported = check_config()
    setup_logging()
    folder.mkdir(parents=True, exist_ok=True)
    sheets: list[Sheet] = []
    if "cardboard" in exported:
        sheets += export_cardboard(folder / CARDBOARD_FILE)
    if "paper" in exported:
        sheets += export_paper(folder / PAPER_FILE)
    if "pdf" in exported:
        write_pdf(sheets, folder / PDF_FILE)
