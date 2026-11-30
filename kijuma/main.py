"""Point d'entrée pour construire et animer le modèle."""

from build123d import *
from ocp_viewer import Animation, show

from . import config as c
from .assembly import assembly
from .card import dial_moves

show(assembly(), theme=c.viewer_theme)

anim = Animation()
root = f"/{c.assembly_label}"
dials_path = f"{root}/{c.merit_profile_label}/{c.dials_group_label}"
# Les cadrans se déplient par groupes : d'abord tous, puis tous sauf le dernier, et ainsi de
# suite jusqu'au 1er seul. Chaque déplacement dure `animated_dial_duration`.
duration = c.animated_dial_duration
moves = dial_moves()
for i, (dial_label, _) in enumerate(c.dials):
    times, values = [0], [0.0]
    for phase, (count, angle) in enumerate(moves):
        if i < count:
            times.append((phase + 1) * duration)
            values.append(values[-1] + angle)
    anim.add_track(f"{dials_path}/{dial_label}", "ry", times, values)
# La page du livret, pour l'instant, tourne avec le premier cadran, comme avant
page_label = c.dials[c.animated_dial - 1][0]
page_path = f"{root}/{c.booklet_group_label}/{c.booklet_pages_group_label}/{page_label}"
angle = c.animated_page_angle
anim.add_track(page_path, "ry", [0, 1, 2], [0, angle / 2, angle])
anim.animate(1)
