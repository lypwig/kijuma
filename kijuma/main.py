"""Point d'entrée pour construire et animer le modèle."""

from build123d import *
from ocp_viewer import Animation, show

from . import config as c
from .animation import dial_tracks, page_tracks
from .assembly import assembly

show(assembly(), theme=c.viewer_theme)

scrutin = ",".join([str(v) for v in c.animated_votes])
assert len(c.animated_votes) == len(c.dials), (
    f"Le scrutin ({scrutin}) est incompatible avec le nombre de cadrans ({len(c.dials)})."
)

anim = Animation()
root = f"/{c.assembly_label}"
dials_path = f"{root}/{c.merit_profile_label}/{c.dials_group_label}"
pages_path = f"{root}/{c.booklet_group_label}/{c.booklet_pages_group_label}"
for path, tracks in ((dials_path, dial_tracks()), (pages_path, page_tracks())):
    for label, (times, values) in tracks.items():
        anim.add_track(f"{path}/{label}", "ry", times, values)
anim.animate(1)
