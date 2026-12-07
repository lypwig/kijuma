"""Point d'entrée pour construire et animer le modèle."""

from ocp_viewer import Animation, show

from . import config as c
from .animation import dial_tracks, page_tracks
from .assembly import assembly

show(assembly(), theme=c.viewer.ui.theme)

scrutin = ",".join([str(v) for v in c.viewer.animation.votes])
assert len(c.viewer.animation.votes) == len(c.materials.colored_paper.mentions), (
    f"Le scrutin ({scrutin}) est incompatible avec les "
    f"{len(c.materials.colored_paper.mentions)} cadrans."
)

anim = Animation()
root = f"/{c.assembly.general.group_label}"
dials_path = (
    f"{root}/{c.merit_profile.general.group_label}/{c.merit_profile.dials.group_label}"
)
pages_path = f"{root}/{c.booklet.general.group_label}/{c.booklet.pages.group_label}"
for path, tracks in ((dials_path, dial_tracks()), (pages_path, page_tracks())):
    for label, (times, values) in tracks.items():
        anim.add_track(f"{path}/{label}", "ry", times, values)
anim.animate(1)
