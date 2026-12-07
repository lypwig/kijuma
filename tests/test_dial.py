"""Vérifie que le développé des cadrans ne se superpose pas."""

from math import cos, pi, radians, sin, sqrt

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.dial import dial, dial_angle, dial_sheet

from .helpers import TOLERANCE


def test_dial_angle_follows_the_rank() -> None:
    """Chaque cadran décale son onglet d'un pas."""
    assert dial_angle(0) == 0
    last = len(c.materials.colored_paper.mentions) - 1
    assert dial_angle(last) == pytest.approx(last * u.tab_step_angle)


@pytest.mark.parametrize("index", range(len(c.materials.colored_paper.mentions)))
def test_dial_is_flat(index: int) -> None:
    """Le cadran est une plaque plane, d'un seul tenant : ni pli ni languette."""
    part = dial(dial_angle(index))
    box = part.bounding_box()
    assert pytest.approx(u.dial_thickness, abs=TOLERANCE) == box.size.Y
    _, sheet = dial_sheet(dial_angle(index))
    flat, faces = unfold(sheet.sheet_local, sheet_parameters=sheet.sheet_parameters)
    assert len(flat.faces()) == 1
    assert not any(f.is_bend for f in faces.values())


@pytest.mark.parametrize("index", range(len(c.materials.colored_paper.mentions)))
def test_dial_has_only_the_rivet_hole_and_the_window(index: int) -> None:
    """Le cadran n'a ni fente, ni encoche : seulement le trou du rivet et la fenêtre."""
    _, sheet = dial_sheet(dial_angle(index))
    flat, _ = unfold(sheet.sheet_local, sheet_parameters=sheet.sheet_parameters)
    (face,) = flat.faces()
    holes = face.inner_wires()
    assert len(holes) == 2
    assert any(
        h.length == pytest.approx(pi * c.materials.rivets.diam, abs=TOLERANCE)
        for h in holes
    )
    # Le bord plat est droit, d'un bout à l'autre du disque et de l'arc extérieur, moins
    # les deux arrondis de ses coins
    straight = [e for e in face.outer_wire().edges() if e.geom_type == GeomType.LINE]
    reach = u.dial_radius - u.disc_radius - 2 * c.construction.fillet.large
    assert any(e.length > reach - TOLERANCE for e in straight)


def has_arc_at(index: int, center: tuple[float, float]) -> bool:
    """Retourne si le cadran n° `index` a un arrondi fin centré en `center`."""
    return any(
        e.geom_type == GeomType.CIRCLE
        and pytest.approx(c.construction.fillet.light, abs=TOLERANCE) == e.radius
        and pytest.approx(center, abs=TOLERANCE) == (e.arc_center.X, e.arc_center.Z)
        for e in dial(dial_angle(index)).edges()
    )


def disc_fillet_center() -> tuple[float, float]:
    """Retourne le centre de l'arrondi du coin droit du disque, sur son bord plat."""
    # Il est à `fillet.light` au-dessus du bord plat et à `rayon + fillet.light` du rivet
    small = c.construction.fillet.light
    return sqrt((u.disc_radius + small) ** 2 - small**2), small


@pytest.mark.parametrize("index", range(len(c.materials.colored_paper.mentions)))
def test_dial_corner_right_of_the_disc_is_rounded_finely(index: int) -> None:
    """Le coin à droite du disque, entre son arc et le bord de droite, est arrondi."""
    assert has_arc_at(index, right_edge_turn(disc_fillet_center()))


def right_edge_turn(point: tuple[float, float]) -> tuple[float, float]:
    """Tourne un point du bord plat de droite avec ce bord, qui dépasse de `outer_angle`."""
    angle = radians(c.merit_profile.dials.outer_angle - 180)
    x, z = point
    return x * cos(angle) - z * sin(angle), x * sin(angle) + z * cos(angle)


def front_arcs(index: int, radius: float) -> list[Edge]:
    """Retourne les arcs de la face arrière du cadran n° `index`, du rayon `radius`."""
    part = dial(dial_angle(index))
    return [
        e
        for e in part.edges()
        if e.geom_type == GeomType.CIRCLE
        and abs(e.center().Y) < TOLERANCE
        and pytest.approx(radius, abs=TOLERANCE) == e.radius
    ]


def test_outer_corners_of_the_flat_edge_are_rounded() -> None:
    """Les coins du bord plat, au départ de l'onglet et au bout de l'arc, sont arrondis."""
    radius = c.construction.fillet.large
    index = len(c.materials.colored_paper.mentions) // 2
    inner = u.tab_base_radius
    # Le centre d'un arrondi est à `radius` sous le bord plat, à `rayon - radius` du rivet
    left = -sqrt((inner - radius) ** 2 - radius**2), -radius
    right = right_edge_turn((sqrt((u.dial_radius - radius) ** 2 - radius**2), -radius))
    centers = [(e.arc_center.X, e.arc_center.Z) for e in front_arcs(index, radius)]
    for expected in (left, right):
        assert any(center == pytest.approx(expected, abs=TOLERANCE) for center in centers)


@pytest.mark.parametrize("index", range(len(c.materials.colored_paper.mentions)))
def test_dial_corner_left_of_the_disc_is_rounded_finely(index: int) -> None:
    """Le coin à gauche du disque, où le bord plat le rejoint, est arrondi finement."""
    x, z = disc_fillet_center()
    assert has_arc_at(index, (-x, z))


def window_cylinders(index: int, radius: float) -> list[Face]:
    """Retourne les parois cylindriques de rayon `radius` du cadran n° `index`."""
    return [
        f
        for f in dial(dial_angle(index)).faces()
        if f.geom_type == GeomType.CYLINDER
        and f.radius == pytest.approx(radius, abs=TOLERANCE)
    ]


@pytest.mark.parametrize("index", range(len(c.materials.colored_paper.mentions)))
def test_dial_window_is_a_ring_sector_towards_the_outer_half(index: int) -> None:
    """La fenêtre est un arc de `window_angle` et de largeur `window_width`."""
    outer = u.disc_radius - c.merit_profile.dials.window_margin
    inner = outer - c.merit_profile.dials.window_width
    (wall,) = window_cylinders(index, outer)
    (inner_wall,) = window_cylinders(index, inner)
    # Vers le demi-cercle extérieur : sous le bord plat, symétrique
    assert wall.center().Z < 0
    assert pytest.approx(0, abs=TOLERANCE) == wall.center().X
    # La paroi extérieure couvre l'angle de la fenêtre, moins les arrondis des coins
    span = wall.area / (outer * u.dial_thickness)  # en radians
    rounded = 2 * c.construction.fillet.large / outer
    assert span == pytest.approx(
        radians(c.merit_profile.dials.window_angle) - rounded,
        abs=0.02,
    )
    assert inner_wall.area / (inner * u.dial_thickness) == pytest.approx(span, abs=0.05)
    assert outer - inner == c.merit_profile.dials.window_width


def test_dial_window_is_in_the_central_disc_without_touching_the_rivet() -> None:
    """La fenêtre est dans le disque central, entre le trou du rivet et son bord."""
    assert (
        c.materials.rivets.diam / 2
        < u.disc_radius
        - c.merit_profile.dials.window_margin
        - c.merit_profile.dials.window_width
    )
    assert c.merit_profile.dials.window_margin > 0
