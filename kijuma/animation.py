"""Les pistes d'animation des cadrans et des feuillets du livret."""

from . import config as c
from .card import tick_step

Track = tuple[list[float], list[float]]  # instants et angles de rotation, en °


def dial_moves() -> list[tuple[int, float]]:
    """
    Retourne les déplacements successifs des cadrans : (nombre de cadrans, angle en °).

    Les cadrans bougent par groupes, chacun d'autant de traits que de participants de sa
    dernière mention : d'abord le 1er cadran seul, puis les 2 premiers, et ainsi de suite
    jusqu'à tous les cadrans. Les cadrans arrière bougent donc le plus, et le 1er finit sur
    le trait du maximum.
    """
    votes, step = c.viewer.animation.votes, tick_step()
    return [(i + 1, votes[i] * step) for i in range(len(votes))]


def dial_angles() -> list[float]:
    """Retourne l'angle final de chaque cadran, de l'arrière à l'avant, en °."""
    moves = dial_moves()
    return [sum(angle for count, angle in moves if i < count) for i in range(len(moves))]


def step_period() -> float:
    """Retourne l'écart entre les débuts de deux étapes : un déplacement et sa pause."""
    return c.viewer.animation.dial_duration + c.viewer.animation.step_pause


def unfold_duration() -> float:
    """Retourne la durée du dépliage : un déplacement par groupe, séparés par des pauses."""
    count = len(dial_moves())
    return (
        count * c.viewer.animation.dial_duration
        + (count - 1) * c.viewer.animation.step_pause
    )


def reset_start() -> float:
    """Retourne l'instant où les cadrans commencent à revenir en position initiale."""
    return unfold_duration() + c.viewer.animation.final_pause


def fold_step() -> float:
    """Retourne la durée d'un déplacement du retour : le repliement dure un dépliage."""
    return c.viewer.animation.dial_duration / len(dial_moves())


def fold_duration() -> float:
    """Retourne la durée du retour des cadrans, égale à celle d'un seul déplacement."""
    return len(dial_moves()) * fold_step()


def total_duration() -> float:
    """Retourne la durée des déplacements, jusqu'au retour des cadrans."""
    return reset_start() + fold_duration()


def end_time() -> float:
    """Retourne la fin de l'animation, après la toute dernière pause."""
    return total_duration() + c.viewer.animation.end_pause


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

    Les cadrans se déplient par groupes : d'abord le 1er seul, puis les 2 premiers, et ainsi
    de suite jusqu'à tous. Chaque déplacement dure `viewer.animation.dial_duration`, suivi
    d'une petite pause. Après une pause plus longue en position finale, les cadrans
    reviennent à leur position initiale par les mêmes déplacements, dans l'ordre inverse et
    sans pause : d'abord tous, puis tous sauf le dernier, et ainsi de suite jusqu'au 1er
    seul. Le retour entier dure autant qu'un seul déplacement. Une toute dernière pause
    termine l'animation.
    """
    moves = dial_moves()
    count = len(moves)
    tracks = {}
    for i, label in enumerate(c.materials.colored_paper.labels):
        track: Track = [0.0], [0.0]

        # Le dépliage : chaque déplacement entraîne les cadrans de rang inférieur à `moving`
        for phase, (moving, angle) in enumerate(moves):
            if i < moving:
                start = phase * step_period()
                move_to(
                    track,
                    start,
                    start + c.viewer.animation.dial_duration,
                    track[1][-1] + angle,
                )

        # Le retour, par les mêmes déplacements en sens inverse
        for step in range(count):
            moving, angle = moves[count - 1 - step]
            if i < moving:
                start = reset_start() + step * fold_step()
                move_to(
                    track,
                    start,
                    start + fold_step(),
                    track[1][-1] - angle,
                )

        track[0].append(end_time())
        track[1].append(track[1][-1])
        tracks[label] = track
    return tracks


def page_tracks() -> dict[str, Track]:
    """
    Retourne la piste de chaque feuillet du livret, par label.

    Les feuillets se déplient, restent dépliés le temps d'une petite pause, puis se
    replient, un à un, en commençant par le premier cadran (le vert foncé), avec une petite
    pause entre deux feuillets. Ils se partagent la durée du dépliage du présentoir : les
    deux finissent donc ensemble. Ils ne bougent plus ensuite.
    """
    count, pause = len(c.materials.colored_paper.labels), c.viewer.animation.step_pause

    # Chaque feuillet a une part égale, pause suivante comprise ; le dernier n'en a pas
    period = (unfold_duration() + pause) / count

    # Le feuillet s'ouvre, reste ouvert pendant la pause, puis se referme
    swing = (period - 2 * pause) / 2
    tracks = {}
    for i, label in enumerate(c.materials.colored_paper.labels):
        track: Track = [0.0], [0.0]
        start = i * period
        move_to(track, start, start + swing, -c.viewer.animation.booklet_pages_travel_angle)
        move_to(track, start + swing + pause, start + 2 * swing + pause, 0.0)
        tracks[label] = track
    return tracks
