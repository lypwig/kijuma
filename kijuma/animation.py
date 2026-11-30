"""Les pistes d'animation des cadrans et des feuillets du livret."""

from . import config as c
from .card import dial_moves

Track = tuple[list[float], list[float]]  # instants et angles de rotation, en °


def total_duration() -> float:
    """Retourne la durée de l'animation du présentoir : un déplacement par groupe."""
    return len(dial_moves()) * c.animated_dial_duration


def dial_tracks() -> dict[str, Track]:
    """
    Retourne la piste de chaque cadran, par label.

    Les cadrans se déplient par groupes : d'abord tous, puis tous sauf le dernier, et ainsi
    de suite jusqu'au 1er seul. Chaque déplacement dure `animated_dial_duration`.
    """
    tracks = {}
    for i, (label, _) in enumerate(c.dials):
        times, values = [0.0], [0.0]
        for phase, (count, angle) in enumerate(dial_moves()):
            if i < count:
                times.append((phase + 1) * c.animated_dial_duration)
                values.append(values[-1] + angle)
        tracks[label] = times, values
    return tracks


def page_tracks() -> dict[str, Track]:
    """
    Retourne la piste de chaque feuillet du livret, par label.

    Les feuillets se déplient puis se replient un à un, en commençant par le dernier cadran
    (le rouge), chacun pendant une part égale de la durée de l'animation du présentoir : les
    deux animations finissent donc ensemble.
    """
    slot = total_duration() / len(c.dials)
    tracks = {}
    for i, (label, _) in enumerate(reversed(c.dials)):
        start = i * slot
        times = [start, start + slot / 2, start + slot]
        values = [0.0, c.animated_page_angle, 0.0]
        # Le feuillet attend son tour, fermé
        tracks[label] = ([0.0, *times], [0.0, *values]) if start else (times, values)
    return tracks
