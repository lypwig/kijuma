"""Point d'entrée pour construire et animer le modèle."""

from ocp_viewer import Animation, show

from . import config as c
from .animation import dial_tracks, page_tracks
from .assembly import assembly

show(assembly(), theme=c.viewer_ui_theme)

scrutin = ",".join([str(v) for v in c.viewer_ballot_votes])
assert len(c.viewer_ballot_votes) == len(c.merit_profile_dials_labels), (
    f"Le scrutin ({scrutin}) est incompatible avec les "
    f"{len(c.merit_profile_dials_labels)} cadrans."
)

anim = Animation()
root = f"/{c.assembly_global_group_label}"
dials_path = (
    f"{root}/{c.merit_profile_global_group_label}/{c.merit_profile_dials_group_label}"
)
pages_path = f"{root}/{c.booklet_global_group_label}/{c.booklet_pages_group_label}"
for path, tracks in ((dials_path, dial_tracks()), (pages_path, page_tracks())):
    for label, (times, values) in tracks.items():
        anim.add_track(f"{path}/{label}", "ry", times, values)
anim.animate(1)
