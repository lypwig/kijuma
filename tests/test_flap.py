"""Vérifie le rabat du haut du dos, plié vers le haut depuis sa fenêtre."""

from math import atan2, degrees, hypot, pi

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.base import base
from kijuma.flap import (
    EDGE_MARGIN,
    TEXT_MARGIN,
    check_flap,
    flap_allowance,
    flap_plane,
    window_bottom,
    window_height,
    window_limit,
)
from kijuma.layout import top_arc_radius
from kijuma.pieces import flat_pieces
from kijuma.wrap import back_strokes

from .helpers import TOLERANCE, has_material


def mid_panel() -> float:
    """Retourne l'ordonnée du milieu du carton du panneau arrière."""
    return u.base_back - c.materials.cardboard.thickness / 2


def flap_faces(body: Solid) -> list[Face]:
    """Retourne les faces du rabat plié : à plat, derrière le panneau arrière."""
    return [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and abs(f.normal_at().Y) > 1 - TOLERANCE
        and u.base_back + TOLERANCE < f.center().Y
        and window_bottom() < f.center().Z
    ]


def test_flap_is_folded_by_its_angle() -> None:
    """Le rabat est plié de `flap.angle`, réglable."""
    # À 0°, le rabat prolonge le panneau vers le bas ; à 90°, il part à l'horizontale ; à
    # 180°, il le longe vers le haut
    direction = flap_plane().x_dir
    angle = degrees(atan2(direction.Y, -direction.Z))
    assert angle == pytest.approx(c.merit_profile.flap.angle, abs=TOLERANCE)


def test_back_has_a_window_at_the_top(body: Solid) -> None:
    """Le panneau arrière a une fenêtre centrée, dont le pli en est le haut."""
    flap = c.merit_profile.flap
    middle = (window_bottom() + flap.y) / 2
    assert not has_material(body, (0, mid_panel(), middle))
    assert has_material(body, (0, mid_panel(), window_bottom() - 1))
    assert has_material(body, (0, mid_panel(), flap.y + 1))
    assert has_material(body, (flap.width / 2 + 1, mid_panel(), middle))
    assert has_material(body, (-flap.width / 2 - 1, mid_panel(), middle))
    assert not has_material(body, (flap.width / 2 - 1, mid_panel(), middle))
    assert pytest.approx(flap.height + flap_allowance(), abs=TOLERANCE) == window_height()


def test_flap_lies_on_the_back_pointing_up(body: Solid) -> None:
    """À 180°, le rabat longe le dos du panneau, au-dessus de son pli."""
    flap = c.merit_profile.flap
    faces = flap_faces(body)
    assert len(faces) == 2  # ses 2 faces, avant et arrière
    for face in faces:
        box = face.bounding_box()
        assert pytest.approx(flap.y, abs=TOLERANCE) == box.min.Z
        assert pytest.approx(flap.y + flap.height, abs=TOLERANCE) == box.max.Z
        assert pytest.approx(flap.width, abs=TOLERANCE) == box.size.X
        assert pytest.approx(0, abs=TOLERANCE) == box.center().X


def test_flap_tip_corners_are_rounded(body: Solid) -> None:
    """Les 2 coins du bout du rabat ont l'arrondi des angles."""
    face = max(flap_faces(body), key=lambda f: f.center().Y)
    arcs = [e for e in face.outer_wire().edges() if e.geom_type == GeomType.CIRCLE]
    assert [round(e.radius, 3) for e in arcs] == [c.construction.fillet.large] * 2


def test_flap_window_stays_far_from_the_edge() -> None:
    """Le haut de la fenêtre reste sous l'arc du haut, à `EDGE_MARGIN` de son bord."""
    flap = c.merit_profile.flap
    assert hypot(flap.width / 2, flap.y) <= window_limit()
    assert window_limit() <= top_arc_radius() - EDGE_MARGIN
    check_flap()


def test_folded_flap_may_stick_out_of_the_top(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le rabat plié peut dépasser du haut du présentoir : seule la fenêtre compte."""
    monkeypatch.setattr(c.merit_profile.flap, "height", 20)
    check_flap()
    stand = max(base().solids(), key=lambda s: s.volume)
    top = max(f.bounding_box().max.Z for f in flap_faces(stand))
    assert top > top_arc_radius()


def test_flap_window_too_high_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Une fenêtre trop près du bord, ou visible de face, est refusée."""
    monkeypatch.setattr(c.merit_profile.flap, "y", top_arc_radius() - 2)
    with pytest.raises(ValueError, match="fenêtre du rabat"):
        check_flap()
    monkeypatch.setattr(c.merit_profile.flap, "y", u.dial_radius)
    with pytest.raises(ValueError, match="fenêtre du rabat"):
        check_flap()


def test_flap_has_a_round_hole_near_its_tip(body: Solid) -> None:
    """Le rabat a un trou rond, centré, à `hole_distance` de son bout."""
    flap = c.merit_profile.flap
    face = max(flap_faces(body), key=lambda f: f.center().Y)
    (wire,) = face.inner_wires()
    box = wire.bounding_box()
    assert pytest.approx(flap.hole_diameter, abs=TOLERANCE) == box.size.X
    assert pytest.approx(flap.hole_diameter, abs=TOLERANCE) == box.size.Z
    assert pytest.approx(0, abs=TOLERANCE) == box.center().X
    tip = face.bounding_box().max.Z
    assert pytest.approx(tip - flap.hole_distance, abs=TOLERANCE) == box.center().Z


def test_flap_hole_is_on_the_flat_pattern() -> None:
    """Le patron a le trou du rabat, en cercle."""
    (stand,) = flat_pieces(booklets=0, profiles=1)
    diameter = c.merit_profile.flap.hole_diameter
    holes = [
        w for w in stand.cuts if w.is_closed and abs(w.length - pi * diameter) < TOLERANCE
    ]
    assert len(holes) >= 3  # le rivet, sur les 2 panneaux, et le trou du rabat


def test_flap_hole_must_fit_in_the_flap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un trou qui ne tient pas dans le rabat est refusé."""
    monkeypatch.setattr(c.merit_profile.flap, "hole_distance", c.merit_profile.flap.height)
    with pytest.raises(ValueError, match="trou du rabat"):
        check_flap()
    monkeypatch.undo()
    monkeypatch.setattr(c.merit_profile.flap, "hole_distance", 1)  # trop près du bout
    with pytest.raises(ValueError, match="trou du rabat"):
        check_flap()


def test_back_text_stays_under_the_window() -> None:
    """Le texte du dos est sous la fenêtre du rabat, avec `TEXT_MARGIN` de marge."""
    top = max(v.Y for stroke in back_strokes() for v in stroke.vertices())
    assert top <= window_bottom() - TEXT_MARGIN


def test_back_text_touching_the_window_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un texte qui touche la fenêtre du rabat est refusé."""
    monkeypatch.setattr(c.merit_profile.back_text, "y", window_bottom())
    with pytest.raises(ValueError, match="fenêtre du rabat"):
        back_strokes()


def test_flap_is_built_with_the_stand() -> None:
    """Le présentoir se construit avec le rabat : sa fenêtre allège le carton."""
    assert base().volume > 0
