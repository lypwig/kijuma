"""Le label de la proposition, en papier fin, tenu par les fentes verticales du rabat."""

from itertools import pairwise
from math import atan2, degrees, hypot
from statistics import median

from build123d import *
from HersheyFonts import HersheyFonts

from . import utils as u
from . import values as v
from .base import wrap_fold

MIN_LOOP_POINTS = 2  # points au-delà desquels un retour sur un point referme une boucle
PERIODIC_MIN_POINTS = 4  # points minimum d'une courbe fermée : 3 distincts, plus le retour


def label_size() -> tuple[float, float]:
    """Retourne la largeur et la hauteur du papier du label."""
    return v.proposal_size


def label_outline() -> Face:
    """Construit le contour du label, centré sur l'origine."""
    width, height = label_size()
    with BuildSketch() as sketch:
        Rectangle(width, height)
        fillet(sketch.vertices(), v.fillet)
    return sketch.sketch.face()


def label_text() -> list[Wire]:
    """Construit les traits du texte du label, d'une seule ligne, centrés sur l'origine."""
    font = HersheyFonts()
    font.load_default_font(v.text_font)
    font.normalize_rendering(v.proposal_font_size)
    # La police donne des segments : on enchaîne ceux qui se suivent en un seul trait
    strokes: list[list[tuple[float, float]]] = []
    for start, end in font.lines_for_text(v.proposal_text_content):
        if strokes and strokes[-1][-1] == start:
            strokes[-1].append(end)
        else:
            strokes.append([start, end])
    # Un trait qui repasse sur un de ses points (le « e ») est coupé à cet endroit, car
    # une ligne qui se touche ne peut pas être épaissie
    strokes = [part for stroke in strokes for part in split_at_revisits(stroke)]
    points = [p for stroke in strokes for p in stroke]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    center = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return [
        smooth_stroke([(x - center[0], y - center[1]) for x, y in stroke])
        for stroke in strokes
    ]


def split_at_revisits(
    points: list[tuple[float, float]],
) -> list[list[tuple[float, float]]]:
    """Coupe le trait à chaque point où il repasse sur un point déjà parcouru."""
    parts = [[points[0]]]
    for point in points[1:]:
        parts[-1].append(point)
        if len(parts[-1]) > MIN_LOOP_POINTS and point in parts[-1][:-1]:
            parts.append([point])
    return [part for part in parts if len(part) > 1]


def cut_indices(points: list[tuple[float, float]]) -> list[int]:
    """
    Retourne les indices des points où le trait doit être coupé en courbes distinctes.

    Ce sont les angles vifs, et les bouts des longs segments droits, qui ne doivent pas
    être courbés avec leurs voisins.
    """
    lengths = [hypot(b[0] - a[0], b[1] - a[1]) for a, b in pairwise(points)]
    long_segment = v.text_straight_ratio * median(lengths)
    cuts = set()
    for i in range(1, len(points) - 1):
        (x0, y0), (x1, y1), (x2, y2) = points[i - 1 : i + 2]
        turn = degrees(atan2(y2 - y1, x2 - x1) - atan2(y1 - y0, x1 - x0))
        # Ramène le changement de direction entre -180° et 180°
        turn = (turn + 180) % 360 - 180
        sharp = abs(turn) > v.text_corner_angle
        straight = long_segment < max(lengths[i - 1], lengths[i])
        if sharp or straight:
            cuts.add(i)
    return sorted(cuts)


def smooth_stroke(points: list[tuple[float, float]]) -> Wire:
    """Construit un trait lisse par les points, en gardant vifs les angles marqués."""
    vectors: list[VectorLike] = [Vector(x, y) for x, y in points]
    corners = cut_indices(points)
    # Un trait fermé sans angle (le « o ») est une seule courbe périodique
    if points[0] == points[-1] and len(points) >= PERIODIC_MIN_POINTS and not corners:
        return Wire([Edge.make_spline(vectors[:-1], periodic=True)])
    # Sinon, une courbe entre deux angles consécutifs, ou une droite entre 2 points
    cuts = [0, *corners, len(points) - 1]
    edges = [
        Edge.make_spline(vectors[a : b + 1])
        if b - a > 1
        else Edge.make_line(vectors[a], vectors[b])
        for a, b in pairwise(cuts)
    ]
    return Wire(edges)


def stroke_face(stroke: Wire) -> Face:
    """Épaissit un trait à la largeur de la gravure, bouts arrondis, sans le remplir."""
    half = v.line_width / 2
    face = Face(stroke.offset_2d(half, kind=Kind.ARC))
    # Un trait fermé (le « o ») devient un anneau : on retire l'intérieur
    if stroke.is_closed:
        return (face - Face(stroke.offset_2d(-half, kind=Kind.ARC))).face()
    return face


def label_location() -> Location:
    """
    Retourne la place du label sur l'assemblage.

    Il est plaqué contre la face avant du rabat replié, et centré sur le rivet en
    largeur, entre les fentes verticales, et sur elles en hauteur.
    Il suit le rabat quand celui-ci est ouvert.
    """
    # La carte graduée est entre le rabat et le label
    wrap_front = u.cover_offset + u.min_gap + v.cardboard_thickness + v.paper_thickness
    folded = Location(
        (
            0,
            -wrap_front,
            -v.base_size / 2 + v.base_wrap_slot_v_height,
        ),
    )
    return wrap_fold() * folded


def proposal() -> Compound:
    """Construit le label : le papier et son texte sur la face avant."""
    # Le plan XZ a sa normale vers -Y, vers l'avant : le papier va de y = -épaisseur à 0
    with BuildPart() as paper_builder:
        with BuildSketch(Plane.XZ.offset(v.paper_thickness)):
            insert(label_outline())
        extrude(amount=-v.paper_thickness)
    paper = paper_builder.part
    paper.label = v.proposal_sheet[0]
    paper.color = Color(*v.proposal_sheet[1])

    # Le texte est lu depuis l'avant, tracé d'un trait
    with BuildPart() as text_builder:
        with BuildSketch(Plane.XZ.offset(v.paper_thickness)):
            # Chaque trait est épaissi à la largeur de la gravure, bouts arrondis
            for stroke in label_text():
                insert(stroke_face(stroke))
        extrude(amount=v.paper_thickness / 10)
    text = text_builder.part
    text.label = v.proposal_text[0]
    text.color = Color(*v.proposal_text[1])

    group = Compound(label=v.proposal_group_label, children=[paper, text])
    group.locate(label_location())
    return group
