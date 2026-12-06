"""Le rabat du présentoir : ses fentes, son texte du dos et la charnière de ses tenons."""

import re
from datetime import date, datetime
from math import hypot, sqrt

from build123d import *

from . import config as c
from . import utils as u
from .layout import tab_line_start, top_arc_radius
from .text import text_strokes


def wrap_slot_arc() -> Edge:
    """Retourne l'arc de la fente circulaire du rabat, centré vers le haut."""
    return Edge.make_circle(
        c.merit_profile.dipstick_slots.diameter / 2,
        start_angle=0,
        end_angle=180,
    )


def wrap_slot_height() -> float:
    """Retourne la hauteur de l'axe d'une fente verticale : celle du libellé."""
    return c.accessories.proposal_sheets.height


def wrap_slot_vertical(side: int) -> Wire:
    """
    Retourne le trait de la fente verticale du côté `side` (-1 gauche, 1 droite) du rabat.

    La fente n'a pas d'épaisseur : c'est un simple trait de découpe, vertical, dont chaque
    bout se recourbe d'un quart de cercle, du rayon `construction.fillet.large`, vers le
    centre, puis se prolonge de `merit_profile.proposal_slots.tail` à l'horizontale. Il a
    la hauteur de `wrap_slot_height()`. Il est donné dans le repère de l'esquisse du rabat.
    """
    radius = c.construction.fillet.large
    x = side * c.merit_profile.proposal_slots.spacing / 2
    middle = -u.base_half + c.merit_profile.proposal_slots.height
    reach = wrap_slot_height() / 2 - radius
    inward = -side
    edges = [Edge.make_line((x, middle - reach), (x, middle + reach))]
    for sign in (-1, 1):
        z = middle + sign * reach

        # Le milieu du quart de cercle : à 45° du centre de l'arc
        offset = radius * (1 - sqrt(0.5))
        edges.append(
            Edge.make_three_point_arc(
                (x, z),
                (x + inward * offset, z + sign * radius * sqrt(0.5)),
                (x + inward * radius, z + sign * radius),
            ),
        )
        end = x + inward * (radius + c.merit_profile.proposal_slots.tail)
        edges.append(
            Edge.make_line(
                (x + inward * radius, z + sign * radius),
                (end, z + sign * radius),
            ),
        )
    return Wire(edges)


def wrap_slits() -> list[Wire]:
    """Retourne les traits des fentes verticales, dans le repère de l'esquisse du rabat."""
    return [wrap_slot_vertical(side) for side in (-1, 1)]


def wrap_arc_slit() -> Wire:
    """
    Retourne le trait de la fente circulaire, dans le repère de l'esquisse du rabat.

    La fente n'a pas d'épaisseur : c'est un simple trait de découpe, l'arc dont chaque bout
    se prolonge à la verticale vers le bas de `merit_profile.dipstick_slots.tail`.
    """
    arc = wrap_slot_arc()
    down = Vector(0, -c.merit_profile.dipstick_slots.tail, 0)
    tails = [
        Edge.make_line(end, end + down) for end in (arc.start_point(), arc.end_point())
    ]
    return Wire([arc, *tails])


def wrap_cuts() -> list[Wire]:
    """Retourne les traits des fentes du rabat : la circulaire, puis les verticales."""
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
    `merit_profile.back_text.height` au-dessus de l'axe des cadrans. Il est donné dans le
    repère de la face arrière : x vers la droite et y vers le haut, vus de derrière.
    """
    size, spacing = c.merit_profile.back_text.size, c.merit_profile.back_text.spacing
    shift = Location((0, c.merit_profile.back_text.height, 0))
    strokes = [stroke.moved(shift) for stroke in text_strokes(back_text(), size, spacing)]

    # Il doit tenir dans le panneau arrière, sous l'arc du haut
    limit = top_arc_radius() - c.construction.fillet.large
    if any(hypot(v.X, v.Y) > limit for stroke in strokes for v in stroke.vertices()):
        message = (
            "Le texte du dos est trop grand : il dépasse du haut du panneau arrière, "
            "réduisez `merit_profile.back_text.height` ou sa taille"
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
    """Construit la gravure du présentoir : le texte, sur la face extérieure du dos."""
    return u.engrave(back_strokes(), back_outer_plane())


def wrap_arc_start() -> tuple[float, float]:
    """Retourne le haut de l'arc du rabat : où la découpe en V rejoint le cercle."""
    # Le bord gauche de la découpe en V, qui part du rivet, est prolongé jusqu'au cercle de
    # la gravure des cadrans, de rayon `tab_base_radius`
    return u.polar_point(u.tab_base_radius, 180 - u.travel_margin)


def wrap_tab_direction() -> tuple[float, float]:
    """Retourne la direction unitaire du trait de gravure du dernier cadran, radial."""
    x, y = tab_line_start()
    return x / hypot(x, y), y / hypot(x, y)


def wrap_tab_out() -> tuple[float, float]:
    """Retourne la direction unitaire, perpendiculaire à la découpe, vers le vide."""
    dx, dy = wrap_tab_direction()
    return dy, -dx


def wrap_tab_gap() -> float:
    """Retourne l'écart de la charnière du tenon gauche à la découpe oblique."""
    # Le tenon est déplacé parallèlement à la découpe, dans la matière : son bord est à
    # `left_offset` d'elle, et la charnière, derrière, de l'arrondi du pli et de l'épaisseur
    return (
        c.merit_profile.strip.left_offset
        + c.construction.bend.radius
        + c.materials.cardboard.thickness
    )


def wrap_hinge_point(along: float) -> tuple[float, float]:
    """Retourne le point de la droite de la charnière à `along` du pied du rivet."""
    (dx, dy), (nx, ny), gap = wrap_tab_direction(), wrap_tab_out(), wrap_tab_gap()
    return along * dx - gap * nx, along * dy - gap * ny


def wrap_tab_limits() -> tuple[float, float]:
    """Retourne où la droite de la charnière sort du cadran, et où elle rejoint le côté."""
    # Mesurés depuis le pied du rivet sur la droite, qui est à `gap` du rivet
    (dx, dy), (nx, ny), gap = wrap_tab_direction(), wrap_tab_out(), wrap_tab_gap()
    half = u.base_half
    near = sqrt(u.dial_radius**2 - gap**2)
    far = min(
        (-half + gap * n) / d
        for d, n in ((dx, nx), (dy, ny))
        if d < -1e-9  # noqa: PLR2004
    )
    return near, far


def wrap_tab_hinge() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les bouts de la charnière du tenon gauche."""
    # La place disponible va du bord du cadran au côté du présentoir : le tenon est centré
    # dans cet espace, sans toucher le cadran
    near, far = wrap_tab_limits()
    width = c.merit_profile.strip.left_width
    start = near + max(0, far - near - width) / 2
    return wrap_hinge_point(start), wrap_hinge_point(start + width)


def wrap_tab_edge() -> tuple[tuple[float, float], tuple[float, float]]:
    """Retourne les bouts du tenon gauche, sur son bord radial."""
    # La charnière est de `rayon + épaisseur` en retrait du bord radial, l'arrondi du pli
    # et le mur du tenon étant au-delà de la charnière, côté vide
    shift = c.construction.bend.radius + c.materials.cardboard.thickness
    nx, ny = wrap_tab_out()
    (x1, y1), (x2, y2) = wrap_tab_hinge()
    return (x1 + shift * nx, y1 + shift * ny), (x2 + shift * nx, y2 + shift * ny)


def wrap_band_start() -> tuple[float, float]:
    """Retourne le bout de la bande recouverte : où la charnière sort du cadran."""
    return wrap_hinge_point(wrap_tab_limits()[0])
