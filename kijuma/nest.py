"""Range des patrons à plat sur une feuille, en minimisant la longueur utilisée."""

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from functools import reduce
from itertools import pairwise
from math import ceil, hypot
from typing import Literal, Protocol

import numpy as np
import numpy.typing as npt
from build123d import *
from build123d.topology import Shape

from . import config as c
from . import utils as u

logger = logging.getLogger(__name__)

Point = tuple[float, float]
Grid = npt.NDArray[np.bool_]  # vrai là où la grille est occupée
Floats = npt.NDArray[np.float64]
EXPORT_ROTATION_STEP = 15  # pas des rotations essayées pour ranger chaque pièce, en degrés
QUARTER_TURNS = [0.0, 90.0, 180.0, 270.0]  # rotations des pièces gravées, en degrés
EXPORT_RESOLUTION = 1  # taille des pixels de la grille de rangement
FOLD_STEP = 45  # angle d'un pli par trait de pliage, en degrés
MAX_FOLD_ANGLE = 180  # angle au-delà duquel un pli est refusé
DEFAULT_FOLD_ANGLE = 90  # angle d'un pli dont on ne dit rien : 2 traits
FOLD_EPSILON = 1e-6  # tolérance sur les angles des plis, en degrés
THRESHOLD = 0.5  # seuil entre un pixel vide et un pixel occupé, après convolution


def fold_line_count(angle: float) -> int:
    """
    Retourne le nombre de traits parallèles qui marquent un pli de `angle` degrés.

    Un trait de plus tous les 45° : 1 jusqu'à 45°, 2 jusqu'à 90°, 3 jusqu'à 135° et 4
    jusqu'à 180°. Au-delà, le pli est refusé.
    """
    if angle > MAX_FOLD_ANGLE + FOLD_EPSILON:
        message = (
            f"Pli de {angle:.1f}° : au-delà de {MAX_FOLD_ANGLE:.0f}°, il n'a pas de trait"
        )
        raise ValueError(message)
    return max(1, ceil(angle / FOLD_STEP - FOLD_EPSILON))


def parallel_folds(fold: Edge, gap: float, count: int) -> list[Edge]:
    """Retourne `count` lignes parallèles, écartées de `gap`, centrées sur le pli."""
    direction = fold.tangent_at(0.5)
    normal = Vector(-direction.Y, direction.X, 0)
    return [
        fold.moved(Location(normal * ((index - (count - 1) / 2) * gap)))
        for index in range(count)
    ]


def fold_lines(folds: list[Edge], gap: float, angles: Sequence[float] = ()) -> list[Edge]:
    """
    Retourne les lignes des plis, de `fold_line_count` chacun d'après son angle.

    Un pli sans angle est un pli de `DEFAULT_FOLD_ANGLE`. Avec un `gap` nul, un seul trait.
    """
    if not gap:
        return list(folds)
    return [
        line
        for index, fold in enumerate(folds)
        for line in parallel_folds(
            fold,
            gap,
            fold_line_count(angles[index] if index < len(angles) else DEFAULT_FOLD_ANGLE),
        )
    ]


class ShapeMap(Protocol):
    """Un changement de forme qui garde le type de la forme : un déplacement, un miroir."""

    def __call__[T: Shape](self, shape: T, /) -> T:
        """Retourne la forme changée."""
        ...


@dataclass
class Piece:
    """Le patron à plat d'une pièce : son contour de découpe et ses lignes de pliage."""

    label: str
    outline: Face  # surface du patron, pour le rangement
    cuts: list[Wire]  # traits de découpe : le contour, et les bords des tenons
    folds: list[Edge]  # plis vallée
    engravings: list[Wire] = field(default_factory=list)  # textes à graver ou imprimer
    color: str = ""  # nom de la couleur de la feuille de papier, vide si aucune
    mountain_folds: list[Edge] = field(default_factory=list)  # plis montagne
    fold_angles: list[float] = field(default_factory=list)  # angles des plis vallée
    mountain_angles: list[float] = field(default_factory=list)  # angles des plis montagne
    back: list[Wire] = field(
        default_factory=list,
    )  # gravures de l'autre face, vues du recto

    def valley_marks(self) -> list[Edge]:
        """
        Retourne les lignes qui marquent les plis vallée sur le SVG et le PDF.

        Chaque pli a un trait tous les 45° de son angle, ou un seul si l'écart
        `export.valley_line.gap` est nul.
        """
        return fold_lines(self.folds, c.export.valley_line.gap, self.fold_angles)

    def mountain_marks(self) -> list[Edge]:
        """Retourne les lignes des plis montagne, de `export.mountain_line`."""
        gap = c.export.mountain_line.gap
        return fold_lines(self.mountain_folds, gap, self.mountain_angles)

    def mapped(self, change: "ShapeMap") -> "Piece":
        """Retourne le patron dont toutes les formes sont changées par `change`."""
        return replace(
            self,
            outline=change(self.outline),
            cuts=[change(cut) for cut in self.cuts],
            folds=[change(fold) for fold in self.folds],
            mountain_folds=[change(fold) for fold in self.mountain_folds],
            engravings=[change(engraving) for engraving in self.engravings],
            back=[change(engraving) for engraving in self.back],
        )

    def moved(self, location: Location) -> "Piece":
        """Retourne le patron déplacé."""

        def move[T: Shape](shape: T) -> T:
            return shape.moved(location)

        return self.mapped(move)

    def mirrored(self, length: float) -> "Piece":
        """
        Retourne le patron en miroir, d'avant en arrière, sur une feuille de `length`.

        La feuille est retournée : ses plis vallée sont des plis montagne, et inversement.
        """
        return self.reflected(Plane.YZ, Location((length, 0, 0)))

    def turned_over(self, width: float) -> "Piece":
        """
        Retourne le patron en miroir, de haut en bas, sur une feuille de largeur `width`.

        La feuille est retournée autour de son axe horizontal : ses plis vallée sont des
        plis montagne, et inversement.
        """
        return self.reflected(Plane.XZ, Location((0, width, 0)))

    def reflected(self, plane: Plane, shift: Location) -> "Piece":
        """Retourne le patron symétrique par rapport à `plane`, puis déplacé de `shift`."""

        def flip[T: Shape](shape: T) -> T:
            return shape.mirror(plane).moved(shift)

        flipped = self.mapped(flip)
        return flipped.swapped()

    def swapped(self) -> "Piece":
        """Retourne le patron dont les plis vallée et montagne sont échangés."""
        return replace(
            self,
            folds=self.mountain_folds,
            mountain_folds=self.folds,
            fold_angles=self.mountain_angles,
            mountain_angles=self.fold_angles,
        )

    def rotated(self, angle: float) -> "Piece":
        """Retourne le patron pivoté de `angle` degrés, recalé dans l'angle (0, 0)."""
        moves = turn_moves(self.outline, angle)

        def turn[T: Shape](shape: T) -> T:
            return reduce(lambda placed, move: placed.moved(move), moves, shape)

        return self.mapped(turn)


def turn_moves(outline: Face, angle: float) -> list[Location]:
    """Retourne les déplacements qui pivotent le contour, puis le recalent en (0, 0)."""
    rotation = Rotation(0, 0, angle)
    box = outline.moved(rotation).bounding_box()
    return [rotation, Location((-box.min.X, -box.min.Y, 0))]


@dataclass
class Placement:
    """Un patron, déjà pivoté et recalé dans l'angle (0, 0), rangé sur la feuille."""

    piece: Piece
    position: tuple[float, float]

    def placed(self) -> Piece:
        """Retourne le patron à sa place sur la feuille."""
        return self.piece.moved(Location((*self.position, 0)))


@dataclass
class Sheet:
    """Une feuille rangée, nommée d'après son fichier."""

    name: str
    size: tuple[float, float]  # longueur et largeur
    placements: list[Placement]
    color: str = ""  # couleur du papier ou du carton, comme dans la config, sinon vide


def used_length(placements: Iterable[Placement]) -> float:
    """Retourne la longueur utilisée de la feuille : où le dernier patron finit, en mm."""
    # Le patron est calé dans l'angle (0, 0) : sa place décale simplement son bord droit
    return max(
        (p.position[0] + p.piece.outline.bounding_box().max.X for p in placements),
        default=0,
    )


def end_lines(
    placements: Iterable[Placement],
    size: tuple[float, float],
) -> list[tuple[Point, Point]] | None:
    """
    Retourne le rectangle qui entoure les patrons découpés, en mm, ou `None`.

    C'est leur bounding box, avec une marge `export.nesting.gap` de chaque côté, comme
    l'écart entre patrons entre eux, sans dépasser la feuille de taille `size`. Il n'est
    pas tracé s'il reste moins de `export.end_line.min_free` % de la longueur libre à sa
    droite.
    """
    cut = [p for p in placements if p.piece.cuts]
    if not cut:
        return None  # une feuille sans découpe, comme un verso, n'a pas de rectangle de fin
    length, width = size
    gap = c.export.nesting.gap
    boxes = [(p.position, p.piece.outline.bounding_box()) for p in cut]
    # Le patron est calé dans l'angle (0, 0) : sa place décale simplement son coin opposé
    left = max(min(x for (x, _), _ in boxes) - gap, 0)
    bottom = max(min(y for (_, y), _ in boxes) - gap, 0)
    right = min(max(x + box.max.X for (x, _), box in boxes) + gap, length)
    top = min(max(y + box.max.Y for (_, y), box in boxes) + gap, width)
    if length - right < length * c.export.end_line.min_free / 100:
        return None
    return [
        ((left, bottom), (right, bottom)),
        ((right, bottom), (right, top)),
        ((right, top), (left, top)),
        ((left, top), (left, bottom)),
    ]


@dataclass
class Spot:
    """Une place libre pour un patron, dans une orientation donnée (en pixels)."""

    right: int  # bord droit : ce que l'on cherche à minimiser
    column: int
    row: int
    angle: float
    grid: Grid

    @property
    def key(self) -> tuple[int, int, int]:
        """Retourne la clé de comparaison : la plus à gauche, puis la plus basse."""
        return self.right, self.column, self.row


def outline_segments(face: Face, resolution: float) -> list[tuple[float, ...]]:
    """Retourne les segments (x0, y0, x1, y1) qui approchent tous les bords de la face."""
    segments = []
    for wire in (face.outer_wire(), *face.inner_wires()):
        for edge in wire.edges():
            count = 1 if edge.geom_type == GeomType.LINE else ceil(edge.length / resolution)
            points = [edge.position_at(i / count) for i in range(count + 1)]
            segments += [(a.X, a.Y, b.X, b.Y) for a, b in pairwise(points)]
    return segments


def rasterize(face: Face, resolution: float) -> Grid:
    """Remplit une grille dont les pixels, de côté `resolution`, sont dans la face."""
    size = face.bounding_box().size
    width, height = ceil(size.X / resolution), ceil(size.Y / resolution)

    # Parité : chaque bord croisé par la ligne de pixels inverse l'état à partir de là
    toggles = np.zeros((height, width + 1), dtype=np.int8)
    for x0, y0, x1, y1 in outline_segments(face, resolution):
        if y0 == y1:
            continue
        low, high = sorted((y0, y1))
        rows = np.arange(ceil(low / resolution - 0.5), ceil(high / resolution - 0.5))
        rows = rows[(rows >= 0) & (rows < height)]
        x = x0 + ((rows + 0.5) * resolution - y0) * (x1 - x0) / (y1 - y0)
        columns = np.clip(np.ceil(x / resolution - 0.5).astype(int), 0, width)
        toggles[rows, columns] ^= 1
    return (np.cumsum(toggles, axis=1) % 2)[:, :width].astype(bool)


def fast_length(length: int) -> int:
    """Retourne la plus petite taille d'au moins `length` dont les facteurs sont 2, 3, 5."""
    # Une transformée de Fourier est bien plus rapide sur de telles tailles que sur
    # une taille quelconque, dont les facteurs premiers peuvent être grands
    best = 1 << (length - 1).bit_length()
    power5 = 1
    while power5 < best:
        power35 = power5
        while power35 < best:
            # Le plus petit multiple de `power35`, par une puissance de 2, au moins `length`
            quotient = -(-length // power35)
            best = min(best, power35 << (quotient - 1).bit_length())
            power35 *= 3
        power5 *= 5
    return best


def convolve(first: Floats, second: Floats) -> Floats:
    """Retourne la convolution complète de deux tableaux, par transformée de Fourier."""
    shape = [a + b - 1 for a, b in zip(first.shape, second.shape, strict=True)]

    # Le calcul est fait sur une taille rapide, plus grande : le surplus est écarté
    fast = [fast_length(n) for n in shape]
    full = np.fft.irfft2(np.fft.rfft2(first, fast) * np.fft.rfft2(second, fast), fast)
    return full[: shape[0], : shape[1]]


def dilate(grid: Grid, radius: int) -> Grid:
    """Retourne la grille, entourée de `radius` pixels, épaissie d'un disque de ce rayon."""
    span = np.arange(-radius, radius + 1)
    disc = (span[:, None] ** 2 + span[None, :] ** 2 <= radius**2).astype(float)
    padded = np.pad(grid.astype(float), radius)
    full = convolve(padded, disc)
    return (
        full[radius : radius + padded.shape[0], radius : radius + padded.shape[1]]
        > THRESHOLD
    )


@dataclass
class Spectrum:
    """La grille occupée et sa transformée de Fourier, pour chercher où poser une pièce."""

    grid: Grid  # la grille occupée, coupée à droite : au-delà, tout est libre
    fft: npt.NDArray[np.complex128]
    shape: tuple[int, int]  # taille de la transformée
    sheet: tuple[int, int]  # hauteur et largeur de la feuille entière

    @classmethod
    def of(cls, taken: Grid, reach: int, margin: int = 0) -> "Spectrum":
        """Retourne le spectre de `taken`, pour des pièces de `reach` pixels au plus."""
        # La feuille est remplie de gauche à droite : au-delà de la dernière colonne
        # occupée, ou de la marge, tout est libre, et une pièce n'y serait pas plus à
        # gauche qu'à son bord
        columns = np.flatnonzero(taken.any(axis=0))
        used = max(int(columns[-1]) + 1 if columns.size else 0, margin)
        grid = taken[:, : used + reach]

        # Pour les seules positions où la pièce est entière dans la grille, la transformée
        # n'a pas besoin d'être plus grande : le débordement circulaire n'y touche pas
        shape = (fast_length(grid.shape[0]), fast_length(grid.shape[1]))
        return cls(grid, np.fft.rfft2(grid.astype(float), shape), shape, taken.shape)

    def overlaps(self, piece: Grid) -> Floats:
        """Retourne, pour chaque position du coin de `piece`, les pixels superposés."""
        # La corrélation est la convolution avec la grille de la pièce retournée
        flipped = piece[::-1, ::-1].astype(float)
        full = np.fft.irfft2(self.fft * np.fft.rfft2(flipped, self.shape), self.shape)
        rows, columns = (
            a - b + 1 for a, b in zip(self.grid.shape, piece.shape, strict=True)
        )
        return full[piece.shape[0] - 1 :, piece.shape[1] - 1 :][:rows, :columns]


def stamp(taken: Grid, mask: Grid, row: int, column: int) -> None:
    """Marque `mask` comme occupé dans `taken`, son coin à (`row`, `column`)."""
    top, left = max(row, 0), max(column, 0)
    bottom = min(row + mask.shape[0], taken.shape[0])
    right = min(column + mask.shape[1], taken.shape[1])
    taken[top:bottom, left:right] |= mask[
        top - row : bottom - row,
        left - column : right - column,
    ]


def turned_outline(piece: Piece, angle: float) -> Face:
    """Retourne la surface du patron pivoté de `angle` degrés, recalée en (0, 0)."""
    return reduce(
        lambda face, move: face.moved(move),
        turn_moves(piece.outline, angle),
        piece.outline,
    )


Rasters = dict[tuple[int, float], Grid]  # grille d'un patron (par `id`) et d'un angle


def best_spot(
    taken: Spectrum,
    piece: Piece,
    angle: float,
    margin: int,
    rasters: Rasters | None = None,
) -> Spot | None:
    """
    Retourne la place libre la plus à gauche pour le patron pivoté de `angle`.

    La grille du patron, longue à calculer, est prise dans `rasters` si elle y est, et
    y est mise sinon : elle ne dépend pas de la feuille.
    """
    key = id(piece), angle
    if rasters is None or key not in rasters:
        grid = rasterize(turned_outline(piece, angle), EXPORT_RESOLUTION)
        if rasters is not None:
            rasters[key] = grid
    else:
        grid = rasters[key]
    height, width = taken.sheet
    rows, columns = grid.shape
    if rows > height - 2 * margin or columns > width - 2 * margin:
        return None
    free = taken.overlaps(grid) < THRESHOLD
    free[:margin, :] = False
    free[:, :margin] = False
    free[height - margin - rows + 1 :, :] = False
    free[:, width - margin - columns + 1 :] = False
    if not free.any():
        return None
    free_rows, free_columns = np.nonzero(free)

    # La feuille est remplie de gauche à droite : on minimise la longueur utilisée
    best = np.lexsort((free_rows, free_columns))[0]
    column, row = int(free_columns[best]), int(free_rows[best])
    return Spot(column + columns, column, row, angle, grid)


def find_spot(  # noqa: PLR0913, PLR0917
    taken: Grid,
    piece: Piece,
    angles: Iterable[float],
    span: int,
    margin: int,
    rasters: Rasters | None = None,
) -> Spot | None:
    """Retourne la meilleure place du patron sur la grille, dans l'une des orientations."""
    spectrum = Spectrum.of(taken, span, margin)
    spots = (best_spot(spectrum, piece, float(a), margin, rasters) for a in angles)
    return min((s for s in spots if s), key=lambda s: s.key, default=None)


def commit(taken: Grid, piece: Piece, spot: Spot, reach: int) -> Placement:
    """Réserve la place du patron sur la grille `taken`, et retourne son placement."""
    stamp(taken, dilate(spot.grid, reach), spot.row - reach, spot.column - reach)
    position = spot.column * EXPORT_RESOLUTION, spot.row * EXPORT_RESOLUTION
    return Placement(piece.rotated(spot.angle), position)


def find_piece_spot(
    taken: Grid,
    piece: Piece,
    step: float,
    border: int,
    rasters: Rasters | None = None,
) -> Spot | None:
    """
    Retourne la meilleure place du patron sur la grille `taken`, ou `None`.

    Une pièce gravée n'est tournée que par quarts de tour, pour que ses textes restent
    lisibles, à l'endroit ou couchés.
    """
    angles = QUARTER_TURNS if piece.engravings else np.arange(0, 360, step)

    # Quel que soit son angle, le patron tient dans un carré de côté sa diagonale
    size = piece.outline.bounding_box().size
    span = ceil(hypot(size.X, size.Y) / EXPORT_RESOLUTION) + 1
    return find_spot(taken, piece, angles, span, border, rasters)


def hex_color(color: str) -> str:
    """Retourne la couleur écrite en hexa dans la config sous la forme `#rrggbb`."""
    red, green, blue = (round(channel * 255) for channel in tuple(u.rgb(color))[:3])
    return f"#{red:02x}{green:02x}{blue:02x}"


LineName = Literal["cut", "valley", "mountain", "engrave", "end"]  # les types de trait


def line_style(name: LineName) -> tuple[float, str, str]:
    """
    Retourne l'épaisseur, la couleur et les pointillés d'une ligne de l'export.

    `name` est `cut`, `valley`, `mountain`, `engrave` ou `end` :
    `export.cut_line.color`, etc. L'épaisseur est celle de `export.lines.thickness`, et les
    pointillés, ceux de `export.lines.dashes` si le trait n'a pas les siens.
    """
    match name:
        case "cut":
            line = c.export.cut_line
        case "valley":
            line = c.export.valley_line
        case "mountain":
            line = c.export.mountain_line
        case "engrave":
            line = c.export.engrave_line
        case "end":
            line = c.export.end_line
    dashes: str = getattr(line, "dashes", c.export.lines.dashes)
    return c.export.lines.thickness, hex_color(line.color), dashes


def sheet_size(material: Literal["cardboard", "paper"]) -> tuple[float, float]:
    """Retourne la largeur et la hauteur de la feuille `cardboard` ou `paper`."""
    sheet = c.materials.cardboard if material == "cardboard" else c.materials.paper
    return sheet.width, sheet.height


def nest(  # noqa: PLR0913, PLR0917
    pieces: list[Piece],
    sheet: tuple[float, float] | None = None,
    gap: float | None = None,
    margin: float | None = None,
    step: float = EXPORT_ROTATION_STEP,
    first_sheet: Sequence[Piece] = (),
) -> list[list[Placement]]:
    """
    Range les patrons sur des feuilles, en minimisant la longueur utilisée de chacune.

    Les patrons sont rangés du plus grand au plus petit, chacun sur la première feuille où
    il tient, dans l'orientation et à la place libre qui la raccourcissent le moins. Une
    nouvelle feuille est ouverte quand il ne tient sur aucune autre. L'espace est une
    grille de pixels : les patrons sont épaissis de `gap` pour garder cet écart avec leurs
    voisins. Ils ne sont que pivotés, jamais retournés, et ceux qui portent des
    gravures ne le sont que par quarts de tour. Les patrons de `first_sheet` sont rangés
    sur la première feuille, et nulle part ailleurs : dans les trous laissés par les autres
    patrons, sinon avant eux. Lève ValueError si un patron ne tient pas même sur une
    feuille vide.

    Sans `sheet`, `gap` ni `margin`, ce sont ceux de la config, lus à chaque appel : la
    feuille de carton, `export.nesting.gap` et `export.nesting.margin`.
    """
    sheet = sheet or sheet_size("cardboard")
    gap = c.export.nesting.gap if gap is None else gap
    margin = c.export.nesting.margin if margin is None else margin
    resolution = EXPORT_RESOLUTION
    shape = ceil(sheet[1] / resolution), ceil(sheet[0] / resolution)
    reach, border = ceil(gap / resolution) + 1, ceil(margin / resolution)
    logger.info("Rangement de %d pièces, rotations de %g°", len(pieces), step)
    big = sorted(pieces, key=lambda p: -p.outline.area)
    reserved = {id(piece) for piece in first_sheet}
    rasters: Rasters = {}  # les grilles des patrons, communes à toutes les feuilles

    def pack(ordered: list[Piece]) -> list[list[Placement]]:
        """Range les patrons dans cet ordre, ceux de `first_sheet` sur la 1ère feuille."""
        grids: list[Grid] = []  # la grille occupée de chaque feuille
        sheets: list[list[Placement]] = []
        for piece in ordered:
            # Les feuilles déjà ouvertes sont essayées d'abord, puis une feuille vide
            opened = list(zip(grids, sheets, strict=True))
            candidates = opened[:1] if id(piece) in reserved else opened

            found = next(
                (
                    (taken, placements, spot)
                    for taken, placements in candidates
                    if (spot := find_piece_spot(taken, piece, step, border, rasters))
                ),
                None,
            )
            if found:
                taken, placements, spot = found
            else:
                if opened and id(piece) in reserved:
                    message = f"{piece.label} ne tient pas sur la première feuille"
                    raise ValueError(message)
                taken, placements = np.zeros(shape, dtype=bool), []
                spot = find_piece_spot(taken, piece, step, border, rasters)
                if spot is None:
                    message = f"{piece.label} ne tient pas sur la feuille {sheet}"
                    raise ValueError(message)
                grids.append(taken)
                sheets.append(placements)

            number = 1 + next(i for i, s in enumerate(sheets) if s is placements)
            logger.info(
                "Rangement de %s : %.0f°, feuille %d",
                piece.label,
                spot.angle,
                number,
            )
            placements.append(commit(taken, piece, spot, reach))
        return sheets

    # Les patrons de la première feuille se rangent d'abord dans les trous laissés par les
    # autres : les placer en premier gêne le rangement des grands. S'ils n'y tiennent pas,
    # ils sont réservés avant tous les autres
    if not first_sheet:
        return pack(big)
    try:
        return pack([*big, *first_sheet])
    except ValueError:
        return pack([*first_sheet, *big])
