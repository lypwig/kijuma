"""Vérifie les pistes d'animation des cadrans et du livret."""

from itertools import pairwise

import pytest

from kijuma import config as c
from kijuma.animation import dial_tracks, page_tracks, total_duration
from kijuma.card import dial_angles

TOLERANCE = 1e-9


def test_dials_end_on_their_final_angles() -> None:
    """Chaque cadran finit sur son angle de fin, sur un cran."""
    tracks = dial_tracks()
    ends = [tracks[label][1][-1] for label, _ in c.dials]
    assert ends == pytest.approx(dial_angles())


def test_tracks_are_increasing_in_time() -> None:
    """Les instants de chaque piste croissent, et ont autant de valeurs que d'angles."""
    for tracks in (dial_tracks(), page_tracks()):
        for times, values in tracks.values():
            assert len(times) == len(values)
            assert times == sorted(times)
            assert len(set(times)) == len(times)


def test_presentoir_and_booklet_animations_end_together() -> None:
    """La fin de l'animation du présentoir est celle du livret."""
    dial_end = max(times[-1] for times, _ in dial_tracks().values())
    page_end = max(times[-1] for times, _ in page_tracks().values())
    assert dial_end == pytest.approx(page_end, abs=TOLERANCE)
    assert dial_end == pytest.approx(total_duration(), abs=TOLERANCE)


def test_pages_unfold_and_fold_one_at_a_time() -> None:
    """Un feuillet se replie avant que le suivant parte."""
    tracks = page_tracks()
    # Les 3 derniers instants d'une piste : le départ, le point le plus ouvert et la fin
    spans = [(tracks[label][0][-3], tracks[label][0][-1]) for label, _ in reversed(c.dials)]
    for (_, end), (start, _) in pairwise(spans):
        assert end <= start + TOLERANCE


def test_pages_unfold_starting_with_the_last_dial() -> None:
    """Le premier feuillet à s'ouvrir est celui du dernier cadran, le rouge."""
    tracks = page_tracks()
    starts = {label: times[-3] for label, (times, _) in tracks.items()}
    assert starts[c.dials[-1][0]] == 0
    assert sorted(starts, key=starts.__getitem__) == [
        label for label, _ in reversed(c.dials)
    ]


def test_each_page_opens_to_the_animated_angle_and_closes() -> None:
    """Chaque feuillet va à `animated_page_angle`, et revient fermé."""
    for _, values in page_tracks().values():
        assert min(values, key=abs) == 0
        assert values[-1] == 0
        assert max(values, key=abs) == c.animated_page_angle
