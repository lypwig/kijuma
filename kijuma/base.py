"""
Construit le modèle du présentoir du profil de mérite, qui reçoit les cadrans.

Les esquisses et pièces auxiliaires sont construites dans leur propre fonction,
puis ajoutées à base() : un constructeur imbriqué n'agit sur son parent que s'il est
créé dans la même fonction que lui.
"""

from build123d import *

from . import config as c
from . import utils as u
from .foot import fold_foot
from .front import front_cutter, round_front
from .layout import back_panel_z, panel_gap
from .strips import (
    cut_back_window,
    cut_strip_window,
    fold_tab,
    round_back_top,
    round_tips,
    shape_strip_head,
    strip_fit,
    strip_length,
    strips,
    top_extension,
)
from .wedge import fold_wedge


def base_sheet() -> tuple[Part, BuildSheet]:
    """
    Construit la tôle du présentoir.

    Retourne la pièce épaissie et la tôle de référence, que l'on peut déplier.
    """
    thickness, radius = c.materials.cardboard.thickness, c.construction.bend.radius

    # Longueur plane ajoutée entre les deux pliages, pour écarter les deux panneaux
    spacing = panel_gap()

    with BuildPart() as builder:
        with BuildSheet(
            Plane.XZ,
            thickness=thickness,
            bend_radius=radius,
        ) as sheet:
            with BuildSketch():
                Rectangle(
                    c.merit_profile.display_stand.size,
                    c.merit_profile.display_stand.size,
                )
            bottom = sheet.rims().group_by(Axis.Y)[0]
            if spacing:  # deux pliages à 90° avec une paroi plane entre eux
                flange(bottom, angle=-90, length=spacing)
                bottom = sheet.rims().filter_by(Axis.X).sort_by(Axis.Z)[0]

                # Le panneau arrière dépasse en haut, pour un arc sans interruption
                size = c.merit_profile.display_stand.size
                flange(bottom, angle=-90, length=size + top_extension())

            # Le carré avant devient le rabat : découpe en V et disque, et rivet
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(front_cutter())
            round_front(sheet)
            with BuildSketch(mode=Mode.SUBTRACT):
                Circle(c.construction.rivets.diam / 2)
            # Le trou du panneau arrière reste sur l'axe, malgré sa rallonge vers le haut
            with BuildSketch(mode=Mode.PRIVATE) as hole:
                Circle(c.construction.rivets.diam / 2)
            u.sketch_on(
                sheet, Plane((0, 0, back_panel_z(sheet))), hole.sketch, Mode.SUBTRACT,
            )
            round_back_top(sheet)
            cut_back_window(sheet)

            for center, angle, depth, width in strips():
                along = u.polar_point(1, angle)
                normal = -along[1], along[0]

                # Le panneau avant est échancré pour abaisser la bande sous son bord,
                # l'échancrure dépassant d'un millimètre dans le vide
                over = 1
                notch = depth + over
                notch_pos = (
                    center[0] + normal[0] * notch / 2,
                    center[1] + normal[1] * notch / 2,
                )

                # Même largeur que l'entaille des cadrans, pour aligner les arrondis
                half = u.notch_half(width)
                with BuildSketch(mode=Mode.SUBTRACT), Locations(notch_pos):
                    Rectangle(2 * half, notch, rotation=angle)

                # Arrondis des coins du panneau qui bordent l'entrée de l'échancrure
                mouth = [
                    (
                        center[0] + normal[0] * depth + s * half * along[0],
                        center[1] + normal[1] * depth + s * half * along[1],
                    )
                    for s in (-1, 1)
                ]
                fillet(
                    u.point_vertices(sheet.vertices(), mouth),
                    c.construction.fillet.light,
                )

                # Bande pliée vers l'arrière depuis le bord libre.
                # Sa base vient en butée contre le panneau arrière, son bec traverse la
                # fenêtre de la tôle arrière, qui retient la base du tenon.
                edge = sheet.rims().sort_by_distance((*center, 0))[0]

                # Elle traverse la fenêtre du panneau arrière et dépasse derrière
                length = strip_length()
                flange(edge, length, -90, gaps=strip_fit(edge, center, width))

                reach = radius + thickness / 2
                wall = center[0] + normal[0] * reach, center[1] + normal[1] * reach
                shape_strip_head(sheet, wall, angle, width)
                cut_strip_window(sheet, wall, angle, width)

            fold_tab(sheet)
            round_tips(sheet)
            fold_wedge(sheet)
            fold_foot(sheet)
        thicken()

    return builder.part, sheet


def base() -> Part:
    """Construit la pièce correspondant au présentoir."""
    part, _ = base_sheet()
    return u.painted(part, c.materials.cardboard.label, c.materials.cardboard.color)
