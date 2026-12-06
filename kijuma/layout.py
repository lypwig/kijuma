"""Repères communs du présentoir : panneau arrière, tenons et écart des panneaux."""

from math import cos, radians, sin, sqrt

from build123d import *

from . import config as c
from . import utils as u

base_view_angle = len(c.merit_profile.dials.labels) * u.tab_step_angle


def back_panel_z(sheet: BuildSheet) -> float:
    """Retourne la hauteur du panneau arrière dans la tôle (sa plus grande face)."""
    return sheet.flats().sort_by(Face.area)[-1].center().Z


def tab_line_start() -> tuple[float, float]:
    """Retourne le haut du bord du tenon gauche : le bout de l'arc des onglets."""
    # L'arrondi du coin intérieur du bout de la zone des onglets est un cercle tangent à
    # l'arc de la base des onglets et au bord radial du bout, son centre est à (rayon de la
    # base + arrondi) du centre du cadran. Il quitte le bord radial à la distance `radius`.
    inner = u.tab_base_radius
    radius = sqrt(
        (inner + c.construction.fillet.large) ** 2 - c.construction.fillet.large**2,
    )
    angle = radians(base_view_angle - u.travel_margin)
    return -radius * cos(angle), -radius * sin(angle)


def tab_line_end() -> tuple[float, float]:
    """Retourne le point où le bord du tenon gauche rejoint le côté gauche du présentoir."""
    # Le bord prolonge le trait de gravure à gauche du dernier cadran, qui est radial : il
    # passe par le centre du cadran, et descend vers la gauche jusqu'au côté
    x, y = tab_line_start()
    return -u.base_half, y * (u.base_half) / -x


def top_arc_radius() -> float:
    """Retourne le rayon de l'arc de cercle du haut du présentoir, centré sur le rivet."""
    return u.dial_radius + c.merit_profile.display_stand.top_arc_margin


def panel_gap() -> float:
    """Retourne la longueur plane entre les deux pliages, qui écarte les deux panneaux."""
    return u.layers * u.dial_thickness - 2 * c.construction.bend.radius


def pick_vertex(sketch: BuildSketch, point: tuple[float, float]) -> ShapeList[Vertex]:
    """Retourne le sommet de l'esquisse le plus proche du point (x, y), dans une liste."""
    return ShapeList([sketch.vertices().sort_by_distance((*point, 0))[0]])
