"""Le pied et la cale du présentoir : plis, découpes et texte gravé sous le pied."""

import re
from datetime import date, datetime
from math import atan2, cos, degrees, hypot, pi, sin
from typing import cast

from build123d import *

from . import config as c
from . import utils as u
from .layout import back_panel_z, pick_vertex
from .text import text_strokes

BISECTIONS = 60  # itérations de la dichotomie des angles du pied


def wedge_hinge_z() -> float:
    """Retourne la hauteur du pli du cale-pied, dans le repère de la tôle."""
    return -u.base_half + c.merit_profile.wedge.inset


def foot_notch_center() -> float:
    """Retourne la distance entre le début du pied et le centre de son encoche."""
    return (
        c.merit_profile.display_stand.size
        - c.merit_profile.foot.notch_inset
        - c.merit_profile.foot.notch_height / 2
    )


def wedge_tab_center() -> float:
    """Retourne la distance entre le début du cale-pied et le milieu de son tenon."""
    return c.merit_profile.wedge.height + c.merit_profile.wedge.tab_depth / 2


def fold_plane(center: tuple[float, float], angle: float) -> Plane:
    """
    Retourne le plan moyen d'un rabat plié vers l'arrière, autour de l'axe `center`.

    `center` est la position (y, z) de l'axe du pliage, `angle` l'angle total du rabat en
    radians : à 0, le rabat prolonge le panneau vers le haut, à 90° il part à l'horizontale,
    à 180° il le longe vers le bas. L'axe x du plan est le long du rabat, y est horizontal,
    vers la droite, et son origine est à la fin du pli, sur le plan moyen du rabat : c'est
    de là que est mesurée sa longueur, ce qui reste valable de 0° à 180°.
    """
    # `outward` est la normale extérieure du rabat
    along = 0, sin(angle), cos(angle)
    outward = 0, -cos(angle), sin(angle)
    reach = c.construction.bend.radius + c.materials.cardboard.thickness / 2
    origin = 0, center[0] + reach * outward[1], center[1] + reach * outward[2]
    return Plane(origin, x_dir=along, z_dir=tuple(-n for n in outward))


def bend_plane(top: float, angle: float) -> Plane:
    """
    Retourne le plan moyen d'un rabat plié vers l'arrière depuis un bord horizontal.

    `top` est la hauteur du bord, `angle` l'angle du pli en radians. Le centre du pliage est
    derrière la face arrière du panneau arrière, au niveau de son bord.
    """
    return fold_plane((u.base_back + c.construction.bend.radius, top), angle)


def foot_planes(bend: float) -> tuple[Plane, Plane]:
    """
    Retourne les plans moyens de la bande du pied, puis du pied, pour des plis de `bend`.

    Le pied est plié 2 fois du même angle `bend`, séparés par la bande plane de
    `merit_profile.foot.strip` : il est donc tourné de `2 * bend`. Le 2e pliage est du même
    côté que le 1er, à une épaisseur et demie de rayon du bout de la bande.
    """
    strip = bend_plane(u.base_half, bend)

    # Le centre du pliage est du côté de la normale intérieure de la bande, à `reach`
    reach = c.construction.bend.radius + c.materials.cardboard.thickness / 2
    y = strip.origin.Y + c.merit_profile.foot.strip * strip.x_dir.Y + reach * strip.z_dir.Y
    z = strip.origin.Z + c.merit_profile.foot.strip * strip.x_dir.Z + reach * strip.z_dir.Z
    return strip, fold_plane((y, z), 2 * bend)


def fold_angles() -> tuple[float, float]:
    """
    Retourne l'angle de chaque pli du pied et celui du cale-pied, en radians.

    Le milieu du tenon du cale-pied traverse le pied au centre de son encoche. Le centre de
    l'encoche est à une distance connue du pli du cale-pied, ce qui donne l'équation de
    l'angle des plis du pied, résolue par dichotomie ; celui du cale-pied s'en déduit.
    """
    # Un point à `reach` du pli, sur la normale du cale-pied, et à `along` le long de lui,
    # est à `hypot(reach, along)` du centre du pliage, dans la direction de l'angle moins
    # `atan2(reach, along)`
    reach = c.construction.bend.radius + c.materials.cardboard.thickness / 2
    wedge = wedge_tab_center()
    hinge = u.base_back + c.construction.bend.radius, wedge_hinge_z()

    def notch(bend: float) -> tuple[float, float]:
        """Retourne la position (y, z) du centre de l'encoche, par rapport au pli."""
        local = Vector(foot_notch_center(), 0, 0)
        point = cast("Vector", foot_planes(bend)[1].from_local_coords(local))
        return point.Y - hinge[0], point.Z - hinge[1]

    def error(bend: float) -> float:
        return hypot(*notch(bend)) - hypot(reach, wedge)

    # Le pied pend derrière le dos : son angle total est entre 90° et 180°
    low, high = pi / 4, pi / 2
    if error(low) * error(high) > 0:
        msg = "Le tenon du cale-pied ne peut pas traverser l'encoche du pied"
        raise ValueError(msg)
    for _ in range(BISECTIONS):
        middle = (low + high) / 2
        if error(low) * error(middle) > 0:
            low = middle
        else:
            high = middle
    bend = (low + high) / 2
    y, z = notch(bend)
    return bend, atan2(y, z) + atan2(reach, wedge)


def foot_plane() -> Plane:
    """Retourne le plan moyen du pied : x le long du pied, y horizontal, vers la droite."""
    return foot_planes(fold_angles()[0])[1]


def wedge_plane() -> Plane:
    """Retourne le plan moyen du cale-pied : x le long du cale-pied, y horizontal."""
    return bend_plane(wedge_hinge_z(), fold_angles()[1])


def trim_foot(sheet: BuildSheet) -> None:
    """Arrondit les coins du bout du pied, puis perce le trou du rivet et l'encoche."""
    length, width = c.merit_profile.display_stand.size, c.merit_profile.foot.width
    mid = u.to_sheet(foot_plane())

    # Les 2 coins du bout, arrondis : on retire ce que l'arrondi coupe du rectangle
    with BuildSketch(mode=Mode.PRIVATE) as full:
        Rectangle(length, width, align=(Align.MIN, Align.CENTER))
    with BuildSketch(mode=Mode.PRIVATE) as kept:
        Rectangle(length, width, align=(Align.MIN, Align.CENTER))
        for side in (-1, 1):
            fillet(
                pick_vertex(kept, (length, side * width / 2)),
                c.construction.fillet.large,
            )
    u.sketch_on(sheet, mid, full.sketch - kept.sketch, Mode.SUBTRACT)

    # Le trou du rivet est à mi-hauteur du présentoir : à la moitié de sa hauteur depuis le
    # pli. L'encoche horizontale, en bas du pied, a de petits arrondis.
    with BuildSketch(mode=Mode.PRIVATE) as hole, Locations((length / 2, 0)):
        Circle(c.merit_profile.foot.hole_diam / 2)
    u.sketch_on(sheet, mid, hole.sketch, Mode.SUBTRACT)
    with BuildSketch(mode=Mode.PRIVATE) as notch, Locations((foot_notch_center(), 0)):
        Rectangle(c.merit_profile.foot.notch_height, c.merit_profile.foot.notch_width)
        fillet(notch.vertices(), c.construction.fillet.light)
    u.sketch_on(sheet, mid, notch.sketch, Mode.SUBTRACT)


def fold_foot(sheet: BuildSheet) -> None:
    """
    Plie le haut du panneau arrière, au-dessus du rivet, vers l'arrière : le pied.

    Il est plié en 2 fois, du même angle : une bande plane de `merit_profile.foot.strip`
    les sépare.
    """
    target = 0, u.base_half, back_panel_z(sheet)
    edge = sheet.rims().filter_by(Axis.X).sort_by_distance(target)[0]

    # Le pli ne garde que la largeur du pied, centrée sur le rivet
    gap = (edge.length - c.merit_profile.foot.width) / 2
    bend = degrees(fold_angles()[0])
    flange(
        edge,
        c.merit_profile.foot.strip,
        bend,
        gaps=(gap, gap),
        length_from=LengthFrom.TANGENT,
    )

    # Le 2e pli part du bout de la bande, dont le bord est dans le plan de son bout
    strip, _ = foot_planes(fold_angles()[0])
    end = strip.origin + strip.x_dir * c.merit_profile.foot.strip
    edge = sheet.rims().filter_by(Axis.X).sort_by_distance(u.to_sheet(Plane(end)).origin)[0]
    flange(edge, c.merit_profile.display_stand.size, bend, length_from=LengthFrom.TANGENT)
    trim_foot(sheet)


def wedge_length() -> float:
    """Retourne la longueur du cale-pied, de la fin de son pli au bout de son tenon."""
    return c.merit_profile.wedge.height + c.merit_profile.wedge.tab_depth


def cut_wedge(sheet: BuildSheet) -> None:
    """Découpe en U du cale-pied, en bas du panneau arrière : son pli en est le bas."""
    # À plat, le cale-pied est un peu plus long : le pli en consomme une partie
    allowance = fold_angles()[1] * (
        c.construction.bend.radius + c.materials.cardboard.thickness / 2
    )
    width, height = c.merit_profile.wedge.width, wedge_length() + allowance
    with (
        BuildSketch(mode=Mode.PRIVATE) as window,
        Locations((0, wedge_hinge_z() + height / 2)),
    ):
        Rectangle(width, height)
    z = back_panel_z(sheet)
    u.sketch_on(sheet, Plane((0, 0, z)), window.sketch, Mode.SUBTRACT)

    # Congés des 2 coins du haut de la découpe en U
    for side in (-1, 1):
        point = side * width / 2, wedge_hinge_z() + height, z
        vertex = sheet.vertices().sort_by_distance(point)[0]
        fillet([vertex], c.construction.fillet.large)


def trim_wedge(sheet: BuildSheet) -> None:
    """Taille le tenon au bout du cale-pied, et arrondit ses coins."""
    body, depth = c.merit_profile.wedge.height, c.merit_profile.wedge.tab_depth
    width, tab = c.merit_profile.wedge.width, c.merit_profile.wedge.tab_width

    # Le cale-pied est large de `width`, sauf son tenon, de `tab`. Les coins du bout du
    # corps ont l'arrondi des angles, ceux du tenon et ses épaulements de petits arrondis.
    with BuildSketch(mode=Mode.PRIVATE) as full:
        Rectangle(body + depth, width, align=(Align.MIN, Align.CENTER))
    with BuildSketch(mode=Mode.PRIVATE) as kept:
        Rectangle(body, width, align=(Align.MIN, Align.CENTER))
        with Locations((body, 0)):
            Rectangle(depth, tab, align=(Align.MIN, Align.CENTER))
        for side in (-1, 1):
            fillet(pick_vertex(kept, (body, side * width / 2)), c.construction.fillet.large)
            fillet(pick_vertex(kept, (body, side * tab / 2)), c.construction.fillet.light)
            fillet(
                pick_vertex(kept, (body + depth, side * tab / 2)),
                c.construction.fillet.light,
            )
    mid = u.to_sheet(wedge_plane())
    u.sketch_on(sheet, mid, full.sketch - kept.sketch, Mode.SUBTRACT)


def fold_wedge(sheet: BuildSheet) -> None:
    """Plie le cale-pied vers l'arrière, depuis le bas de la découpe en U."""
    cut_wedge(sheet)
    target = 0, wedge_hinge_z(), back_panel_z(sheet)
    edge = sheet.rims().filter_by(Axis.X).sort_by_distance(target)[0]

    # La découpe n'a pas d'épaisseur : le pli a la largeur du cale-pied
    flange(
        edge,
        wedge_length(),
        degrees(fold_angles()[1]),
        length_from=LengthFrom.TANGENT,
    )
    trim_wedge(sheet)


def foot_text(today: date | None = None) -> str:
    """
    Retourne le texte du pied, d'après le gabarit `merit_profile.foot_text.template`.

    Dans le gabarit, `{{variable}}` est remplacé par la valeur du projet : `title` (le nom
    en capitales), `name`, `version`, `date`, `description`, `homepage` ou `url` (la
    page du projet, sans son protocole). Une autre variable est une erreur.
    """
    day = (today or datetime.now().astimezone().date()).strftime(
        c.merit_profile.foot_text.date_format,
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

    return re.sub(r"\{\{\s*(\w+)\s*\}\}", value, c.merit_profile.foot_text.template)


def foot_strokes() -> list[Wire]:
    """
    Retourne les traits du texte du pied, dans le repère de son plan moyen.

    Le texte est perpendiculaire au pied : il est lu en travers de sa largeur, de gauche à
    droite, pied pendant, et ses lignes se suivent vers le bout. Il est centré sur l'axe
    du pied. Il est décalé vers le bout depuis le milieu du pied, où est le trou du rivet.
    """
    size, spacing = c.merit_profile.foot_text.size, c.merit_profile.foot_text.spacing
    shift = Location(
        (u.base_half + c.merit_profile.foot_text.offset, 0, 0),
    )
    strokes = [
        stroke.rotate(Axis.Z, 90).moved(shift)
        for stroke in text_strokes(foot_text(), size, spacing)
    ]

    # Il doit tenir dans la largeur du pied, sans passer sur le trou du rivet ni sur le pli
    box = Compound(strokes).bounding_box()
    hole = c.merit_profile.foot.hole_diam / 2
    overlaps_hole = u.base_half + hole > box.min.X and u.base_half - hole < box.max.X
    if (
        c.merit_profile.foot.width / 2 < box.max.Y
        or -c.merit_profile.foot.width / 2 > box.min.Y
    ):
        message = f"Le texte du pied est trop large : {box.size.Y:.1f} mm pour le pied"
        raise ValueError(message)
    if overlaps_hole or c.merit_profile.display_stand.size < box.max.X or box.min.X < 0:
        message = "Le texte du pied passe sur le trou du rivet ou dépasse du pied"
        raise ValueError(message)
    return strokes


def foot_inner_plane() -> Plane:
    """Retourne le plan de la face intérieure du pied : x le long du pied, z vers le dos."""
    mid = foot_plane()
    # La face intérieure est celle qui regarde le panneau arrière : à `z_dir`, côté pli
    shift = mid.z_dir * (c.materials.cardboard.thickness / 2)
    return Plane(mid.origin + shift, x_dir=mid.x_dir, z_dir=mid.z_dir)


def foot_outer_plane() -> Plane:
    """Retourne le plan de la face extérieure du pied : x le long de lui, z vers dehors."""
    mid = foot_plane()
    shift = mid.z_dir * (c.materials.cardboard.thickness / 2)
    return Plane(mid.origin - shift, x_dir=mid.x_dir, z_dir=-mid.z_dir)


def foot_frame() -> Plane:
    """Retourne le plan de la face intérieure du pied, dans le repère de la tôle."""
    return u.to_sheet(foot_inner_plane())


def is_foot_inner(face: Face) -> bool:
    """Reconnaît la face intérieure du pied dans la tôle repliée."""
    frame = foot_frame()
    return (
        face.normal_at().dot(frame.z_dir) > u.FLAT_NORMAL
        and abs(cast("Vector", frame.to_local_coords(face.center())).Z) < u.TOLERANCE
        and face.area > c.merit_profile.foot.width * u.base_half
    )


def foot_engraving() -> Compound:
    """
    Construit la gravure du texte sur la face extérieure du pied, lisible de ce côté.

    Le plan extérieur a son axe z vers l'extérieur : les traits y sont lus dans le sens
    normal depuis ce côté, comme ceux de l'export le sont depuis la face intérieure.
    """
    return u.engrave(foot_strokes(), foot_outer_plane())
