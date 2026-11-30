"""Vérifie les pistes d'animation des cadrans et du livret."""

from itertools import pairwise

import pytest

from kijuma import config as c
from kijuma.animation import (
    dial_tracks,
    page_tracks,
    reset_start,
    total_duration,
    unfold_duration,
)
from kijuma.card import dial_angles

TOLERANCE = 1e-9


def moving_spans(times: list[float], values: list[float]) -> list[tuple[float, float]]:
    """Retourne les intervalles (début, fin) pendant lesquels la piste change de valeur."""
    return [
        (t1, t2)
        for (t1, v1), (t2, v2) in pairwise(zip(times, values, strict=True))
        if v1 != v2
    ]


def test_dials_reach_their_final_angles_then_go_back_to_zero() -> None:
    """Chaque cadran atteint son angle de fin, sur un cran, puis revient à 0."""
    tracks = dial_tracks()
    peaks = [max(tracks[label][1]) for label, _ in c.dials]
    assert peaks == pytest.approx(dial_angles())
    for _, values in tracks.values():
        assert values[0] == 0
        assert values[-1] == 0


def test_tracks_are_increasing_in_time() -> None:
    """Les instants de chaque piste croissent, et ont autant de valeurs que d'angles."""
    for tracks in (dial_tracks(), page_tracks()):
        for times, values in tracks.values():
            assert len(times) == len(values)
            assert times == sorted(times)
            assert len(set(times)) == len(times)


def test_unfolding_of_the_display_and_the_booklet_end_together() -> None:
    """Le dernier déplacement des cadrans et le dernier feuillet finissent ensemble."""
    peak_ends = []
    for times, values in dial_tracks().values():
        peak_ends.append(times[values.index(max(values))])
    page_end = max(times[-1] for times, _ in page_tracks().values())
    assert max(peak_ends) == pytest.approx(page_end, abs=TOLERANCE)
    assert page_end == pytest.approx(unfold_duration(), abs=TOLERANCE)


def test_there_is_a_pause_between_dial_steps() -> None:
    """Deux déplacements successifs du 1er cadran sont séparés par la petite pause."""
    times, values = next(iter(dial_tracks().values()))
    spans = moving_spans(times, values)[:-1]  # sans le retour
    assert len(spans) == len(c.dials)
    for (_, end), (start, _) in pairwise(spans):
        assert start - end == pytest.approx(c.animated_step_pause, abs=TOLERANCE)


def test_there_is_a_pause_between_pages() -> None:
    """Un feuillet se replie, puis le suivant attend la petite pause pour s'ouvrir."""
    spans = []
    for times, values in page_tracks().values():
        moves = moving_spans(times, values)
        spans.append((moves[0][0], moves[-1][1]))
    spans.sort()
    assert len(spans) == len(c.dials)
    for (_, end), (start, _) in pairwise(spans):
        assert start - end == pytest.approx(c.animated_step_pause, abs=TOLERANCE)


def test_pages_unfold_starting_with_the_last_dial() -> None:
    """Le premier feuillet à s'ouvrir est celui du dernier cadran, le rouge."""
    starts = {label: moving_spans(*track)[0][0] for label, track in page_tracks().items()}
    assert starts[c.dials[-1][0]] == 0
    assert sorted(starts, key=starts.__getitem__) == [
        label for label, _ in reversed(c.dials)
    ]


def test_each_page_opens_to_the_animated_angle_and_closes() -> None:
    """Chaque feuillet va à `animated_page_angle`, et revient fermé."""
    for _, values in page_tracks().values():
        assert values[-1] == 0
        assert max(values, key=abs) == c.animated_page_angle


def test_final_pause_then_every_dial_goes_back_together() -> None:
    """Après la longue pause, tous les cadrans reviennent à 0 en même temps."""
    assert reset_start() - unfold_duration() == pytest.approx(c.animated_final_pause)
    for times, values in dial_tracks().values():
        start, end = moving_spans(times, values)[-1]
        assert start == pytest.approx(reset_start(), abs=TOLERANCE)
        assert end == pytest.approx(total_duration(), abs=TOLERANCE)


def test_pages_stay_still_during_the_return_of_the_dials() -> None:
    """Les feuillets ne bougent plus à partir de la fin du dépliage."""
    for times, values in page_tracks().values():
        assert moving_spans(times, values)[-1][1] <= unfold_duration() + TOLERANCE
