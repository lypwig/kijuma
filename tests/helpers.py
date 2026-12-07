"""Constantes et aides communes aux tests du présentoir."""

from math import pi
from typing import cast

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.wrap import wrap_tab_direction

TOLERANCE = 0.01  # mm ou degrés


FLAT_NORMAL = 0.99  # composante minimale de la normale d'une face orientée selon X


def wrap_tab_out() -> tuple[float, float]:
    """Retourne la direction unitaire, perpendiculaire à la découpe, vers le vide."""
    dx, dy = wrap_tab_direction()
    return dy, -dx


def wrap_arc_end() -> tuple[float, float]:
    """Retourne le bas de l'arc : le cercle de la gravure, sur la découpe oblique."""
    # L'arc descend le long du cercle, jusqu'à la découpe oblique, qui passe par le rivet
    dx, dy = wrap_tab_direction()
    return u.tab_base_radius * dx, u.tab_base_radius * dy


def corner_loss(radius: float) -> float:
    """Retourne l'aire que retire à un rectangle l'arrondi d'un de ses coins droits."""
    return radius**2 * (1 - pi / 4)


def leg_face(body: Solid, plane: Plane, minimum: float) -> Face:
    """Retourne la face extérieure du pied ou du cale-pied, de plan moyen `plane`."""
    outward = -plane.z_dir
    faces = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and f.normal_at().dot(outward) > FLAT_NORMAL
        # La face extérieure est à une demi-épaisseur du plan moyen, côté extérieur
        and pytest.approx(-c.materials.cardboard.thickness / 2, abs=TOLERANCE)
        == cast("Vector", plane.to_local_coords(f.center())).Z
        and f.area > minimum
    ]
    assert len(faces) == 1, "face extérieure introuvable"
    return cast("Face", plane.to_local_coords(faces[0]))


def has_material(body: Solid, point: tuple[float, float, float]) -> bool:
    """
    Dit s'il y a de la matière au point (x, y, z), en comptant les faces avant lui.

    Un rayon tiré vers l'arrière, depuis l'avant du présentoir, traverse le carton par
    paires de faces : il est dans la matière si le nombre de faces déjà traversées est
    impair. C'est plus fiable que `is_inside` près des arrondis de la tôle.
    """
    x, y, z = point
    # ty ne voit pas la méthode de `Mixin2D` sur un `Solid`, qui l'a pourtant à l'exécution
    hits = body.find_intersection_points(Axis((x, -10, z), (0, 1, 0)))  # ty: ignore[invalid-argument-type]
    return sum(1 for hit, _ in hits if y > hit.Y) % 2 == 1


def wrap_outer_y() -> float:
    """Retourne l'ordonnée de la face avant du rabat, le panneau avant."""
    return 0
