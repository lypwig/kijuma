"""Point d'entrée pour construire et animer le modèle."""

from build123d import *
from ocp_viewer import Animation, show

from . import config as c
from .assembly import assembly

show(assembly())

anim = Animation()
label = c.dials[c.animated_dial - 1][0]
path = f"/{c.assembly_label}/{c.merit_profile_label}/{c.dials_group_label}/{label}"
anim.add_track(path, "ry", [0, 1, 2], [0, 90, 180])
anim.animate(1)
