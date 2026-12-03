"""Vérifie que le développé des cadrans ne se superpose pas."""

from math import hypot, radians, sqrt

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.dial import dial, dial_args, dial_sheet, slot_angles, slot_window

TOLERANCE = 0.01  # mm


def test_dial_args_follow_the_rank() -> None:
    """Chaque cadran décale son onglet et sa fente d'un pas."""
    last = len(c.dials) - 1
    assert dial_args(0) == (0, 0)
    tab, slot = dial_args(last)
    assert tab == pytest.approx(last * c.dial_tab_step)
    assert slot == pytest.approx(last * c.dial_slot_step)


@pytest.mark.parametrize("index", range(len(c.dials)))
def test_dial_is_flat(index: int) -> None:
    """Le cadran est une plaque plane, d'un seul tenant : ni pli ni languette."""
    part = dial(*dial_args(index))
    box = part.bounding_box()
    assert pytest.approx(c.cardboard_thickness, abs=TOLERANCE) == box.size.Y
    _, sheet = dial_sheet(*dial_args(index))
    flat, faces = unfold(sheet.sheet_local, sheet_parameters=sheet.sheet_parameters)
    assert len(flat.faces()) == 1
    assert not any(f.is_bend for f in faces.values())


@pytest.mark.parametrize("index", range(len(c.dials)))
def test_slot_window_is_a_sector_at_the_end_of_the_slot(index: int) -> None:
    """Le bout de la fente est un secteur d'un pas, entre les rayons de la fente."""
    start, end = slot_angles(index * c.dial_slot_step)
    assert start == pytest.approx(180 + index * c.dial_slot_step)
    assert end - start == pytest.approx(c.dial_slot_step)
    window = slot_window(start, end).face()
    outer, inner = u.slot_radii
    angle = radians(c.dial_slot_step)
    assert window.area == pytest.approx(angle * (outer**2 - inner**2) / 2, abs=TOLERANCE)
    # Il est limité par deux arcs, aux rayons de la fente, et deux côtés radiaux
    radii = sorted(e.radius for e in window.edges() if e.geom_type == GeomType.CIRCLE)
    assert radii == pytest.approx([inner, outer])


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
def test_corner_left_of_the_disc_is_sharp(index: int) -> None:
    """Le coin à gauche du disque, où le bord plat le rejoint, n'est pas arrondi."""
    part = dial(*dial_args(index))
    corner = Vector(-u.disc_radius, 0, 0)
    near = [v for v in part.vertices() if hypot(v.X - corner.X, v.Z) < TOLERANCE]
    assert near
