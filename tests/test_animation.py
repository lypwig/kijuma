"""Vérifie les pistes d'animation des cadrans et du livret."""

from itertools import pairwise

import pytest

from kijuma import config as c
from kijuma.animation import (
    dial_angles,
    dial_tracks,
    end_time,
    fold_duration,
    fold_step,
    page_tracks,
    reset_start,
    total_duration,
    unfold_duration,
)

TOLERANCE = 1e-9


def moving_spans(times: list[float], values: list[float]) -> list[tuple[float, float]]:
    """Retourne les intervalles (début, fin) pendant lesquels la piste change de valeur."""
    return [
        (t1, t2)
        for (t1, v1), (t2, v2) in pairwise(zip(times, values, strict=True))
        if v1 != v2
    ]


def test_dials_reach_their_final_angles_then_go_back_to_zero() -> None:
    """Chaque cadran atteint son angle de fin, puis revient à 0."""
    tracks = dial_tracks()
    peaks = [max(tracks[label][1]) for label in c.materials.colored_paper.labels]
    assert peaks == pytest.approx(dial_angles())
    for _, values in tracks.values():
        assert values[0] == 0
        assert values[-1] == pytest.approx(0, abs=1e-9)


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


def test_there_is_a_pause_between_dial_steps_when_unfolding_only() -> None:
    """Le dépliage a une petite pause entre deux déplacements, le repliement aucune."""
    times, values = next(iter(dial_tracks().values()))
    spans = moving_spans(times, values)
    count = len(c.materials.colored_paper.labels)
    assert len(spans) == 2 * count  # le dépliage, puis le retour
    for (_, end), (start, _) in pairwise(spans[:count]):
        assert start - end == pytest.approx(c.viewer.animation.step_pause, abs=TOLERANCE)
    for (_, end), (start, _) in pairwise(spans[count:]):
        assert start == pytest.approx(end, abs=TOLERANCE)


def test_pages_pause_when_unfolded() -> None:
    """Chaque feuillet reste déplié le temps de la petite pause, puis se replie."""
    for times, values in page_tracks().values():
        flat = [
            t2 - t1
            for (t1, v1), (t2, v2) in pairwise(zip(times, values, strict=True))
            if v1 == v2 == -c.viewer.animation.booklet_pages_travel_angle
        ]
        assert flat == [pytest.approx(c.viewer.animation.step_pause, abs=TOLERANCE)]


def test_there_is_a_pause_between_pages() -> None:
    """Un feuillet se replie, puis le suivant attend la petite pause pour s'ouvrir."""
    spans = []
    for times, values in page_tracks().values():
        moves = moving_spans(times, values)
        spans.append((moves[0][0], moves[-1][1]))
    spans.sort()
    assert len(spans) == len(c.materials.colored_paper.labels)
    for (_, end), (start, _) in pairwise(spans):
        assert start - end == pytest.approx(c.viewer.animation.step_pause, abs=TOLERANCE)


def test_pages_unfold_starting_with_the_first_dial() -> None:
    """Le premier feuillet à s'ouvrir est celui du premier cadran, le vert foncé."""
    starts = {label: moving_spans(*track)[0][0] for label, track in page_tracks().items()}
    assert starts[c.materials.colored_paper.labels[0]] == 0
    assert sorted(starts, key=starts.__getitem__) == list(c.materials.colored_paper.labels)


def test_each_page_opens_to_the_animated_angle_and_closes() -> None:
    """Chaque feuillet va à `booklet_pages_travel_angle`, et revient fermé."""
    for _, values in page_tracks().values():
        assert values[-1] == 0
        assert max(values, key=abs) == -c.viewer.animation.booklet_pages_travel_angle


def test_final_pause_then_dials_go_back_in_the_reverse_order() -> None:
    """Après la longue pause, tous les cadrans repartent, puis tous sauf le dernier, etc."""
    assert reset_start() - unfold_duration() == pytest.approx(
        c.viewer.animation.final_pause,
    )
    count = len(c.materials.colored_paper.labels)
    for i, (times, values) in enumerate(dial_tracks().values()):
        # Un cadran se déplie en autant de déplacements qu'il revient d'étapes
        back = moving_spans(times, values)[count - i :]
        # Le cadran n° i bouge aux `count - i` premières étapes du retour, les autres le
        # laissent sur place
        starts = [reset_start() + step * fold_step() for step in range(count - i)]
        assert [s for s, _ in back] == pytest.approx(starts, abs=TOLERANCE)


def test_return_has_no_pause() -> None:
    """Le retour ne dure que ses déplacements, et les cadrans sont tous à 0 à la fin."""
    assert total_duration() - reset_start() == pytest.approx(fold_duration())
    # Le repliement entier dure autant que le dépliage d'un seul cadran
    assert fold_duration() == pytest.approx(c.viewer.animation.dial_duration)
    ends = [moving_spans(*track)[-1][1] for track in dial_tracks().values()]
    assert max(ends) == pytest.approx(total_duration(), abs=TOLERANCE)


def test_animation_ends_with_a_last_pause() -> None:
    """Les cadrans restent à 0 pendant la toute dernière pause, le 1er jusqu'à la fin."""
    pauses = []
    for times, values in dial_tracks().values():
        assert times[-1] == pytest.approx(end_time(), abs=TOLERANCE)
        pauses.append(times[-1] - moving_spans(times, values)[-1][1])
    # Le 1er cadran bouge jusqu'à la fin du retour ; les autres ont fini avant
    assert pauses[0] == pytest.approx(c.viewer.animation.end_pause, abs=TOLERANCE)
    assert all(pause >= c.viewer.animation.end_pause - TOLERANCE for pause in pauses)


def test_pages_stay_still_after_the_unfolding() -> None:
    """Les feuillets ne bougent plus à partir de la fin du dépliage."""
    for times, values in page_tracks().values():
        assert moving_spans(times, values)[-1][1] <= unfold_duration() + TOLERANCE
