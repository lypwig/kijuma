"""La jauge, en papier fin, en arc de cercle, plaquée contre le rabat."""

import sys
from collections.abc import Generator
from contextlib import contextmanager
from math import acos, atan2, cos, hypot, inf, isclose, radians, sin
from unittest.mock import patch

from build123d import *

from . import config as c
from . import utils as u
from .text import text_strokes

PARTICIPANTS_AMOUNT = sum(c.animated_votes)  # nombre de participants sur la jauge


def parse_participants(text: str) -> list[int]:
    """
    Retourne les nombres de participants d'un texte, comme une plage d'impression.

    Les valeurs sont séparées par des virgules, et une plage s'écrit avec un tiret :
    "5,10-12,25" donne 5, 10, 11, 12 et 25. Lève ValueError si le texte est invalide.
    """
    counts: list[int] = []
    for raw in text.split(","):
        part = raw.strip()
        if not part:
            continue
        first, dash, last = part.partition("-")
        try:
            start, end = int(first), int(last) if dash else int(first)
        except ValueError:
            msg = f"nombre de participants invalide : {part!r}"
            raise ValueError(msg) from None
        if not 0 < start <= end:
            msg = f"plage de participants invalide : {part!r}"
            raise ValueError(msg)
        counts += range(start, end + 1)
    return counts


def card_counts() -> list[int]:
    """Retourne les nombres de participants de `card_participants`, un par jauge."""
    return parse_participants(c.card_participants) or [PARTICIPANTS_AMOUNT]


@contextmanager
def participants(count: int) -> Generator[None]:
    """Fait lire `count` participants à la jauge, le temps du bloc."""
    with patch.object(sys.modules[__name__], "PARTICIPANTS_AMOUNT", count):
        yield


def card_ears() -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """
    Retourne les 2 excroissances de la jauge, à gauche puis à droite.

    Chacune part de l'arc, là où les bords inclinés de la découpe en V du panneau avant le
    rejoignent (à `travel_margin` au-dessus de l'horizontale), et avance de
    `card_ear_length` vers l'extérieur, en suivant ce bord : ce sont ses deux sommets, le
    bord de la jauge descend ensuite à la verticale.
    """
    radius, length = u.disc_radius, c.card_ear_length
    angles = u.travel_margin, 180 - u.travel_margin
    return [
        (u.polar_point(radius, angle), u.polar_point(radius + length, angle))
        for angle in reversed(angles)
    ]


def card_notch() -> list[tuple[float, float]]:
    """
    Retourne les points de l'encoche, de gauche à droite.

    Ce sont le coin du bas puis le point de tangente au trou du rivet, à gauche, et leurs
    symétriques à droite.

    L'encoche s'élargit du rivet jusqu'à `card_notch_width`, au bas de la jauge. Ses côtés
    sont les tangentes du trou, et non des droites qui partent de son centre.
    """
    depth, half, radius = c.card_bottom_depth, c.card_notch_width / 2, c.rivet_diam / 2

    # La tangente du côté droit touche le trou à l'angle du coin, élargi de l'écart acos
    angle = atan2(-depth, half) + acos(radius / hypot(half, depth))
    touch = radius * cos(angle), radius * sin(angle)
    return [(-half, -depth), (-touch[0], touch[1]), touch, (half, -depth)]


def card_outline() -> Face:
    """
    Construit le contour de la jauge : un demi-disque, des bords verticaux et un bas droit.

    Le bas est entaillé d'un triangle, dont les côtés sont les tangentes du trou du rivet.
    Une excroissance de chaque côté prolonge l'arc le long du bord incliné de la découpe en
    V du panneau avant, et le papier descend de là à la verticale.
    """
    ears = card_ears()
    depth = c.card_bottom_depth
    left_ear, right_ear = ears[0][1], ears[1][1]
    corner_left, touch_left, touch_right, corner_right = card_notch()
    with BuildSketch() as sketch:
        with BuildLine():
            arc = CenterArc(
                (0, 0),
                u.disc_radius,
                u.travel_margin,
                180 - 2 * u.travel_margin,
            )
            Polyline(
                arc @ 1,
                left_ear,
                (left_ear[0], -depth),
                corner_left,
                touch_left,
            )

            # Le trou du rivet est contourné par le haut, entre les deux tangentes
            ThreePointArc(touch_left, (0, c.rivet_diam / 2), touch_right)
            Polyline(
                touch_right,
                corner_right,
                (right_ear[0], -depth),
                right_ear,
                arc @ 0,
            )
        make_face()

        # Les excroissances sont petites : leurs deux angles ont un arrondi léger
        ear_points = [point for ear in ears for point in ear]
        corners = [corner_left, corner_right, (left_ear[0], -depth), (right_ear[0], -depth)]
        fillet(u.point_vertices(sketch.vertices(), corners), c.fillet)
        fillet(u.point_vertices(sketch.vertices(), ear_points), c.light_fillet)
    return sketch.sketch.face()


def tick_step() -> float:
    """Retourne l'écart angulaire entre deux traits."""
    # N participants font N intervalles, qui se partagent toute la course des cadrans
    count = PARTICIPANTS_AMOUNT
    if count < 1:
        msg = f"{count} participants : il en faut au moins un"
        raise ValueError(msg)
    return c.dial_travel / count


def tick_angles() -> list[float]:
    """
    Retourne les angles des traits de la graduation, dans l'ordre croissant.

    Les traits sont à pas égaux sur toute la course des cadrans, quel que soit le nombre
    de participants : le dernier, celui du 0, est au bout gauche (`rest_angle`) et le
    premier, celui du nombre maximal, au bout droit (`travel_margin`).
    """
    step, count = tick_step(), PARTICIPANTS_AMOUNT
    return [u.rest_angle - step * (count - i) for i in range(count + 1)]


def tick_ends(angle: float) -> tuple[tuple[float, float], ...]:
    """Retourne les bouts, intérieur puis extérieur, du trait radial à `angle` degrés."""
    # Les traits rayonnent depuis le rivet, centre de l'arc
    outer = u.disc_radius
    return tuple(u.polar_point(r, angle) for r in (outer - c.card_tick_length, outer))


def long_angles() -> list[float]:
    """Retourne les angles des trois grands traits : le maximum, la médiane, le minimum."""
    # Les traits sont à pas égaux : la médiane est à mi-chemin entre le 0 et le maximum,
    # donc entre deux traits quand le maximum est impair
    angles = tick_angles()
    return [angles[0], (angles[0] + angles[-1]) / 2, angles[-1]]


def radial_span(
    angle: float,
    box: BoundBox,
    clearance: float,
) -> tuple[float, float] | None:
    """Retourne les rayons entre lesquels le rayon à `angle` traverse la boîte élargie."""
    low, high = -inf, inf
    for direction, lower, upper in (
        (cos(radians(angle)), box.min.X, box.max.X),
        (sin(radians(angle)), box.min.Y, box.max.Y),
    ):
        near, far = lower - clearance, upper + clearance
        if isclose(direction, 0, abs_tol=1e-9):
            if not near <= 0 <= far:
                return None
            continue
        bounds = sorted((near / direction, far / direction))
        low, high = max(low, bounds[0]), min(high, bounds[1])
    return (low, high) if low < high else None


def long_tick_ends(angle: float) -> list[tuple[tuple[float, float], ...]]:
    """
    Retourne les morceaux du grand trait radial à `angle` degrés, qui évitent les chiffres.

    Le trait va du bord de la jauge à la fente circulaire. Là où il passerait sur un
    chiffre, il s'interrompt, avec un peu de jeu autour du chiffre, au lieu de le barrer.
    """
    inner = c.base_wrap_slot_arc_diam / 2
    outer = u.disc_radius
    spans = [
        span
        for group in digit_groups()
        if (span := radial_span(angle, Compound(group).bounding_box(), c.card_digit_gap))
        # Un trait qui effleure seulement le coin de la boîte d'un chiffre ne le barre pas :
        # on ne l'interrompt pas, pour éviter une coupure de moins de 2 fois le jeu
        and span[1] - span[0] >= 2 * c.card_digit_gap
    ]

    # On retire de [inner, outer] chaque intervalle occupé par un chiffre, en descendant
    pieces, top = [], outer
    for low, high in sorted(spans, key=lambda s: -s[1]):
        if high < top and top - max(high, inner) > c.line_width:
            pieces.append((max(high, inner), top))
        top = min(top, low)
    if top - inner > c.line_width:
        pieces.append((inner, top))
    return [tuple(u.polar_point(r, angle) for r in piece) for piece in pieces]


def tick_segments() -> list[tuple[tuple[float, float], ...]]:
    """Retourne les bouts de chaque segment de la graduation, traits et grands traits."""
    longs = long_angles()
    segments = [
        tick_ends(angle)
        for angle in tick_angles()
        if not any(isclose(angle, long) for long in longs)
    ]
    for angle in longs:
        segments += long_tick_ends(angle)
    return segments


def card_ticks() -> list[Wire]:
    """Construit les traits de la graduation, à graver, placés comme le contour."""
    return [Wire([Edge.make_line(*ends)]) for ends in tick_segments()]


def digit_step() -> int:
    """Retourne l'écart entre deux chiffres gravés : 2 si les participants sont nombreux."""
    return 2 if c.card_digit_step_from <= PARTICIPANTS_AMOUNT else 1


def digit_groups() -> list[list[Wire]]:
    """
    Construit les traits de chaque chiffre gravé, de la droite vers la gauche.

    Chacun est au bout intérieur de son trait, centré dans son axe, à l'endroit. Quand
    les participants sont nombreux, un chiffre sur 2 est gravé, en commençant par le 0.
    Si le nombre maximal est alors impair, il est quand même gravé, à la place du nombre
    pair suivant, où le trait n'existe pas.
    """
    inner = u.disc_radius - c.card_tick_length
    radius = inner - c.card_digit_gap - c.card_digit_size / 2
    count, step = PARTICIPANTS_AMOUNT, digit_step()
    numbered = [(count - i, angle) for i, angle in enumerate(tick_angles())]
    shown = [(number, angle) for number, angle in numbered if number % step == 0]

    # Le nombre pair suivant le maximal serait un pas plus loin que le trait du maximal
    if count % step:
        shown.insert(0, (count, numbered[0][1] - tick_step()))
    groups = []
    for number, angle in shown:
        place = Location(u.polar_point(radius, angle))
        strokes = text_strokes(str(number), c.card_digit_size)
        groups.append([stroke.moved(place) for stroke in strokes])
    return groups


def card_digits() -> list[Wire]:
    """
    Construit les chiffres de la graduation, à graver, placés comme le contour.

    Ils se lisent de gauche à droite : 0 au bout du trait de gauche, jusqu'au dernier à
    droite.
    """
    return [stroke for group in digit_groups() for stroke in group]


def card_location() -> Location:
    """
    Retourne la place de la jauge sur l'assemblage.

    Elle est plaquée contre la face avant du rabat, qui est à y = 0, et le trou de son
    centre est centré sur le rivet : son arc épouse ainsi celui du disque des cadrans.
    """
    return Location()


def card(count: int | None = None) -> Compound:
    """Construit la jauge : le papier et sa graduation sur la face avant."""
    # Sans `count`, la jauge est celle de `PARTICIPANTS_AMOUNT`
    with participants(PARTICIPANTS_AMOUNT if count is None else count):
        paper = u.paper_sheet(card_outline())

        # Chaque trait et chaque chiffre est une ligne seule, sans épaisseur
        marks = [*card_ticks(), *card_digits()]
    ticks = u.engrave(marks, Plane.XZ.offset(u.PAPER_THICKNESS))

    group = Compound(label=c.card_group_label, children=[paper, ticks])
    group.locate(card_location())
    return group


def card_width() -> float:
    """Retourne la largeur de la jauge, excroissances comprises."""
    return card_outline().bounding_box().size.X


def floor_card(count: int, rank: int, right: float) -> Compound:
    """
    Construit la jauge de `count` participants posée à plat au sol, du côté du présentoir.

    Son bord gauche est à `right`, et les jauges du rang `rank` (de 0) se suivent vers
    l'arrière, `card_floor_gap` entre elles, la 1ère partant du plan avant du présentoir.
    Elle se lit d'en haut, depuis l'avant.
    """
    group = card(count)
    group.label = f"{c.card_group_label} {count}"
    box = card_outline().bounding_box()

    # Tourner de -90° autour de X couche la jauge : sa face avant est vers le haut, et son
    # haut vers l'arrière. Elle repose sur le sol, au niveau du bas du présentoir.
    x = right - box.size.X / 2
    y = -box.min.Y + rank * (box.size.Y + c.card_floor_gap)
    group.locate(Location((x, y, -u.base_half_width), (-90, 0, 0)))
    return group
