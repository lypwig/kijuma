"""Les smileys minimalistes gravés : deux traits pour les yeux, un arc pour la bouche."""

from build123d import *

from .text import stroke_face

EYE_X = 0.4  # écart de chaque œil au centre, en rayons du smiley
EYE_Y = 0.45  # hauteur des yeux au-dessus du centre, en rayons
EYE_LENGTH = 0.3  # longueur des traits verticaux des yeux, en rayons
MOUTH_HALF = 0.55  # demi-largeur de la bouche, en rayons
MOUTH_Y = 0.3  # hauteur du centre de la bouche sous celui du smiley, en rayons
MOUTH_SAG = 0.4  # flèche de la bouche à l'humeur extrême, en rayons
FLAT = 1e-6  # humeur en dessous de laquelle la bouche est un trait droit


def mood(rank: int, count: int) -> float:
    """Retourne l'humeur du smiley n° `rank` sur `count`, de 1 (sourire) à -1 (colère)."""
    return 1 - 2 * rank / (count - 1) if count > 1 else 1


def mouth(center: tuple[float, float], humor: float, size: float) -> Wire:
    """Construit la bouche : un arc de cercle, qui sourit si `humor` est positif."""
    radius = size / 2
    x, y = center
    base = y - MOUTH_Y * radius

    # Le milieu d'un sourire est plus bas que les bouts, celui d'une moue plus haut. La
    # flèche se répartit de part et d'autre de `base` : toutes les bouches sont centrées à
    # la même hauteur, quelle que soit leur courbure
    sag = humor * MOUTH_SAG * radius
    left = Vector(x - MOUTH_HALF * radius, base + sag / 2)
    right = Vector(x + MOUTH_HALF * radius, base + sag / 2)
    if abs(humor) < FLAT:
        return Wire([Edge.make_line(left, right)])
    middle = Vector(x, base - sag / 2)
    return Wire([Edge.make_three_point_arc(left, middle, right)])


def smiley_lines(
    center: tuple[float, float],
    humor: float,
    size: float,
    angle: float = 0,
) -> list[Wire]:
    """
    Construit les lignes d'un smiley de diamètre `size` : deux yeux, puis la bouche.

    Les yeux sont de petits traits verticaux.

    Le smiley est tourné de `angle` ° autour de son centre, dans le sens trigonométrique.
    """
    radius = size / 2
    x, y = center
    half = EYE_LENGTH * radius / 2
    eyes = []
    for side in (-1, 1):
        eye_x, eye_y = x + side * EYE_X * radius, y + EYE_Y * radius
        eyes.append(Wire([Edge.make_line((eye_x, eye_y - half), (eye_x, eye_y + half))]))
    axis = Axis((x, y, 0), (0, 0, 1))
    return [line.rotate(axis, angle) for line in [*eyes, mouth(center, humor, size)]]


def smiley_faces(
    center: tuple[float, float],
    humor: float,
    size: float,
    angle: float = 0,
) -> list[Face]:
    """Construit les faces d'un smiley, traits épaissis : voir `smiley_lines`."""
    return [stroke_face(line) for line in smiley_lines(center, humor, size, angle)]
