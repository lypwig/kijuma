"""Vérifie le rabat du dos, plié vers le bas depuis sa fenêtre."""

from math import atan2, degrees, hypot, pi
from typing import cast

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
    flap_bottom,
    flap_plane,
    window_height,
    window_limit,
    window_top,
)
from kijuma.layout import top_arc_radius
from kijuma.pieces import flat_pieces
from kijuma.wrap import back_strokes

from .helpers import TOLERANCE, has_material


def mid_panel() -> float:
    """Retourne l'ordonnée du milieu du carton du panneau arrière."""
    return u.base_back - c.materials.cardboard.thickness / 2


def flap_faces(body: Solid) -> list[Face]:
    """Retourne les 2 faces du rabat plié, parallèles à son plan, dans son plan à lui."""
    plane = flap_plane()
    flap = c.merit_profile.flap
    thickness = c.materials.cardboard.thickness
    faces = []
    for face in body.faces():
        if face.geom_type != GeomType.PLANE:
            continue
        local = cast("Face", plane.to_local_coords(face))
        center = local.center()
        # Le rabat est entre son pli et son bout, de part et d'autre de son plan moyen
        if (
            abs(abs(local.normal_at().Z) - 1) < TOLERANCE
            and abs(abs(center.Z) - thickness / 2) < TOLERANCE
            and 0 < center.X < flap.height
            and abs(center.Y) < flap.width / 2
        ):
            faces.append(local)
    return faces


def test_flap_is_folded_by_its_angle() -> None:
    """Le rabat est plié de `flap.angle`, réglable."""
    # À 0°, le rabat prolonge le panneau vers le haut ; à 90°, il part à l'horizontale ; à
    # 180°, il le longe vers le bas
    direction = flap_plane().x_dir
    angle = degrees(atan2(direction.Y, direction.Z))
    assert angle == pytest.approx(c.merit_profile.flap.angle, abs=TOLERANCE)


def test_back_has_a_window_above_the_fold(body: Solid) -> None:
    """Le panneau arrière a une fenêtre centrée, dont le pli en est le bas."""
    flap = c.merit_profile.flap
    middle = (window_top() + flap.y) / 2
    assert not has_material(body, (0, mid_panel(), middle))
    assert has_material(body, (0, mid_panel(), window_top() + 1))
    assert has_material(body, (0, mid_panel(), flap.y - 1))
    assert has_material(body, (flap.width / 2 + 1, mid_panel(), middle))
    assert has_material(body, (-flap.width / 2 - 1, mid_panel(), middle))
    assert not has_material(body, (flap.width / 2 - 1, mid_panel(), middle))
    assert pytest.approx(flap.height + flap_allowance(), abs=TOLERANCE) == window_height()


def test_flap_is_as_big_as_configured(body: Solid) -> None:
    """Le rabat plié a la largeur et la hauteur de la config, à partir de son pli."""
    flap = c.merit_profile.flap
    faces = flap_faces(body)
    assert len(faces) == 2  # ses 2 faces, avant et arrière
    for face in faces:
        box = face.bounding_box()
        assert pytest.approx(0, abs=TOLERANCE) == box.min.X
        assert pytest.approx(flap.height, abs=TOLERANCE) == box.max.X
        assert pytest.approx(flap.width, abs=TOLERANCE) == box.size.Y
        assert pytest.approx(0, abs=TOLERANCE) == box.center().Y


def test_flap_tip_corners_are_rounded(body: Solid) -> None:
    """Les 2 coins du bout du rabat ont l'arrondi des angles."""
    face = flap_faces(body)[0]
    arcs = [e for e in face.outer_wire().edges() if e.geom_type == GeomType.CIRCLE]
    assert [round(e.radius, 3) for e in arcs] == [c.construction.fillet.large] * 2


def test_flap_window_stays_far_from_the_edge() -> None:
    """Le haut de la fenêtre reste sous l'arc du haut, à `EDGE_MARGIN` de son bord."""
    flap = c.merit_profile.flap
    assert hypot(flap.width / 2, window_top()) <= window_limit()
    assert window_limit() <= top_arc_radius() - EDGE_MARGIN
    check_flap()


def test_flap_window_too_high_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Une fenêtre trop près du bord, ou visible de face, est refusée."""
    monkeypatch.setattr(c.merit_profile.flap, "y", top_arc_radius() - 2)
    with pytest.raises(ValueError, match="fenêtre du rabat"):
        check_flap()
    monkeypatch.setattr(c.merit_profile.flap, "y", u.dial_radius - window_height())
    with pytest.raises(ValueError, match="fenêtre du rabat"):
        check_flap()


def test_flap_has_a_round_hole_near_its_tip(body: Solid) -> None:
    """Le rabat a un trou rond, centré, à `hole_distance` de son bout."""
    flap = c.merit_profile.flap
    face = flap_faces(body)[0]
    (wire,) = face.inner_wires()
    box = wire.bounding_box()
    assert pytest.approx(flap.hole_diameter, abs=TOLERANCE) == box.size.X
    assert pytest.approx(flap.hole_diameter, abs=TOLERANCE) == box.size.Y
    assert pytest.approx(0, abs=TOLERANCE) == box.center().Y
    assert pytest.approx(flap.height - flap.hole_distance, abs=TOLERANCE) == box.center().X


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


def test_back_text_stays_under_the_folded_flap() -> None:
    """Le texte du dos est sous le rabat plié, avec `TEXT_MARGIN` de marge."""
    top = max(v.Y for stroke in back_strokes() for v in stroke.vertices())
    assert top <= flap_bottom() - TEXT_MARGIN


def test_back_text_touching_the_flap_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un texte qui touche le rabat plié est refusé."""
    monkeypatch.setattr(c.merit_profile.back_text, "y", flap_bottom())
    with pytest.raises(ValueError, match="rabat plié"):
        back_strokes()


def test_flap_is_built_with_the_stand() -> None:
    """Le présentoir se construit avec le rabat."""
    assert base().volume > 0
