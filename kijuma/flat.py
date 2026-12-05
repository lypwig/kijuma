"""Dépliage des pièces en patrons à plat : découpes, plis et placement de la tôle."""

import logging
from collections.abc import Callable, Sequence
from math import atan2, cos, degrees, hypot, pi, sin
from typing import NamedTuple, cast

from build123d import *
from build123d.sheet_utils import FaceMap, UnfoldedFace
from build123d.topology import Shape

from . import config as c
from .nest import (
    Piece,
)

logger = logging.getLogger(__name__)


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
