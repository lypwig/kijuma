"""Vérifie les outils de calcul du rangement des pièces."""

from dataclasses import replace
from functools import partial

import numpy as np
import pytest
from build123d import Edge, Face, Location, Plane, Wire
from build123d.topology import Shape

from kijuma import config as c
from kijuma.nest import (
    Piece,
    Placement,
    Spectrum,
    convolve,
    end_lines,
    fast_length,
    rasterize,
)
from kijuma.nest import nest as nest_pieces

MARGIN = 5  # marge fixe, pour que ces feuilles de 60 mm ne dépendent pas de la config
nest = partial(nest_pieces, margin=MARGIN)


def is_smooth(n: int) -> bool:
    """Retourne si les seuls facteurs premiers de `n` sont 2, 3 et 5."""
    for factor in (2, 3, 5):
        while n % factor == 0:
            n //= factor
    return n == 1


@pytest.mark.parametrize("length", [1, 2, 7, 97, 211, 1009, 2999])
def test_fast_length_is_the_smallest_smooth_size(length: int) -> None:
    """La taille rapide est la plus petite, d'au moins `length`, aux facteurs 2, 3 et 5."""
    size = fast_length(length)
    assert size >= length
    assert is_smooth(size)
    assert not any(is_smooth(n) for n in range(length, size))


def test_convolve_matches_the_direct_computation() -> None:
    """La convolution par transformée de Fourier égale le calcul direct."""
    rng = np.random.default_rng(0)
    first, second = rng.random((7, 11)), rng.random((3, 4))
    direct = np.zeros((9, 14))
    for row, column in np.ndindex(second.shape):
        direct[row : row + 7, column : column + 11] += first * second[row, column]
    assert convolve(first, second) == pytest.approx(direct)


def test_spectrum_counts_overlapping_pixels_at_every_position() -> None:
    """Le spectre donne, à chaque position, le nombre exact de pixels superposés."""
    rng = np.random.default_rng(1)
    taken = np.zeros((20, 30), dtype=bool)
    taken[:, :12] = rng.integers(0, 2, (20, 12)).astype(bool)
    piece = rng.integers(0, 2, (5, 6)).astype(bool)
    counts = Spectrum.of(taken, 6).overlaps(piece)
    # La grille est coupée à 12 + 6 colonnes : la dernière colonne occupée, plus la portée
    assert counts.shape == (16, 18 - 6 + 1)
    for row, column in np.ndindex(counts.shape):
        window = taken[row : row + 5, column : column + 6]
        assert counts[row, column] == pytest.approx(np.sum(window & piece), abs=1e-6)


def square(size: float) -> Piece:
    """Retourne le patron d'un carré de côté `size`, sans pliage."""
    outline = Face.make_rect(size, size).moved(Location((size / 2, size / 2, 0)))
    return Piece(f"Carré {size:g}", outline, [outline.outer_wire()], [])


def full_piece() -> Piece:
    """Retourne un patron dont chaque liste de formes a un trait, à (1, 1) - (2, 1)."""
    line = Edge.make_line((1, 1), (2, 1))
    wire = Wire([line])
    outline = Face.make_rect(10, 4).moved(
        Location((5, 2, 0)),
    )  # pas un carré : tourné, il change
    return replace(
        Piece("Rectangle", outline, [outline.outer_wire()], []),
        folds=[line],
        mountain_folds=[line],
        engravings=[wire],
        back=[wire],
    )


def piece_shapes(piece: Piece) -> list[Shape]:
    """Retourne toutes les formes d'un patron, chaque liste étant à part."""
    return [
        piece.outline,
        *piece.cuts,
        *piece.folds,
        *piece.mountain_folds,
        *piece.engravings,
        *piece.back,
    ]


def test_piece_moves_every_one_of_its_shapes() -> None:
    """Déplacer, pivoter ou refléter un patron change toutes ses formes, sans oubli."""
    piece = full_piece()
    for changed in (
        piece.moved(Location((5, 0, 0))),
        piece.rotated(90),
        piece.reflected(Plane.YZ, Location((20, 0, 0))),
    ):
        for before, after in zip(piece_shapes(piece), piece_shapes(changed), strict=True):
            assert after.bounding_box().center() != before.bounding_box().center()


def test_piece_reflection_swaps_valley_and_mountain_folds() -> None:
    """Le miroir échange les plis vallée et montagne, sans toucher les autres formes."""
    piece = replace(
        square(10),
        folds=[Edge.make_line((0, 0), (1, 0))],
        mountain_folds=[Edge.make_line((0, 5), (1, 5))],
    )
    flipped = piece.mirrored(10)
    assert pytest.approx(5) == flipped.folds[0].center().Y
    assert pytest.approx(0) == flipped.mountain_folds[0].center().Y


def test_nest_opens_a_new_sheet_when_pieces_do_not_fit() -> None:
    """Les patrons qui ne tiennent plus sur une feuille vont sur la suivante."""
    # Chaque carré remplit presque la feuille, deux ne tiennent donc jamais ensemble
    sheets = nest([square(40), square(41), square(42)], sheet=(60, 60), step=90)
    assert [len(s) for s in sheets] == [1, 1, 1]
    # Une feuille plus grande les range tous ensemble
    assert len(nest([square(10)] * 3, sheet=(60, 60), step=90)) == 1


def test_nest_fills_earlier_sheets_first() -> None:
    """Un petit patron prend la place restée libre sur une feuille déjà ouverte."""
    sheets = nest([square(30), square(30), square(5)], sheet=(60, 60), step=90)
    assert sorted(len(s) for s in sheets) == [1, 2]


def test_nest_rejects_a_piece_larger_than_the_sheet() -> None:
    """Un patron qui ne tient pas même seul sur une feuille est une erreur."""
    with pytest.raises(ValueError, match="ne tient pas"):
        nest([square(80)], sheet=(60, 60), step=90)


def test_nest_reads_the_config_at_each_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sans `margin` ni `gap` donnés, la config est lue à l'appel, pas à l'import."""
    assert len(nest_pieces([square(10)], sheet=(60, 60), step=90)) == 1
    monkeypatch.setattr(c.export.nesting, "margin", 40)
    with pytest.raises(ValueError, match="ne tient pas"):
        nest_pieces([square(10)], sheet=(60, 60), step=90)


def test_nest_rasterizes_each_piece_and_angle_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Une pièce essayée sur plusieurs feuilles n'est pas rastérisée à chaque fois."""
    calls: list[int] = []
    original = rasterize

    def counted(face: Face, resolution: float) -> np.ndarray:
        calls.append(1)
        return original(face, resolution)

    monkeypatch.setattr("kijuma.nest.rasterize", counted)
    pieces = [square(40), square(41), square(42)]
    assert len(nest(pieces, sheet=(60, 60), step=90)) == len(pieces)
    # 3 pièces, 4 angles : la 3e est essayée sur 2 feuilles, puis sur une vide
    assert len(calls) == len(pieces) * 4


def placed_square(size: float) -> Placement:
    """Retourne le carré de côté `size`, rangé dans l'angle (0, 0) de la feuille."""
    return Placement(square(size), (0, 0))


def test_end_lines_form_a_rectangle_around_the_pieces() -> None:
    """Le rectangle de fin suit la bounding box des pièces, à `gap` de chaque côté."""
    gap = c.export.nesting.gap
    x = 10 + gap
    lines = end_lines([placed_square(10)], (100, 50))
    assert lines == [
        ((0, 0), (x, 0)),
        ((x, 0), (x, x)),
        ((x, x), (0, x)),
        ((0, x), (0, 0)),
    ]


def test_end_lines_are_dropped_when_little_sheet_is_left() -> None:
    """Sans la part de feuille libre minimale, il n'y a pas de rectangle de fin."""
    length = 100
    free = c.export.end_line.min_free / 100 * length
    # Juste assez libre : le rectangle est là
    enough = length - free - c.export.nesting.gap
    assert end_lines([placed_square(enough)], (length, 50))
    # Un peu moins : il disparaît
    assert end_lines([placed_square(enough + 1)], (length, 50)) is None


def text_bar(length: float, width: float) -> Piece:
    """Retourne le patron d'une barre `length` x `width`, avec un texte gravé."""
    outline = Face.make_rect(length, width).moved(Location((length / 2, width / 2, 0)))
    text = outline.outer_wire()
    return Piece("Barre", outline, [outline.outer_wire()], [], [text])


def test_nest_turns_an_engraved_piece_by_quarter_turns_to_save_length() -> None:
    """Un patron gravé est couché ou debout, selon ce qui raccourcit le plus la feuille."""
    # Debout, il est deux fois moins long : il est tourné d'un quart de tour
    narrow = nest([text_bar(40, 20)], sheet=(60, 60), step=45)
    size = narrow[0][0].piece.outline.bounding_box().size
    assert (round(size.X), round(size.Y)) == (20, 40)
    # Déjà debout, il reste comme il est
    upright = nest([text_bar(20, 40)], sheet=(60, 60), step=45)
    size = upright[0][0].piece.outline.bounding_box().size
    assert (round(size.X), round(size.Y)) == (20, 40)


def test_nest_fits_an_engraved_piece_only_turned() -> None:
    """Un patron gravé trop long pour la feuille y tient tourné, ou est refusé."""
    sheets = nest([text_bar(20, 80)], sheet=(100, 60), step=45)
    box = sheets[0][0].piece.outline.bounding_box()
    assert (round(box.size.X), round(box.size.Y)) == (80, 20)
    with pytest.raises(ValueError, match="ne tient pas"):
        nest([text_bar(20, 80)], sheet=(60, 60), step=45)


def test_nest_puts_the_first_sheet_pieces_on_the_first_sheet_only() -> None:
    """Les patrons de `first_sheet` vont sur la première feuille, et pas sur les autres."""
    pieces = [square(40), square(41), square(42)]
    sheets = nest(pieces, sheet=(60, 60), step=90, first_sheet=[square(5)])
    assert [len(s) for s in sheets] == [2, 1, 1]
    assert square(5).label in [p.piece.label for p in sheets[0]]


def test_nest_opens_a_sheet_for_the_first_sheet_pieces_alone() -> None:
    """Sans autre patron, ceux de `first_sheet` ouvrent la première feuille."""
    assert [len(s) for s in nest([], sheet=(60, 60), first_sheet=[square(5)])] == [1]


def test_nest_rejects_first_sheet_pieces_that_do_not_fit_on_it() -> None:
    """Un patron de `first_sheet` qui ne tient pas sur la première feuille : erreur."""
    with pytest.raises(ValueError, match="première feuille"):
        nest([], sheet=(60, 60), step=90, first_sheet=[square(40), square(40)])
