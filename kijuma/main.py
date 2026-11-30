"""Point d'entrée pour construire et animer le modèle."""

from build123d import *
from ocp_viewer import Animation, show

from . import config as c
from .assembly import assembly

show(assembly(), theme=c.viewer_theme)

anim = Animation()
label = c.dials[c.animated_dial - 1][0]
root = f"/{c.assembly_label}"
dial_path = f"{root}/{c.merit_profile_label}/{c.dials_group_label}/{label}"
# La page du livret porte le nom du cadran, et tourne en même temps que lui
page_path = f"{root}/{c.booklet_group_label}/{c.booklet_pages_group_label}/{label}"
for path, angle in ((dial_path, c.animated_dial_angle), (page_path, c.animated_page_angle)):
    anim.add_track(path, "ry", [0, 1, 2], [0, angle / 2, angle])
anim.animate(1)
