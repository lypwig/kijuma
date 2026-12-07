"""Vérifie les tenons du présentoir : tenon droit et tenons du bas."""

from math import cos, hypot, pi, radians, sin, sqrt

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.base import base
from kijuma.foot import (
    junction,
    notch_round,
)
from kijuma.strips import Strip, corner_strip, corner_strips, strip_length, strips
from kijuma.wrap import (
    wrap_tab_direction,
)

from .helpers import FLAT_NORMAL, TOLERANCE, wrap_outer_y


def test_base_has_a_single_strip() -> None:
    """Le tenon de droite épouse la fin de course des cadrans : l'autre est radial."""
    (strip,) = strips()
    assert strip.angle == pytest.approx(u.travel_margin)
    assert strip.width == c.merit_profile.strip.right_width
    # Son bord libre est sous le bord de la découpe en V, à `drop` perpendiculairement, à la
    # distance du rivet voulue le long de ce bord
    x, z = strip.center
    along = u.polar_point(1, u.travel_margin)
    across = -along[1], along[0]
    assert x * along[0] + z * along[1] == pytest.approx(u.base_right_strip_pos)
    assert x * across[0] + z * across[1] == pytest.approx(-u.base_right_strip_drop)


def strip_width_at(body: Solid, strip: Strip, depth: float) -> float:
    """Retourne la largeur du bec du tenon de droite à la profondeur `depth` (y)."""
    angle = radians(strip.angle)
    reach = c.construction.bend.radius + c.materials.cardboard.thickness / 2
    center = (
        strip.center[0] - sin(angle) * reach,
        strip.center[1] + cos(angle) * reach,
    )
    # Une tranche fine du présentoir, autour du tenon : sa largeur est celle du bec
    slab = Pos(center[0], depth, center[1]) * Box(
        2 * c.merit_profile.strip.right_width,
        0.002,
        40,
    )
    near = [
        v
        for solid in (body & slab).solids()
        for v in solid.vertices()
        # Le bec seulement, pas les rabats voisins du panneau arrière
        if hypot(v.X - center[0], v.Z - center[1]) < strip.width / 2
    ]
    along = [(v.X - center[0]) * cos(angle) + (v.Z - center[1]) * sin(angle) for v in near]
    return max(along) - min(along)


def test_strip_head_widens_in_the_window_then_narrows_behind_the_panel(body: Solid) -> None:
    """Le bec s'élargit en traversant la fenêtre, puis rétrécit derrière le panneau."""
    (strip,) = strips()
    window = strip.width - 2 * c.merit_profile.strip.stop
    barb, panel = c.merit_profile.strip.barb, u.back_front
    # Contre la face avant du panneau arrière, il a la largeur de la fenêtre
    assert strip_width_at(body, strip, panel + 0.01) == pytest.approx(window, abs=0.05)
    # Il s'élargit, à mesure qu'il avance, de `barb` sur l'épaisseur du panneau
    middle = strip_width_at(body, strip, panel + c.materials.cardboard.thickness / 2)
    assert middle == pytest.approx(window + barb / 2, abs=0.05)
    # Il est le plus large sur la face arrière
    rear = u.base_back - 0.01
    assert strip_width_at(body, strip, rear) == pytest.approx(window + barb, abs=0.05)
    # Derrière, il rétrécit de nouveau, jusqu'à la largeur de la fenêtre au bout
    behind = u.base_back + c.merit_profile.strip.overhang / 2
    assert strip_width_at(body, strip, behind) == pytest.approx(window + barb / 2, abs=0.05)
    # Les 2 angles du bout sont arrondis : tout au bout, il est un peu moins large
    tip = u.base_back + c.merit_profile.strip.overhang - 0.01
    assert strip_width_at(body, strip, tip) < window - 0.05


def test_corner_strip_window_is_tangent_to_the_dials_and_near_the_corner() -> None:
    """La fenêtre du tenon arrière est tangentielle, à `corner_gap` du coin de l'arc."""
    strip = corner_strip()
    radius = c.construction.bend.radius
    window = c.merit_profile.strip.corner_window
    assert strip.width - 2 * c.merit_profile.strip.stop == pytest.approx(window)

    # La normale du tenon est dirigée vers le rivet, depuis son centre
    hinge = u.polar_point(1, strip.angle)
    normal = -hinge[1], hinge[0]
    x, y = strip.center
    assert x * hinge[0] + y * hinge[1] == pytest.approx(0, abs=TOLERANCE)
    reach = x * normal[0] + y * normal[1] + radius

    # Le bord proche de la fenêtre est tangent au cercle des cadrans plus le jeu...
    assert reach == pytest.approx(u.dial_radius + c.merit_profile.strip.corner_play)

    # ... et son coin le plus proche est à `corner_gap` du coin entre l'arc et la découpe
    dx, dy = wrap_tab_direction()
    corner = -dx * u.dial_radius, dy * u.dial_radius
    gaps = [
        hypot(
            normal[0] * reach + side * hinge[0] * window / 2 - corner[0],
            normal[1] * reach + side * hinge[1] * window / 2 - corner[1],
        )
        for side in (-1, 1)
    ]
    assert min(gaps) == pytest.approx(c.merit_profile.strip.corner_gap)


def test_corner_strip_passes_through_the_front_panel_and_the_base_is_valid(
    body: Solid,
) -> None:
    """Le tenon arrière est plié vers l'avant : le présentoir reste un solide valide."""
    assert body.is_valid
    assert len(base().solids()) == 1


def test_corner_strips_are_mirrored_and_both_cross_the_front_panel(body: Solid) -> None:
    """Le tenon du bas à gauche est l'image de celui de droite, et traverse l'avant."""
    right, left = corner_strips()
    assert right == corner_strip()
    assert left.center == pytest.approx((-right.center[0], right.center[1]))
    assert left.angle == pytest.approx(-right.angle)
    assert (left.depth, left.width) == (right.depth, right.width)

    # Chaque bec traverse le panneau avant, par une fenêtre : de chaque côté, le panneau
    # avant a un trou, symétrique de l'autre
    front = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == f.center().Y
        and f.normal_at().Y < -FLAT_NORMAL
    ]
    assert len(front) == 1
    holes = sorted(
        (w.bounding_box().center().X, w.bounding_box().center().Z)
        for w in front[0].inner_wires()
        if -c.merit_profile.display_stand.width / 4 > w.bounding_box().center().Z
        and abs(w.bounding_box().center().X) > c.merit_profile.display_stand.width / 4
    )
    assert len(holes) == 2
    assert holes[0][0] == pytest.approx(-holes[1][0], abs=TOLERANCE)
    assert holes[0][1] == pytest.approx(holes[1][1], abs=TOLERANCE)


def test_corner_strip_hole_holds_the_flat_tab() -> None:
    """L'évidement du panneau arrière est juste plus long que le tenon à plat."""
    radius = c.construction.bend.radius
    flat = strip_length() + pi / 2 * (radius + c.materials.cardboard.thickness / 2)
    assert flat < corner_strip().depth <= flat + 2 * u.min_gap


def test_notch_play_clears_the_square_corners_of_the_tab(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le jeu de l'encoche laisse passer les coins vifs du tenon dans ses coins arrondis."""
    corner = 1 - 1 / sqrt(2)
    junc = junction()
    play = (junc.length - c.merit_profile.foot.tab_width) / 2
    # Le même jeu sur la longueur et sur la largeur, juste assez pour ne pas toucher
    assert play == pytest.approx(corner * notch_round(junc.thickness))

    # `strip.notch_play` n'y change rien : il ne règle que les fenêtres des tenons
    monkeypatch.setattr(c.merit_profile.strip, "notch_play", 0.3)
    assert junction() == junc
