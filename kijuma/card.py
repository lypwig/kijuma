"""La jauge, en papier fin, en arc de cercle, plaquée contre le rabat."""

from math import acos, atan2, cos, hypot, inf, isclose, radians, sin

from build123d import *

from . import config as c
from . import utils as u
from .base import wrap_fold
from .text import stroke_face, text_strokes

PARTICIPANTS_AMOUNT = sum(c.animated_votes)  # nombre de participants sur la jauge


def card_ears() -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """
    Retourne les 2 excroissances de la jauge, à gauche puis à droite.

    Chacune part de l'arc, à 180° ou 0°, et avance de `card_ear_length` vers l'extérieur :
    ce sont ses deux sommets, le bord de la jauge descend ensuite à la verticale.
    """
    radius, length = u.disc_radius, c.card_ear_length
    return [((side * radius, 0), (side * (radius + length), 0)) for side in (-1, 1)]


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
    Une excroissance de chaque côté s'ajoute à l'arc, à 0° et 180°, et le papier descend de
    là à la verticale.
    """
    ears = card_ears()
    depth = c.card_bottom_depth
    left_ear, right_ear = ears[0][1], ears[1][1]
    corner_left, touch_left, touch_right, corner_right = card_notch()
    with BuildSketch() as sketch:
        with BuildLine():
            arc = CenterArc((0, 0), u.disc_radius, 0, 180)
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
    """Retourne l'écart angulaire entre deux traits, en nombre entier de crans."""
    # N participants font N intervalles, qui doivent tenir dans les 180° des crans
    count = PARTICIPANTS_AMOUNT
    if count < 1 or count > c.teeth_count:
        msg = f"{count} participants ne tiennent pas sur {c.teeth_count} crans"
        raise ValueError(msg)
    return u.notch_step * (c.teeth_count // count)


def tick_angles() -> list[float]:
    """
    Retourne les angles des traits de la graduation, dans l'ordre croissant.

    Chaque trait est sur un cran du disque. Le dernier, celui du 0, est au bout gauche
    (180°) et les suivants avancent vers la droite d'un nombre entier de crans : le trait
    du nombre maximal est donc à 180° moins ce nombre de crans, souvent au-dessus de 0°.
    """
    step, count = tick_step(), PARTICIPANTS_AMOUNT
    return [180 - step * (count - i) for i in range(count + 1)]


def tick_ends(angle: float) -> tuple[tuple[float, float], ...]:
    """Retourne les bouts, intérieur puis extérieur, du trait radial à `angle` degrés."""
    # Les traits rayonnent depuis le rivet, centre de l'arc
    center = 0, 0
    outer = u.disc_radius
    radius = outer - c.card_tick_length, outer
    return tuple(
        (center[0] + r * cos(radians(angle)), center[1] + r * sin(radians(angle)))
        for r in radius
    )


def dial_moves() -> list[tuple[int, float]]:
    """
    Retourne les déplacements successifs des cadrans : (nombre de cadrans, angle en °).

    Les cadrans bougent par groupes, chacun d'autant de traits que de participants de sa
    dernière mention : d'abord le 1er cadran seul, puis les 2 premiers, et ainsi de suite
    jusqu'à tous les cadrans. Les cadrans arrière bougent donc le plus, et le 1er finit sur
    le trait du maximum.
    """
    votes, step = c.animated_votes, tick_step()
    return [(i + 1, votes[i] * step) for i in range(len(votes))]


def dial_angles() -> list[float]:
    """Retourne l'angle final de chaque cadran, de l'arrière à l'avant, en °."""
    moves = dial_moves()
    return [sum(angle for count, angle in moves if i < count) for i in range(len(moves))]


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
    inner = (c.base_wrap_slot_arc_diam + c.base_wrap_slot_width) / 2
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
    return [
        tuple((r * cos(radians(angle)), r * sin(radians(angle))) for r in piece)
        for piece in pieces
    ]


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
    return 2 if PARTICIPANTS_AMOUNT >= c.card_digit_step_from else 1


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
        place = Location((radius * cos(radians(angle)), radius * sin(radians(angle))))
        groups.append(
            [
                stroke.moved(place)
                for stroke in text_strokes(str(number), c.card_digit_size)
            ],
        )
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

    Elle est plaquée contre la face avant du rabat replié, et le trou de son centre est
    centré sur le rivet : son arc épouse ainsi celui du disque des cadrans. Elle suit le
    rabat quand celui-ci est ouvert.
    """
    wrap_front = u.cover_offset + u.min_gap + c.cardboard_thickness
    folded = Location((0, -wrap_front, 0))
    return wrap_fold() * folded


def card() -> Compound:
    """Construit la jauge : le papier et sa graduation sur la face avant."""
    # Le plan XZ a sa normale vers -Y, vers l'avant : le papier va de y = -épaisseur à 0
    with BuildPart() as paper_builder:
        with BuildSketch(Plane.XZ.offset(c.paper_thickness)):
            insert(card_outline())
        extrude(amount=-c.paper_thickness)
    paper = paper_builder.part
    paper.label = c.paper[0]
    paper.color = Color(*c.paper[1])

    # Chaque trait est un petit rectangle, de la largeur de la gravure, et chaque chiffre
    # est tracé d'un trait épaissi à cette largeur
    faces = [
        Face.make_rect(
            hypot(x1 - x0, y1 - y0),
            c.line_width,
            Plane(
                ((x0 + x1) / 2, (y0 + y1) / 2, 0),
                x_dir=(x1 - x0, y1 - y0, 0),
                z_dir=(0, 0, 1),
            ),
        )
        for (x0, y0), (x1, y1) in tick_segments()
    ]
    faces += [stroke_face(stroke) for stroke in card_digits()]
    ticks = u.engrave(faces, Plane.XZ.offset(c.paper_thickness), c.paper_thickness / 10)
    ticks.label = c.engraving[0]
    ticks.color = Color(*c.engraving[1])

    group = Compound(label=c.card_group_label, children=[paper, ticks])
    group.locate(card_location())
    return group
