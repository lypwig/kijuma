"""La carte graduée, en papier fin, en arc de cercle, plaquée contre le rabat."""

from math import atan2, cos, degrees, hypot, inf, isclose, radians, sin

from build123d import *

from . import utils as u
from . import values as v
from .base import wrap_fold
from .text import stroke_face, text_strokes


def card_outline() -> Face:
    """Construit le contour de la carte, un secteur de disque entaillé en son centre."""
    start, end = arc_limits()
    with BuildSketch() as sketch:
        with BuildLine():
            arc = CenterArc((0, 0), u.disc_radius, start, end - start)
            Polyline(arc @ 1, (0, 0), arc @ 0)
        make_face()
        Circle(v.rivet_diam / 2, mode=Mode.SUBTRACT)
        fillet(sketch.vertices(), v.fillet)
    return sketch.sketch.face()


def arc_limits() -> tuple[float, float]:
    """Retourne les angles de début et de fin de l'arc, centré vers le haut."""
    half = v.base_wrap_slot_arc_angle / 2
    return 90 - half, 90 + half


def tick_step() -> float:
    """Retourne l'écart angulaire entre deux traits, en nombre entier de crans."""
    # N participants font N intervalles, qui doivent tenir dans les 180° des crans
    count = v.participants_amount
    if count < 1 or count > v.notch_count:
        msg = f"{count} participants ne tiennent pas sur {v.notch_count} crans"
        raise ValueError(msg)
    return u.notch_step * (v.notch_count // count)


def tick_angles() -> list[float]:
    """
    Retourne les angles des traits de la graduation, dans l'ordre croissant.

    Chaque trait est sur un cran du disque. Le dernier, celui du 0, est au bout gauche
    (180°) et les suivants avancent vers la droite d'un nombre entier de crans : le trait
    du nombre maximal est donc à 180° moins ce nombre de crans, souvent au-dessus de 0°.
    """
    step, count = tick_step(), v.participants_amount
    return [180 - step * (count - i) for i in range(count + 1)]


def tick_ends(angle: float) -> tuple[tuple[float, float], ...]:
    """Retourne les bouts, intérieur puis extérieur, du trait radial à `angle` degrés."""
    # Les traits rayonnent depuis le rivet, centre de l'arc
    center = 0, 0
    outer = u.disc_radius - v.card_tick_margin
    radius = outer - v.card_tick_length, outer
    return tuple(
        (center[0] + r * cos(radians(angle)), center[1] + r * sin(radians(angle)))
        for r in radius
    )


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

    Le trait va du bord de la carte à la fente circulaire. Là où il passerait sur un
    chiffre, il s'interrompt, avec un peu de jeu autour du chiffre, au lieu de le barrer.
    """
    inner = (v.base_wrap_slot_arc_diam + v.base_wrap_slot_width) / 2
    outer = u.disc_radius - v.card_tick_margin
    spans = [
        span
        for group in digit_groups()
        if (span := radial_span(angle, Compound(group).bounding_box(), v.card_digit_gap))
        # Un trait qui effleure seulement le coin de la boîte d'un chiffre ne le barre pas :
        # on ne l'interrompt pas, pour éviter une coupure de moins de 2 fois le jeu
        and span[1] - span[0] >= 2 * v.card_digit_gap
    ]
    # On retire de [inner, outer] chaque intervalle occupé par un chiffre, en descendant
    pieces, top = [], outer
    for low, high in sorted(spans, key=lambda s: -s[1]):
        if high < top and top - max(high, inner) > v.line_width:
            pieces.append((max(high, inner), top))
        top = min(top, low)
    if top - inner > v.line_width:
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
    return 2 if v.participants_amount >= v.card_digit_step_from else 1


def digit_groups() -> list[list[Wire]]:
    """
    Construit les traits de chaque chiffre gravé, de la droite vers la gauche.

    Chacun est au bout intérieur de son trait, centré dans son axe, à l'endroit. Quand
    les participants sont nombreux, un chiffre sur 2 est gravé, en commençant par le 0.
    Si le nombre maximal est alors impair, il est quand même gravé, à la place du nombre
    pair suivant, où le trait n'existe pas.
    """
    inner = u.disc_radius - v.card_tick_margin - v.card_tick_length
    radius = inner - v.card_digit_gap - v.card_digit_size / 2
    count, step = v.participants_amount, digit_step()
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
                for stroke in text_strokes(str(number), v.card_digit_size)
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
    Retourne la place de la carte sur l'assemblage.

    Elle est plaquée contre la face avant du rabat replié, et le trou de son centre est
    centré sur le rivet : son arc épouse ainsi celui du disque des cadrans. Elle suit le
    rabat quand celui-ci est ouvert.
    """
    wrap_front = u.cover_offset + u.min_gap + v.cardboard_thickness
    folded = Location((0, -wrap_front, 0))
    return wrap_fold() * folded


def card() -> Compound:
    """Construit la carte graduée : le papier et sa graduation sur la face avant."""
    # Le plan XZ a sa normale vers -Y, vers l'avant : le papier va de y = -épaisseur à 0
    with BuildPart() as paper_builder:
        with BuildSketch(Plane.XZ.offset(v.paper_thickness)):
            insert(card_outline())
        extrude(amount=-v.paper_thickness)
    paper = paper_builder.part
    paper.label = v.card[0]
    paper.color = Color(*v.card[1])

    # Chaque trait est un petit rectangle, de la largeur de la gravure, et chaque chiffre
    # est tracé d'un trait épaissi à cette largeur
    with BuildPart() as ticks_builder:
        with BuildSketch(Plane.XZ.offset(v.paper_thickness)):
            for (x0, y0), (x1, y1) in tick_segments():
                with Locations(((x0 + x1) / 2, (y0 + y1) / 2)):
                    Rectangle(
                        hypot(x1 - x0, y1 - y0),
                        v.line_width,
                        rotation=degrees(atan2(y1 - y0, x1 - x0)),
                    )
            for stroke in card_digits():
                insert(stroke_face(stroke))
        extrude(amount=v.paper_thickness / 10)
    ticks = ticks_builder.part
    ticks.label = v.card_ticks[0]
    ticks.color = Color(*v.card_ticks[1])

    group = Compound(label=v.card_group_label, children=[paper, ticks])
    group.locate(card_location())
    return group
