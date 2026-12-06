"""Le cale-pied du présentoir : sa découpe, son pli et le texte gravé dessus."""

import re
from datetime import date, datetime
from math import cos, degrees, radians, sin
from typing import cast

from build123d import *

from . import config as c
from . import utils as u
from .layout import back_panel_z, pick_vertex
from .text import text_strokes


def wedge_angle() -> float:
    """Retourne l'angle du pli du cale-pied, en radians."""
    return radians(c.merit_profile.wedge.angle)


def wedge_hinge_z() -> float:
    """Retourne la hauteur du pli du cale-pied, dans le repère de la tôle."""
    return -u.base_half + c.merit_profile.wedge.inset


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


def wedge_plane() -> Plane:
    """Retourne le plan moyen du cale-pied : x le long du cale-pied, y horizontal."""
    return bend_plane(wedge_hinge_z(), wedge_angle())


def wedge_length() -> float:
    """Retourne la longueur du cale-pied, de la fin de son pli au bout de son tenon."""
    return c.merit_profile.wedge.height + c.merit_profile.wedge.tab_depth


def cut_wedge(sheet: BuildSheet) -> None:
    """Découpe en U du cale-pied, en bas du panneau arrière : son pli en est le bas."""
    # À plat, le cale-pied est un peu plus long : le pli en consomme une partie
    allowance = wedge_angle() * (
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
        degrees(wedge_angle()),
        length_from=LengthFrom.TANGENT,
    )
    trim_wedge(sheet)


def wedge_text(today: date | None = None) -> str:
    """
    Retourne le texte du cale-pied, d'après le gabarit `merit_profile.wedge_text.template`.

    Dans le gabarit, `{{variable}}` est remplacé par la valeur du projet : `title` (le nom
    en capitales), `name`, `version`, `date`, `description`, `homepage` ou `url` (la
    page du projet, sans son protocole). Une autre variable est une erreur.
    """
    day = (today or datetime.now().astimezone().date()).strftime(
        c.merit_profile.wedge_text.date_format,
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

    return re.sub(r"\{\{\s*(\w+)\s*\}\}", value, c.merit_profile.wedge_text.template)


def wedge_strokes() -> list[Wire]:
    """
    Retourne les traits du texte du cale-pied, dans le repère de son plan moyen.

    Le texte est perpendiculaire au cale-pied : il est lu en travers de sa largeur, de
    gauche à droite, cale-pied pendant, et ses lignes se suivent vers le bout. Il est
    centré sur l'axe du cale-pied, et son milieu est à `merit_profile.wedge_text.offset`
    du pli.
    """
    size, spacing = c.merit_profile.wedge_text.size, c.merit_profile.wedge_text.spacing
    shift = Location((c.merit_profile.wedge_text.offset, 0, 0))
    strokes = [
        stroke.rotate(Axis.Z, 90).moved(shift)
        for stroke in text_strokes(wedge_text(), size, spacing)
    ]

    # Il doit tenir dans la largeur du cale-pied, et dans sa longueur, avant son tenon
    box = Compound(strokes).bounding_box()
    if (
        c.merit_profile.wedge.width / 2 < box.max.Y
        or -c.merit_profile.wedge.width / 2 > box.min.Y
    ):
        message = f"Le texte du cale-pied est trop large : {box.size.Y:.1f} mm pour lui"
        raise ValueError(message)
    if c.merit_profile.wedge.height < box.max.X or box.min.X < 0:
        message = "Le texte du cale-pied est trop long : il dépasse du pli ou sur le tenon"
        raise ValueError(message)
    return strokes


def wedge_inner_plane() -> Plane:
    """Retourne la face intérieure du cale-pied : x le long de lui, z vers le dos."""
    mid = wedge_plane()
    # La face intérieure est celle qui regarde le panneau arrière : à `z_dir`, côté pli
    shift = mid.z_dir * (c.materials.cardboard.thickness / 2)
    return Plane(mid.origin + shift, x_dir=mid.x_dir, z_dir=mid.z_dir)


def wedge_outer_plane() -> Plane:
    """Retourne la face extérieure du cale-pied : x le long de lui, z vers dehors."""
    mid = wedge_plane()
    shift = mid.z_dir * (c.materials.cardboard.thickness / 2)
    return Plane(mid.origin - shift, x_dir=mid.x_dir, z_dir=-mid.z_dir)


def wedge_frame() -> Plane:
    """Retourne le plan de la face intérieure du cale-pied, dans le repère de la tôle."""
    return u.to_sheet(wedge_inner_plane())


def is_wedge_inner(face: Face) -> bool:
    """Reconnaît la face intérieure du cale-pied dans la tôle repliée."""
    frame = wedge_frame()
    return (
        face.normal_at().dot(frame.z_dir) > u.FLAT_NORMAL
        and abs(cast("Vector", frame.to_local_coords(face.center())).Z) < u.TOLERANCE
        and face.area > c.merit_profile.wedge.width * c.merit_profile.wedge.height / 2
    )


def wedge_engraving() -> Compound:
    """
    Construit la gravure du texte sur la face extérieure du cale-pied, lisible de ce côté.

    Le plan extérieur a son axe z vers l'extérieur : les traits y sont lus dans le sens
    normal depuis ce côté, comme ceux de l'export le sont depuis la face intérieure.
    """
    return u.engrave(wedge_strokes(), wedge_outer_plane())
