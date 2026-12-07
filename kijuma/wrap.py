"""Le rabat du présentoir : ses fentes, son texte du dos et la charnière de ses tenons."""

import re
from datetime import date, datetime
from math import hypot, sqrt

from build123d import *

from . import config as c
from . import utils as u
from .card import card_ears
from .flap import TEXT_MARGIN, window_bottom
from .layout import tab_line_start, top_arc_radius
from .text import text_strokes


def wrap_slot_arc() -> Edge:
    """Retourne l'arc de la fente circulaire du rabat, centré vers le haut."""
    return Edge.make_circle(
        c.merit_profile.dipstick_slots.diameter / 2,
        start_angle=0,
        end_angle=180,
    )


def slots_middle() -> float:
    """Retourne la hauteur du milieu des fentes horizontales sur le rabat, sous le rivet."""
    return -c.merit_profile.proposal_slots.y


def slot_edge() -> float:
    """
    Retourne la distance du milieu des fentes horizontales à chacune d'elles.

    C'est la moitié de la hauteur de la feuille de proposition, plus le jeu
    `merit_profile.proposal_slots.gap` entre son bord et la fente.
    """
    return c.accessories.proposal_sheets.height / 2 + c.merit_profile.proposal_slots.gap


def wrap_slot_horizontal(side: int) -> Wire:
    """
    Retourne le trait de la fente horizontale du côté `side` (-1 bas, 1 haut) du libellé.

    La fente n'a pas d'épaisseur : c'est un simple trait de découpe, horizontal, de la
    largeur de `merit_profile.proposal_slots.width`, centré sur le rivet. Au milieu, il fait
    un arc de cercle vers le centre du libellé, de la largeur de
    `merit_profile.proposal_slots.arc_width`, dont le centre est décalé de
    `merit_profile.proposal_slots.arc_offset` vers l'extérieur du trait. Le trait se
    raccorde à l'arc de part et d'autre par un congé, du rayon `construction.fillet.large`.
    Il est donné dans le repère de l'esquisse du rabat.
    """
    slots = c.merit_profile.proposal_slots
    radius = slots.arc_width / 2
    y = slots_middle() + side * slot_edge()
    reach = slots.width / 2
    if slots.arc_offset >= radius:
        message = (
            f"merit_profile.proposal_slots.arc_offset ({slots.arc_offset:.4g}) doit être "
            f"inférieur à la moitié de arc_width ({radius:.4g}) : sinon l'arc ne dépasse "
            "pas du trait"
        )
        raise ValueError(message)
    fillet = c.construction.fillet.large
    offset = slots.arc_offset

    # Chaque congé est un cercle sous le trait, tangent au trait et, de l'extérieur, à l'arc
    # (centré en (0, offset), dans un repère dont l'axe v va vers l'extérieur du trait)
    half = sqrt((radius + fillet) ** 2 - (offset + fillet) ** 2)
    if half >= reach:
        message = (
            f"merit_profile.proposal_slots.arc_width ({2 * radius:.4g}) est trop grand : "
            f"l'arc doit tenir dans la largeur de la fente, soit {2 * reach:.4g} au plus"
        )
        raise ValueError(message)

    def point(x: float, v: float) -> tuple[float, float]:
        return x, y + side * v

    center = Vector(0, offset)
    edges = [Edge.make_line(point(-reach, 0), point(-half, 0))]
    arc_ends = []
    for sign in (-1, 1):
        # Le congé : tangent au trait en (sign * half, 0), puis à l'arc en `touch`
        corner = Vector(sign * half, -fillet)
        touch = center + (corner - center) * (radius / (radius + fillet))
        sides = [(sign * half, 0), (touch.X, touch.Y)]
        start, end = (point(*p) for p in sides)
        arc_ends.append(touch)
        edges.append(u.arc_around(point(corner.X, corner.Y), start, end))
    left, right = arc_ends
    edges.insert(
        2,
        Edge.make_three_point_arc(
            point(left.X, left.Y),
            point(0, offset - radius),
            point(right.X, right.Y),
        ),
    )
    edges.append(Edge.make_line(point(half, 0), point(reach, 0)))
    return Wire(edges)


def wrap_slits() -> list[Wire]:
    """Retourne les traits des fentes horizontales, dans le repère du rabat."""
    return [wrap_slot_horizontal(side) for side in (-1, 1)]


def wrap_arc_slit() -> Wire:
    """
    Retourne le trait de la fente circulaire, dans le repère de l'esquisse du rabat.

    La fente n'a pas d'épaisseur : c'est un simple trait de découpe, l'arc dont chaque bout
    descend à la verticale jusqu'au bas de la jauge (`accessories.dipsticks.bottom_depth`),
    puis part à l'horizontale vers l'extérieur, le long de ce bas, sur la longueur
    `merit_profile.dipstick_slots.tail`, mesurée depuis la verticale, congé compris. Ce
    virage est arrondi d'un congé large, de `construction.fillet.large` au plus la
    profondeur de la jauge.
    """
    arc = wrap_slot_arc()
    bottom = -c.accessories.dipsticks.bottom_depth
    radius = min(c.construction.fillet.large, -bottom)
    # Le bas de la jauge est droit jusqu'à l'arrondi de ses coins, au bord de l'excroissance
    limit = abs(card_ears()[1][1][0]) - c.construction.fillet.large
    tail = c.merit_profile.dipstick_slots.tail
    reach = c.merit_profile.dipstick_slots.diameter / 2 + tail
    edges = [arc]
    for end in (arc.start_point(), arc.end_point()):
        sign = 1 if end.X > 0 else -1
        if limit < reach or tail < radius:
            message = (
                "merit_profile.dipstick_slots.diameter et .tail sont mal réglés : la "
                "fente doit rester sur le bas droit de la jauge, après son congé"
            )
            raise ValueError(message)

        # Le congé tourne vers l'extérieur : son centre est à `radius` du bas et du trait
        center = (end.X + sign * radius, bottom + radius)
        top, low = (end.X, bottom + radius), (end.X + sign * radius, bottom)
        edges += [
            Edge.make_line(end, top),
            u.arc_around(center, top, low),
            Edge.make_line(low, (sign * reach, bottom)),
        ]
    return Wire(edges)


def wrap_cuts() -> list[Wire]:
    """Retourne les traits des fentes du rabat : la circulaire, puis les horizontales."""
    return [wrap_arc_slit(), *wrap_slits()]


def wrap_lines() -> Compound:
    """
    Retourne les fentes du rabat en traits fins, sur les 2 faces du panneau avant.

    Sans épaisseur, elles ne sont pas évidées : ce ne sont que des lignes, pour la vue.
    """
    wires = []
    for offset in (0, -c.materials.cardboard.thickness):
        location = Plane.XZ.offset(offset).location
        wires += [slit.moved(location) for slit in wrap_cuts()]
    return u.painted(Compound(wires), c.assembly.cut.label, c.assembly.cut.color)


def wrap_corner_marks() -> list[Wire]:
    """
    Retourne les traits gravés aux 2 coins du haut de la feuille, sur le rabat.

    Chaque coin est un L de `accessories.proposal_sheets.corner_size` de côté, dont le coin
    est arrondi du rayon `construction.fillet.large`, comme celui de la feuille : il guide
    sa mise en place. Ils sont donnés dans le repère de l'esquisse du rabat.
    """
    sheet = c.accessories.proposal_sheets
    size, radius = sheet.corner_size, c.construction.fillet.large
    if size <= radius:
        message = (
            f"accessories.proposal_sheets.corner_size ({size:.4g}) doit être supérieur au "
            f"rayon des gros arrondis, construction.fillet.large ({radius:.4g})"
        )
        raise ValueError(message)
    middle = slots_middle()
    marks = []
    for sx in (-1, 1):
        for sy in (1,):
            # Le coin de la feuille, et le centre de son arrondi
            x, y = sx * sheet.width / 2, middle + sy * sheet.height / 2
            cx, cy = x - sx * radius, y - sy * radius
            marks.append(
                Wire(
                    [
                        Edge.make_line((x - sx * size, y), (cx, y)),
                        u.arc_around((cx, cy), (cx, y), (x, cy)),
                        Edge.make_line((x, cy), (x, y - sy * size)),
                    ],
                ),
            )
    return marks


def back_text(today: date | None = None) -> str:
    """
    Retourne le texte du dos, d'après le gabarit `merit_profile.back_text.template`.

    Dans le gabarit, `{{variable}}` est remplacé par la valeur du projet : `title` (le nom
    en capitales), `name`, `version`, `date`, `description`, `homepage` ou `url` (la
    page du projet, sans son protocole). Une autre variable est une erreur.
    """
    day = (today or datetime.now().astimezone().date()).strftime(
        c.merit_profile.back_text.date_format,
    )
    info = u.project_info()
    values = {
        "title": info.name.capitalize(),
        "name": info.name,
        "version": info.version,
        "date": day,
        "description": info.description,
        "homepage": info.homepage,
        "url": info.homepage.split("://")[-1].rstrip("/"),
    }

    def value(match: re.Match[str]) -> str:
        key = match[1]
        if key not in values:
            known = ", ".join(sorted(values))
            message = f"Variable inconnue '{key}' dans le gabarit (connues : {known})"
            raise ValueError(message)
        return values[key]

    return re.sub(r"\{\{\s*(\w+)\s*\}\}", value, c.merit_profile.back_text.template)


def back_strokes() -> list[Wire]:
    """
    Retourne les traits du texte du dos, tel qu'on le lit de l'extérieur, derrière.

    Le texte est horizontal, centré sur l'axe du présentoir, et son milieu est à
    `merit_profile.back_text.y` au-dessus du rivet. Il est donné dans le
    repère de la face arrière : x vers la droite et y vers le haut, vus de derrière.
    """
    size, spacing = c.merit_profile.back_text.size, c.merit_profile.back_text.spacing
    shift = Location((0, c.merit_profile.back_text.y, 0))
    strokes = [stroke.moved(shift) for stroke in text_strokes(back_text(), size, spacing)]

    # Il doit tenir dans le panneau arrière, sous l'arc du haut
    limit = top_arc_radius() - c.construction.fillet.large
    if any(hypot(v.X, v.Y) > limit for stroke in strokes for v in stroke.vertices()):
        message = (
            "Le texte du dos est trop grand : il dépasse du haut du panneau arrière, "
            "réduisez `merit_profile.back_text.y` ou sa taille"
        )
        raise ValueError(message)

    # Et rester sous la fenêtre du rabat, qui le couperait
    flap = c.merit_profile.flap
    bottom = window_bottom() - TEXT_MARGIN
    if any(
        abs(v.X) < flap.width / 2 + TEXT_MARGIN and bottom < v.Y
        for stroke in strokes
        for v in stroke.vertices()
    ):
        message = (
            "Le texte du dos touche la fenêtre du rabat : "
            "baissez `merit_profile.back_text.y` ou réduisez sa taille"
        )
        raise ValueError(message)
    return strokes


def back_outer_plane() -> Plane:
    """Retourne la face extérieure du panneau arrière : x et y comme vus de derrière."""
    return Plane(
        (0, u.base_back, 0),
        x_dir=(-1, 0, 0),
        z_dir=(0, 1, 0),
    )


def back_sheet_strokes() -> list[Wire]:
    """
    Retourne les traits du texte du dos, dans le repère de la tôle.

    Le texte est lu de l'extérieur, et la tôle est dessinée vue de devant : il y est donc
    retourné de gauche à droite.
    """
    return [stroke.mirror(Plane.YZ) for stroke in back_strokes()]


def stand_engraving() -> Compound:
    """
    Construit la gravure du présentoir, d'un seul tenant.

    Elle réunit le texte, sur la face extérieure du dos, et les coins de la feuille de
    proposition, sur la face avant du rabat.
    """
    lines = [
        *(w.moved(Location(back_outer_plane())) for w in back_strokes()),
        *(w.moved(Location(Plane.XZ)) for w in wrap_corner_marks()),
    ]
    return u.painted(
        Compound(lines),
        c.assembly.engraving.label,
        c.assembly.engraving.color,
    )


def wrap_arc_start() -> tuple[float, float]:
    """Retourne le haut de l'arc du rabat : où la découpe en V rejoint le cercle."""
    # Le bord gauche de la découpe en V, qui part du rivet, est prolongé jusqu'au cercle de
    # la gravure des cadrans, de rayon `tab_base_radius`
    return u.polar_point(u.tab_base_radius, 180 - u.travel_margin)


def wrap_tab_direction() -> tuple[float, float]:
    """Retourne la direction unitaire du bord oblique : le trait du dernier cadran."""
    x, y = tab_line_start()
    return x / hypot(x, y), y / hypot(x, y)
