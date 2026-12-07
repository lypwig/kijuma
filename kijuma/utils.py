"""Valeurs dérivées et fonctions utilitaires."""

import re
import tomllib
from collections.abc import Iterable as Itr
from functools import cache
from math import cos, hypot, radians, sin, tan
from pathlib import Path
from typing import NamedTuple, cast

from build123d import *
from build123d.topology import Shape
from PIL import ImageColor

from . import config as c

TOLERANCE = 0.1  # distance maximale pour retrouver un sommet par sa position
FLAT_REACH = 0.75 * c.materials.cardboard.thickness  # écart maximal à la face de référence
FLAT_NORMAL = 0.99  # composante minimale de la normale d'une face parallèle à un plan
PAPER_DENSITY = 800  # masse volumique du papier, en kg/m³
PAPER_THICKNESS = c.materials.paper.grammage / PAPER_DENSITY  # épaisseur du papier, en mm

dial_thickness = PAPER_THICKNESS  # épaisseur d'un cadran, qui est en papier
disc_radius = c.merit_profile.dials.disc_diameter / 2  # rayon du disque central
dial_radius = c.merit_profile.dials.diameter / 2  # rayon extérieur du cadran
tab_base_radius = (
    dial_radius - c.merit_profile.dials.tab_height
)  # rayon de la base des onglets

# Distance du tenon de droite au rivet, le long du bord de la découpe : centrée entre le
# disque central et le cadran
base_right_strip_pos = (
    c.merit_profile.dials.disc_diameter + c.merit_profile.dials.diameter
) / 4

# Demi-côté du présentoir : de son axe, celui des cadrans, à chacun de ses bords
base_half = c.merit_profile.display_stand.width / 2

# Distance du bas du présentoir à l'axe des cadrans, l'épaisseur du pli comprise
base_half_width = base_half + c.materials.cardboard.thickness + c.construction.bend.radius
# Bord droit du présentoir, à droite de l'axe des cadrans
base_right = base_half


def dial_labels() -> tuple[str, ...]:
    """Retourne les labels des papiers de couleur, c'est-à-dire des cadrans."""
    return tuple(paper["label"] for paper in c.materials.colored_paper.mentions)


def dial_colors() -> tuple[str, ...]:
    """Retourne les couleurs des papiers de couleur, c'est-à-dire des cadrans."""
    return tuple(paper["color"] for paper in c.materials.colored_paper.mentions)


# Papiers empilés entre les deux panneaux : les cadrans, puis le fond, fixe, derrière
layers = len(c.materials.colored_paper.mentions) + 1
# Dos du présentoir : la face arrière du panneau arrière, les deux panneaux étant écartés
# des cadrans (un carton chacun), et le panneau avant étant à y = 0
base_back = layers * dial_thickness + 2 * c.materials.cardboard.thickness
# Face avant du panneau arrière, où viennent en butée les tenons
back_front = base_back - c.materials.cardboard.thickness

# La course des cadrans est centrée vers le haut : elle laisse la même marge, à gauche et à
# droite, sur les 180° du demi-cercle
travel_margin = (
    180 - c.merit_profile.dials.travel
) / 2  # marge de chaque côté de la course, en °
# Le bord oblique en bas à gauche du présentoir passe par le centre des cadrans, à
# `cut_angle` sous l'horizontale : il se trouve à `travel_margin` de la fin du dernier
# onglet, ce qui fixe le pas des onglets
tab_step_angle = (c.merit_profile.dials.cut_angle + travel_margin) / len(
    c.materials.colored_paper.mentions,
)  # pas des onglets, en °
rest_angle = 180 - travel_margin  # angle du 0 de la jauge et de repos des cadrans, en °
cut_slope = tan(radians(travel_margin))  # pente des bords de la découpe en V du présentoir


def cut_height(x: float) -> float:
    """
    Retourne la hauteur des bords de la découpe en V, à l'abscisse `x`.

    La découpe est le secteur de la course des cadrans, centré vers le haut. Ses 2 bords
    partent du rivet, à `travel_margin` au-dessus de l'horizontale de chaque côté.
    """
    return abs(x) * cut_slope


# Jeu symbolique entre deux faces de tôle qui ne doivent pas se toucher : un contact exact,
# ou un bord dans le plan d'une autre face, fait échouer l'épaississement de la tôle
min_gap = 0.001

# Abaissement du bord libre du tenon de droite sous le bord de la découpe, que le bord plat
# des cadrans longe en fin de course : le pli du tenon, de l'épaisseur du carton et du rayon
# de pliage, reste sous ce bord
base_right_strip_drop = (
    c.materials.cardboard.thickness + c.construction.bend.radius + min_gap
)

# Distance de la face avant du panneau avant (le rabat) à celle de la jauge, où la tête du
# rivet se pose
rivet_seat = PAPER_THICKNESS


def notch_half(strip_width: float) -> float:
    """Retourne la demi-largeur de l'entaille qui reçoit un tenon de cette largeur."""
    return strip_width / 2 + c.merit_profile.strip.notch_play


def polar_point(radius: float, angle: float) -> tuple[float, float]:
    """Retourne le point (x, y) à la distance `radius` de l'origine, à `angle` degrés."""
    return radius * cos(radians(angle)), radius * sin(radians(angle))


def arc_around(
    center: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> Edge:
    """
    Retourne l'arc de cercle de centre `center`, de `start` à `end` (moins d'un demi-tour).

    Les 2 points sont sur le cercle : l'arc passe par le milieu de leur écart angulaire.
    """
    first = Vector(start) - Vector(center)
    last = Vector(end) - Vector(center)
    middle = Vector(center) + (first + last).normalized() * first.length
    return Edge.make_three_point_arc(start, (middle.X, middle.Y), end)


def point_vertices(vertices: Itr[Vertex], points: Itr[tuple[float, float]]) -> list[Vertex]:
    """Retourne les sommets situés aux points (x, y) donnés."""
    points = list(points)
    return [
        p
        for p in vertices
        if any(hypot(p.X - px, p.Y - py) < TOLERANCE for px, py in points)
    ]


def polar_vertices(vertices: Itr[Vertex], angle: float, radii: Itr[float]) -> list[Vertex]:
    """Retourne les sommets situés à l'angle (en degrés) et aux rayons donnés."""
    return point_vertices(vertices, [polar_point(r, angle) for r in radii])


def to_sheet(plane: Plane) -> Plane:
    """Convertit un plan, donné dans le repère global, dans le repère de la tôle."""
    # La tôle est construite sur Plane.XZ : ses axes sont X, Z et -Y
    return Plane(Plane.XZ.location.inverse() * plane.location)


def sketch_on(sheet: BuildSheet, mid: Plane, sketch: Shape, mode: Mode = Mode.ADD) -> None:
    """
    Ajoute ou retire une esquisse à la face de la tôle la plus proche du plan moyen `mid`.

    Le plan `mid` est dans le repère de la tôle, l'esquisse est dessinée dans les
    axes de `mid`. Esquisser sur une face de la tôle ajoute de la matière à son contour,
    ou en retire, comme si la tôle était à plat.
    """
    faces = [f for f in sheet.flats() if abs(f.normal_at().dot(mid.z_dir)) > FLAT_NORMAL]

    # Seules les faces à une demi-épaisseur du plan moyen sont candidates (la face de
    # référence est à ce plan ± une demi-épaisseur, les autres à plus d'une épaisseur) ;
    # la plus proche du centre de l'esquisse est choisie
    center = cast("Vector", mid.from_local_coords(cast("Compound", sketch).center()))
    near = [
        f for f in faces if abs(f.normal_at().dot(mid.origin - f.center())) < FLAT_REACH
    ]

    # Une face d'une autre tôle peut n'être qu'à un jeu symbolique de celles de la tôle
    # esquissée (le panneau avant, sous le rabat) : celles qui sont exactement à une
    # demi-épaisseur du plan moyen passent avant
    def rank(face: Face) -> tuple[int, float]:
        offset = abs(face.normal_at().dot(mid.origin - face.center()))
        return round(
            abs(offset - c.materials.cardboard.thickness / 2) / min_gap,
        ), face.distance_to(
            center,
        )

    face = min(near, key=rank)
    normal = face.normal_at()
    origin = mid.origin - normal * normal.dot(mid.origin - face.center())

    # Le plan d'esquisse suit la normale de la face : si elle est opposée à celle de `mid`,
    # l'axe y est inversé, et l'esquisse est retournée pour le compenser
    flipped = normal.dot(mid.z_dir) < 0
    drawn = Sketch(sketch.mirror(Plane.XZ)) if flipped else sketch

    # Un constructeur créé dans une fonction ne publie pas dans la tôle : l'esquisse est
    # placée sur la face, puis ajoutée ou retirée directement
    placed = Plane(origin, x_dir=mid.x_dir, z_dir=normal) * drawn
    sheet._add_to_context(*placed.faces(), mode=mode)  # noqa: SLF001


def engrave(lines: Itr[Wire], plane: Plane) -> Compound:
    """
    Construit une gravure : les lignes tracées dans `plane`, d'un seul trait.

    La gravure n'a pas d'épaisseur : ce sont des lignes, comme dans l'export. Elle a le
    label et la couleur de `engraving`.
    """
    return painted(
        Compound([line.moved(Location(plane)) for line in lines]),
        c.assembly.engraving.label,
        c.assembly.engraving.color,
    )


def rgb(color: str) -> Color:
    """Retourne la couleur écrite en hexa, avec ou sans `#` : "aaa" ou "b3b3b3"."""
    text = color.strip()
    if re.fullmatch(r"[0-9a-fA-F]{3}|[0-9a-fA-F]{6}", text):
        text = f"#{text}"
    try:
        red, green, blue = ImageColor.getrgb(text)[:3]
    except ValueError:
        msg = f"couleur invalide : {color!r} (en hexa, comme 'aaa' ou 'b3b3b3')"
        raise ValueError(msg) from None
    return Color(red / 255, green / 255, blue / 255)


def painted[T: Shape](part: T, label: str, color: str) -> T:
    """Donne à la pièce ce label et cette couleur, comme ceux des matériaux."""
    part.label, part.color = label, rgb(color)
    return part


def paper_sheet(outline: Face) -> Part:
    """
    Construit une feuille de papier de contour `outline`, sur le plan XZ.

    Le plan XZ a sa normale vers -Y, vers l'avant : le papier va de y = -épaisseur à 0.
    """
    with BuildPart() as builder:
        with BuildSketch(Plane.XZ.offset(PAPER_THICKNESS)):
            insert(outline)
        extrude(amount=-PAPER_THICKNESS)
    return painted(builder.part, c.materials.paper.label, c.materials.paper.color)


class ProjectInfo(NamedTuple):
    """Les informations du projet, lues dans son `pyproject.toml`."""

    name: str
    version: str
    description: str
    homepage: str


@cache
def project_info() -> ProjectInfo:
    """Retourne le nom, la version, la description et la page d'accueil du projet."""
    path = Path(__file__).parent.parent / "pyproject.toml"
    with path.open("rb") as file:
        data = tomllib.load(file)["project"]
    return ProjectInfo(
        data["name"],
        data["version"],
        data["description"],
        data["urls"]["Homepage"],
    )
