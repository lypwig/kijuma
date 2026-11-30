"""Les pistes d'animation des cadrans et des feuillets du livret."""

from . import config as c
from .card import dial_moves

Track = tuple[list[float], list[float]]  # instants et angles de rotation, en °


def step_period() -> float:
    """Retourne l'écart entre les débuts de deux étapes : un déplacement et sa pause."""
    return c.animated_dial_duration + c.animated_step_pause


def unfold_duration() -> float:
    """Retourne la durée du dépliage : un déplacement par groupe, séparés par des pauses."""
    count = len(dial_moves())
    return count * c.animated_dial_duration + (count - 1) * c.animated_step_pause


def reset_start() -> float:
    """Retourne l'instant où les cadrans repartent en position initiale."""
    return unfold_duration() + c.animated_final_pause


def total_duration() -> float:
    """Retourne la durée de toute l'animation, jusqu'au retour des cadrans."""
    return reset_start() + c.animated_reset_duration


def move_to(track: Track, start: float, end: float, value: float) -> None:
    """Ajoute à la piste un déplacement vers `value`, qui attend `start` sans bouger."""
    times, values = track
    if start > times[-1]:
        times.append(start)
        values.append(values[-1])
    times.append(end)
    values.append(value)


def dial_tracks() -> dict[str, Track]:
    """
    Retourne la piste de chaque cadran, par label.

    Les cadrans se déplient par groupes : d'abord tous, puis tous sauf le dernier, et ainsi
    de suite jusqu'au 1er seul. Chaque déplacement dure `animated_dial_duration`, suivi
    d'une petite pause. Après une pause plus longue en position finale, tous les cadrans
    reviennent ensemble à leur position initiale.
    """
    tracks = {}
    for i, (label, _) in enumerate(c.dials):
        track: Track = [0.0], [0.0]
        for phase, (count, angle) in enumerate(dial_moves()):
            if i < count:
                start = phase * step_period()
                move_to(
                    track, start, start + c.animated_dial_duration, track[1][-1] + angle,
                )
        move_to(track, reset_start(), total_duration(), 0.0)
        tracks[label] = track
    return tracks


def page_tracks() -> dict[str, Track]:
    """
    Retourne la piste de chaque feuillet du livret, par label.

    Les feuillets se déplient puis se replient un à un, en commençant par le dernier cadran
    (le rouge), séparés par la même petite pause. Ils se partagent la durée du dépliage du
    présentoir : les deux finissent donc ensemble. Ils ne bougent plus ensuite.
    """
    count = len(c.dials)
    # Chaque feuillet a une part égale, pause comprise : le dernier finit avec le dépliage
    period = (unfold_duration() + c.animated_step_pause) / count
    duration = period - c.animated_step_pause
    tracks = {}
    for i, (label, _) in enumerate(reversed(c.dials)):
        track: Track = [0.0], [0.0]
        start = i * period
        move_to(track, start, start + duration / 2, c.animated_page_angle)
        move_to(track, start + duration / 2, start + duration, 0.0)
        tracks[label] = track
    return tracks
