"""
Construit le modèle du présentoir du profil de mérite, qui reçoit les cadrans.

Les esquisses et pièces auxiliaires sont construites dans leur propre fonction,
puis ajoutées à base() : un constructeur imbriqué n'agit sur son parent que s'il est
créé dans la même fonction que lui.
"""

from build123d import *

from . import config as c
from . import utils as u
from .flap import fold_flap
from .foot import fold_foot
from .front import front_cutter, round_front
from .layout import back_panel_z, panel_gap
from .strips import (
    corner_strips,
    cut_back_window,
    fold_corner_strip,
    fold_strip,
    round_back_top,
    round_tips,
    strips,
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
                    c.merit_profile.display_stand.width,
                    c.merit_profile.display_stand.width,
                )
            bottom = sheet.rims().group_by(Axis.Y)[0]
            if spacing:  # deux pliages à 90° avec une paroi plane entre eux
                flange(bottom, angle=-90, length=spacing)
                bottom = sheet.rims().filter_by(Axis.X).sort_by(Axis.Z)[0]

                # Le panneau arrière dépasse en haut, pour un arc sans interruption
                size = c.merit_profile.display_stand.width
                flange(bottom, angle=-90, length=size)

            # Le carré avant devient le rabat : découpe en V et disque, et rivet
            with BuildSketch(mode=Mode.SUBTRACT):
                insert(front_cutter())
            round_front(sheet)
            with BuildSketch(mode=Mode.SUBTRACT):
                Circle(c.materials.rivets.diam / 2)
            # Le trou du panneau arrière reste sur l'axe, malgré sa rallonge vers le haut
            with BuildSketch(mode=Mode.PRIVATE) as hole:
                Circle(c.materials.rivets.diam / 2)
            u.sketch_on(
                sheet,
                Plane((0, 0, back_panel_z(sheet))),
                hole.sketch,
                Mode.SUBTRACT,
            )
            round_back_top(sheet)
            cut_back_window(sheet)

            for strip in strips():
                fold_strip(sheet, strip)
            for strip in corner_strips():
                fold_corner_strip(sheet, strip)

            round_tips(sheet)
            fold_wedge(sheet)
            fold_foot(sheet)
            fold_flap(sheet)
        thicken()

    return builder.part, sheet


def base() -> Part:
    """Construit la pièce correspondant au présentoir."""
    part, _ = base_sheet()
    return u.painted(part, c.materials.cardboard.label, c.materials.cardboard.color)
