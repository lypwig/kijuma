"""Vérifie que le développé des cadrans ne se superpose pas."""

from itertools import pairwise
from math import atan2, degrees, hypot, sqrt

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.dial import (
    cover_disc_diam,
    dial,
    dial_args,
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


def test_dial_args_follow_the_rank() -> None:
    """Chaque cadran décale son onglet et sa fente d'un pas, et son cliquet d'un carton."""
    last = len(c.dials) - 1
    assert dial_args(0) == (0, 0, last * c.cardboard_thickness)
    tab, slot, pawl = dial_args(last)
    assert tab == pytest.approx(last * c.dial_tab_step)
    assert slot == pytest.approx(last * c.dial_slot_step)
    # Le cadran de devant n'a personne devant lui : son cliquet n'est pas allongé
    assert pawl == 0


def pawl_of(index: int) -> tuple[float, float, float]:
    """Retourne le début et la fin de la fenêtre du cliquet du cadran, et sa profondeur."""
    _, slot_extra, pawl_extra = dial_args(index)
    start, end = pawl_angles(slot_extra)
    return start, end, c.dial_pawl_depth + pawl_extra


def flat_pattern(index: int) -> tuple[Face, list[Face], Sketch, Vector]:
    """Retourne la plaque, le cliquet déplié, son empreinte et l'origine du cadran."""
    _, sheet = dial_sheet(*dial_args(index))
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
    pocket = pawl_pocket(*pawl_of(index))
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
    teeth = pawl_teeth(*pawl_of(index))
    teeth_area = teeth.area if teeth is not None else 0
    assert footprint.area - covered < teeth_area + AREA_TOLERANCE


@pytest.mark.parametrize("index", range(len(c.dials)))
def test_pawl_tip_has_teeth(index: int) -> None:
    """Le bout rabattu du cliquet de chaque cadran est denté de bord à bord."""
    start, end, depth = pawl_of(index)
    points = pawl_teeth_points(start, end, depth)
    part = dial(*dial_args(index))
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
    start, end, depth = pawl_of(index)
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


def test_dial_corner_right_of_the_disc_is_rounded() -> None:
    """Le coin à droite du disque, entre son arc et le bord plat, est arrondi."""
    # Le centre est à `c.fillet` au-dessus du bord plat et à `rayon + c.fillet` du rivet
    inner = u.slot_radii[1]
    expected = sqrt((inner + c.fillet) ** 2 - c.fillet**2), c.fillet
    arcs = [
        e
        for e in dial(0).edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(c.fillet, abs=TOLERANCE) == e.radius
        and pytest.approx(expected, abs=TOLERANCE) == (e.arc_center.X, e.arc_center.Z)
    ]
    assert arcs


def front_arcs(index: int, radius: float) -> list[Edge]:
    """Retourne les arcs de la face arrière du cadran n° `index`, du rayon `radius`."""
    part = dial(*dial_args(index))
    return [
        e
        for e in part.edges()
        if e.geom_type == GeomType.CIRCLE
        and abs(e.center().Y) < TOLERANCE
        and pytest.approx(radius, abs=TOLERANCE) == e.radius
    ]


def test_outer_corners_of_the_flat_edge_are_rounded() -> None:
    """Les coins du bord plat, au départ de l'onglet et au bout de l'arc, sont arrondis."""
    radius = c.fillet
    index = len(c.dials) // 2
    inner = u.tab_base_radius
    # Le centre d'un arrondi est à `radius` sous le bord plat, à `rayon - radius` du rivet
    left = -sqrt((inner - radius) ** 2 - radius**2), -radius
    right = sqrt((u.dial_radius - radius) ** 2 - radius**2), -radius
    centers = [(e.arc_center.X, e.arc_center.Z) for e in front_arcs(index, radius)]
    for expected in (left, right):
        assert any(center == pytest.approx(expected, abs=TOLERANCE) for center in centers)


def test_stop_is_clear_of_the_rounded_outer_corner() -> None:
    """La butée finit avant le début de l'arrondi du bout de l'arc extérieur."""
    start = sqrt((u.dial_radius - c.fillet) ** 2 - c.fillet**2)
    reach = u.dial_radius - c.dial_stop_loc + c.dial_stop_size[0] / 2
    assert reach <= start


@pytest.mark.parametrize("index", range(len(c.dials)))
def test_corner_next_to_the_pawl_is_rounded(index: int) -> None:
    """Le coin entre la fente et l'empreinte du cliquet est arrondi, de `light_fillet`."""
    start, _ = pawl_angles(index * c.dial_slot_step)
    arcs = []
    for e in front_arcs(index, c.light_fillet):
        center = e.arc_center
        angle = degrees(atan2(center.Z, center.X)) % 360
        # L'arrondi est à quelques crans du bord, d'autant plus que le disque est petit
        if (
            0 < start - angle < 2 * u.notch_step
            and hypot(center.X, center.Z) < u.slot_radii[1]
        ):
            arcs.append(e)
    assert len(arcs) == 1


@pytest.mark.parametrize("index", range(len(c.dials)))
def test_corner_left_of_the_disc_is_sharp(index: int) -> None:
    """Le coin à gauche du disque, où le bord plat le rejoint, n'est pas arrondi."""
    part = dial(*dial_args(index))
    corner = Vector(-u.disc_radius, 0, 0)
    near = [v for v in part.vertices() if hypot(v.X - corner.X, v.Z) < TOLERANCE]
    assert near


def test_cover_disc_teeth_fit_the_pawl_teeth() -> None:
    """Le disque denté du battant a pour rayon celui du bout des cliquets, plus une dent."""
    start, end = pawl_angles(0)
    _, _, hinge = pawl_hinge(start, end)
    _, reach = pawl_span(c.dial_pawl_depth)
    tip = hinge - reach  # les sommets des dents du cliquet, au plus près du rivet
    assert cover_disc_diam() / 2 == pytest.approx(tip + c.teeth_depth)
    # Les creux du disque reçoivent les sommets du cliquet, et inversement
    assert cover_disc_diam() / 2 - c.teeth_depth == pytest.approx(tip)
    # Le calcul est de l'ordre de la valeur réglée à la main avant lui, 71 mm
    assert cover_disc_diam() == pytest.approx(71, abs=0.1)
