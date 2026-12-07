"""Vérifie les déplacements des cadrans pendant l'animation."""

import pytest

from kijuma import config as c
from kijuma import utils as u
from kijuma.animation import dial_angles, dial_moves
from kijuma.card import PARTICIPANTS_AMOUNT, long_angles, tick_step

TOLERANCE = 1e-6  # degrés


def test_there_is_one_vote_count_per_dial_and_they_make_the_participants() -> None:
    """Un nombre de participants par cadran, dont la somme est celle de la jauge."""
    assert len(c.viewer.animation.votes) == len(c.materials.colored_paper.mentions)
    assert sum(c.viewer.animation.votes) == PARTICIPANTS_AMOUNT


def test_moves_start_with_the_first_alone_and_end_with_every_dial() -> None:
    """Chaque déplacement entraîne un cadran de plus, en commençant par le 1er seul."""
    counts = [count for count, _ in dial_moves()]
    assert counts == list(range(1, len(c.materials.colored_paper.mentions) + 1))


def test_each_move_is_the_vote_count_of_the_dial_left_behind() -> None:
    """Le déplacement de chaque groupe est celui des participants de sa dernière mention."""
    angles = [angle for _, angle in dial_moves()]
    assert angles == pytest.approx([v * tick_step() for v in c.viewer.animation.votes])


def test_angles_stay_within_the_travel() -> None:
    """Aucun cadran ne dépasse la course."""
    for angle in dial_angles():
        assert -TOLERANCE <= angle <= c.merit_profile.dials.travel + TOLERANCE


def test_angles_decrease_from_the_back_to_the_front() -> None:
    """Les angles décroissent vers l'avant : un cadran ne dépasse pas ceux derrière lui."""
    angles = dial_angles()
    assert angles == sorted(angles, reverse=True)
    assert len(set(angles)) == len(angles)


def test_the_first_dial_ends_on_the_maximum_tick() -> None:
    """Le 1er cadran finit à l'angle du grand trait du maximum, depuis le 0 du cadran."""
    # Le 0 est à `rest_angle`, le maximum à `long_angles()[0]`
    assert dial_angles()[0] == pytest.approx(u.rest_angle - long_angles()[0])


def test_last_dial_moves_once() -> None:
    """Le dernier cadran ne bouge que lors du dernier déplacement."""
    assert dial_angles()[-1] == pytest.approx(dial_moves()[-1][1])
