"""Le texte gravé d'un seul trait, avec une police Hershey, et son épaississement en 3D."""

from functools import cache
from itertools import combinations, pairwise
from math import atan2, degrees, hypot
from statistics import median

from build123d import *
from HersheyFonts import HersheyFonts

from . import config as c

EPSILON = 1e-9  # tolérance des calculs de croisement
MIN_LOOP_POINTS = 2  # points au-delà desquels un retour sur un point referme une boucle
PERIODIC_MIN_POINTS = 4  # points minimum d'une courbe fermée : 3 distincts, plus le retour
TEXT_CORNER_ANGLE = 50  # changement de direction d'un angle vif du texte, en °
TEXT_STRAIGHT_RATIO = 2.5  # longueur, en fois la médiane, d'un segment qui reste droit
MAX_SPLIT_DEPTH = 6  # coupes successives d'un trait dont l'épaississement échoue


@cache
def load_font(name: str) -> HersheyFonts:
    """Charge la police Hershey `name`, une seule fois : sa lecture dure environ 1 s."""
    font = HersheyFonts()
    font.load_default_font(name)
    return font


def text_strokes(text: str, size: float) -> list[Wire]:
    """Construit les traits de `text`, d'une seule ligne, centrés sur l'origine."""
    font = load_font(c.text_font)
    font.normalize_rendering(size)

    # La police donne des segments : on enchaîne ceux qui se suivent en un seul trait
    strokes: list[list[tuple[float, float]]] = []
    for start, end in font.lines_for_text(text):
        if strokes and strokes[-1][-1] == start:
            strokes[-1].append(end)
        else:
            strokes.append([start, end])

    # Un trait qui se croise (le « 8 ») ou repasse sur un de ses points (le « e », le « 6 »)
    # est coupé à cet endroit, car une ligne qui se touche ne peut pas être épaissie
    strokes = [add_crossings(stroke) for stroke in strokes]
    strokes = [part for stroke in strokes for part in split_at_revisits(stroke)]
    points = [p for stroke in strokes for p in stroke]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    center = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return [
        smooth_stroke([(x - center[0], y - center[1]) for x, y in stroke])
        for stroke in strokes
    ]


def crossing(
    a: tuple[tuple[float, float], tuple[float, float]],
    b: tuple[tuple[float, float], tuple[float, float]],
) -> tuple[float, float] | None:
    """Retourne le point où deux segments se croisent en leur milieu, sinon `None`."""
    (x0, y0), (x1, y1) = a
    (x2, y2), (x3, y3) = b
    det = (x1 - x0) * (y3 - y2) - (y1 - y0) * (x3 - x2)
    if abs(det) < EPSILON:
        return None
    along = ((x2 - x0) * (y3 - y2) - (y2 - y0) * (x3 - x2)) / det
    other = ((x2 - x0) * (y1 - y0) - (y2 - y0) * (x1 - x0)) / det
    if EPSILON < along < 1 - EPSILON and EPSILON < other < 1 - EPSILON:
        return x0 + along * (x1 - x0), y0 + along * (y1 - y0)
    return None


def add_crossings(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Ajoute un point à chaque endroit où le trait se croise lui-même (le « 8 »)."""
    points = list(points)
    found = True
    while found:
        found = False
        segments = list(pairwise(points))
        for i, j in combinations(range(len(segments)), 2):
            point = crossing(segments[i], segments[j]) if j > i + 1 else None
            if point:
                # Le plus loin d'abord, pour ne pas décaler l'autre indice
                points.insert(j + 1, point)
                points.insert(i + 1, point)
                found = True
                break
    return points


def split_at_revisits(
    points: list[tuple[float, float]],
) -> list[list[tuple[float, float]]]:
    """
    Coupe le trait à chaque point où il repasse sur un point déjà parcouru.

    Le morceau d'avant, la boucle fermée, et la suite deviennent trois traits distincts :
    une ligne qui se touche ne peut pas être épaissie.
    """
    parts = [[points[0]]]
    for point in points[1:]:
        part = parts[-1]
        part.append(point)
        if len(part) > MIN_LOOP_POINTS and point in part[:-1]:
            start = part.index(point)
            if start:
                parts[-1:] = [part[: start + 1], part[start:]]
            parts.append([point])
    return [part for part in parts if len(part) > 1]


def cut_indices(points: list[tuple[float, float]]) -> list[int]:
    """
    Retourne les indices des points où le trait doit être coupé en courbes distinctes.

    Ce sont les angles vifs, et les bouts des longs segments droits, qui ne doivent pas
    être courbés avec leurs voisins.
    """
    lengths = [hypot(b[0] - a[0], b[1] - a[1]) for a, b in pairwise(points)]
    long_segment = TEXT_STRAIGHT_RATIO * median(lengths)
    cuts = set()
    for i in range(1, len(points) - 1):
        (x0, y0), (x1, y1), (x2, y2) = points[i - 1 : i + 2]
        turn = degrees(atan2(y2 - y1, x2 - x1) - atan2(y1 - y0, x1 - x0))
        # Ramène le changement de direction entre -180° et 180°
        turn = (turn + 180) % 360 - 180
        sharp = abs(turn) > TEXT_CORNER_ANGLE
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


def thick_pieces(stroke: Wire, half: float, depth: int = 0) -> list[Face]:
    """
    Épaissit le trait en le coupant en deux, récursivement, là où l'épaississement échoue.

    Le calcul du décalage échoue de façon capricieuse sur les longues courbes presque
    fermées (le ventre du « 5 »), alors que leurs moitiés passent. Les morceaux se
    recouvrent par leurs bouts arrondis, il suffit de les fusionner.
    """
    try:
        return [Face(stroke.offset_2d(half, kind=Kind.ARC))]
    except RuntimeError:
        edges = stroke.edges()
        if depth >= MAX_SPLIT_DEPTH:
            raise
        if len(edges) > 1:
            middle = len(edges) // 2
            halves = [Wire(edges[:middle]), Wire(edges[middle:])]
        else:
            halves = [Wire([edges[0].trim(0, 0.5)]), Wire([edges[0].trim(0.5, 1)])]
        return [face for part in halves for face in thick_pieces(part, half, depth + 1)]


def stroke_face(stroke: Wire) -> Face:
    """Épaissit un trait à la largeur de la gravure, bouts arrondis, sans le remplir."""
    half = c.line_width / 2
    pieces = thick_pieces(stroke, half)
    face = pieces[0].fuse(*pieces[1:]).clean().face() if len(pieces) > 1 else pieces[0]

    # Un trait fermé (le « o ») devient un anneau : on retire l'intérieur
    if stroke.is_closed:
        try:
            return (face - Face(stroke.offset_2d(-half, kind=Kind.ARC))).face()
        except (RuntimeError, ValueError):
            # Trop petit pour avoir un intérieur (le point du « i ») : il reste plein
            return face
    return face
