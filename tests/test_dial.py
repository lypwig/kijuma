"""Vérifie que le développé des cadrans ne se superpose pas."""

from itertools import pairwise
from math import atan2, degrees, hypot

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.dial import (
    dial,
    dial_sheet,
    pawl_angles,
    pawl_hinge,
    pawl_pocket,
    pawl_span,
    pawl_teeth,
    pawl_teeth_points,
)

AREA_TOLERANCE = 1e-3  # mm²
TOLERANCE = 0.01  # mm


def flat_pattern(index: int) -> tuple[Face, list[Face], Sketch, Vector]:
    """Retourne la plaque, le cliquet déplié, son empreinte et l'origine du cadran."""
    extra = (len(c.dials) - 1 - index) * c.cardboard_thickness
    _, sheet = dial_sheet(index * c.dial_tab_step, index * c.dial_slot_step, extra)
    flat, _ = unfold(sheet.sheet_local, sheet_parameters=sheet.sheet_parameters)
    plate, *pawl = sorted(flat.faces(), key=lambda f: -f.area)

    # Le dépliage est translaté : on retrouve l'origine du cadran grâce au trou du rivet
    rivet = next(
        e
        for e in plate.edges()
        if e.geom_type == GeomType.CIRCLE
        and abs(e.radius - c.rivet_diam / 2) < AREA_TOLERANCE
        and e.length > c.rivet_diam
    )
    pawl_start, slot_length = pawl_angles(index * c.dial_slot_step)
    pocket = pawl_pocket(pawl_start, slot_length, c.dial_pawl_depth + extra)
    return plate, pawl, pocket, rivet.arc_center


@pytest.mark.parametrize("index", range(len(c.dials)))
def test_pawl_does_not_overlap_plate(index: int) -> None:
    """Le cliquet déplié retombe dans le vide du disque, pas sur de la matière."""
    plate, pawl, pocket, origin = flat_pattern(index)
    footprint = pocket.face().moved(Location(origin))
    kept = [f & footprint for f in pawl]  # le bout est ensuite taillé selon le secteur
    overlap = sum((plate & f).area for f in kept)
    assert overlap < AREA_TOLERANCE, f"{overlap:.4f} mm² de développé superposé"


@pytest.mark.parametrize("index", range(len(c.dials)))
def test_pocket_is_covered_by_pawl(index: int) -> None:
    """Le vide taillé dans le disque n'est pas plus grand que le cliquet déplié."""
    _, pawl, pocket, origin = flat_pattern(index)
    footprint = pocket.face().moved(Location(origin))
    covered = sum((footprint & f).area for f in pawl)
    # Seules les dents, taillées dans le bout du cliquet, ne recouvrent pas le vide
    extra = (len(c.dials) - 1 - index) * c.cardboard_thickness
    start, end = pawl_angles(index * c.dial_slot_step)
    teeth = pawl_teeth(start, end, c.dial_pawl_depth + extra)
    teeth_area = teeth.area if teeth is not None else 0
    assert footprint.area - covered < teeth_area + AREA_TOLERANCE


@pytest.mark.parametrize("index", range(len(c.dials)))
def test_pawl_tip_has_teeth(index: int) -> None:
    """Le bout rabattu du cliquet de chaque cadran est denté de bord à bord."""
    extra = (len(c.dials) - 1 - index) * c.cardboard_thickness
    start, end = pawl_angles(index * c.dial_slot_step)
    depth = c.dial_pawl_depth + extra
    points = pawl_teeth_points(start, end, depth)
    part = dial(index * c.dial_tab_step, index * c.dial_slot_step, extra)
    # Le bout rabattu est la face la plus avancée : la tôle y est à `depth + 2 e + r`
    tip_y = -(depth + 2 * c.cardboard_thickness + c.bend_radius)
    tip_lengths = sorted(
        e.length
        for e in part.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(tip_y, abs=TOLERANCE) == e.center().Y
    )
    assert points
    # Les côtés de dent sont les segments en pente du zigzag, hors les deux fonds prolongés
    sides = [hypot(b[0] - a[0], b[1] - a[1]) for a, b in pairwise(points[1:-1])]
    assert len(sides) == len(points) - 3
    for side in sides:
        match = min(tip_lengths, key=lambda length: abs(length - side))
        assert pytest.approx(side, abs=TOLERANCE) == match
        tip_lengths.remove(match)


@pytest.mark.parametrize("index", range(len(c.dials)))
def test_pawl_teeth_fit_into_the_cover_disc_teeth(index: int) -> None:
    """Les sommets des dents du bout sont entre deux crans du disque, les creux dessus."""
    extra = (len(c.dials) - 1 - index) * c.cardboard_thickness
    start, end = pawl_angles(index * c.dial_slot_step)
    depth = c.dial_pawl_depth + extra
    mid, _, hinge = pawl_hinge(start, end)
    _, reach = pawl_span(depth)
    radius = hinge - reach
    points = pawl_teeth_points(start, end, depth)
    peaks = [x for x, y in points if y == 0]
    valleys = [x for x, y in points[1:-1] if y > 0]
    assert peaks
    # Un point (abscisse, profondeur) est à l'angle de la direction médiane, plus celui
    # de son abscisse vue du centre, à la distance du sommet ou du creux
    for x in peaks:
        notch = degrees(mid + atan2(x, radius)) / u.notch_step
        assert notch % 1 == pytest.approx(0.5, abs=1e-6)
    for x in valleys:
        notch = degrees(mid + atan2(x, radius + c.teeth_depth)) / u.notch_step
        assert notch == pytest.approx(round(notch), abs=1e-6)
