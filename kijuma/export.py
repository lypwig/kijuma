"""Exporte en SVG les patrons à plat de toutes les pièces, rangés sur une feuille."""

import logging
from dataclasses import dataclass
from pathlib import Path

from build123d import *

from . import config as c
from .nest import (
    Piece,
    Placement,
    Sheet,
    nest,
    sheet_size,
    used_length,
)
from .pdf import write_pdf
from .pieces import calibration_pieces, flat_pieces, paper_pieces
from .svg import export_svg
from .wrap import wrap_corner_marks, wrap_cuts

logger = logging.getLogger(__name__)


CARDBOARD_FILE = "carton.svg"
PAPER_FILE = "papier.svg"
PDF_FILE = "apercu.pdf"


LOG_HANDLER = logging.StreamHandler()
LOG_HANDLER.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))


def setup_logging() -> None:
    """
    Affiche les messages de ce module, mais pas ceux, très bavards, de build123d.

    Peut être appelée plusieurs fois : le même afficheur n'est ajouté qu'une fois.
    """
    package = logging.getLogger(__package__)
    if LOG_HANDLER not in package.handlers:
        package.addHandler(LOG_HANDLER)
    package.setLevel(logging.INFO)


def sheet_path(path: Path, index: int, count: int) -> Path:
    """Retourne le fichier de la feuille `index` (de 0) parmi `count` : `path` si seule."""
    return path if count == 1 else path.with_stem(f"{path.stem}-{index + 1}")


def write_sheets(  # noqa: PLR0913
    sheets: list[list[Placement]],
    path: Path,
    size: tuple[float, float],
    *,
    mirror: bool = False,
    color: str = "",
    paths: list[Path] | None = None,
) -> list[Sheet]:
    """
    Écrit un SVG par feuille, numérotés si plusieurs, et retourne les feuilles.

    `color` est celle de la matière des feuilles, que le PDF prend pour fond. Les
    fichiers sont `paths` s'ils sont donnés, sinon ceux de `path` numérotés.
    """
    paths = paths or [sheet_path(path, i, len(sheets)) for i in range(len(sheets))]
    for sheet_file, placements in zip(paths, sheets, strict=True):
        logger.info("Écriture de %s", sheet_file)
        export_svg(placements, str(sheet_file), size, mirror=mirror)
    return [
        Sheet(sheet_file.stem, size, placements, color)
        for sheet_file, placements in zip(paths, sheets, strict=True)
    ]


def verso_placements(placements: list[Placement], width: float) -> list[Placement]:
    """
    Retourne les gravures du verso des patrons rangés, sans découpe, et en miroir.

    La feuille de largeur `width` est retournée autour de son axe horizontal (haut-bas)
    pour graver l'autre face : chaque gravure est symétrique de sa place au recto, mais
    reste lisible.
    """
    versos = []
    for placement in placements:
        placed = placement.placed()
        if placed.back:
            piece = Piece(placed.label, placed.outline, [], [], placed.back)
            versos.append(Placement(piece.turned_over(width), (0, 0)))
    return versos


def write_double_sided(
    sheets: list[list[Placement]],
    path: Path,
    size: tuple[float, float],
    color: str,
) -> list[Sheet]:
    """
    Écrit les feuilles `-recto` avec leur découpe, puis les feuilles `-verso`.

    Une feuille `-verso` n'a que les gravures de l'autre face des pièces de la feuille
    `-recto` de même numéro, en miroir et sans découpe : elle ne manque que si la feuille
    n'a aucune pièce à 2 faces.
    """
    recto, verso = (path.with_stem(f"{path.stem}-{side}") for side in ("recto", "verso"))
    written = write_sheets(sheets, recto, size, color=color)
    backs = [(i, verso_placements(s, size[1])) for i, s in enumerate(sheets)]
    backs = [(i, placements) for i, placements in backs if placements]
    paths = [sheet_path(verso, i, len(sheets)) for i, _ in backs]
    return written + write_sheets(
        [placements for _, placements in backs],
        verso,
        size,
        color=color,
        paths=paths,
    )


def export_cardboard(
    path: Path,
    size: tuple[float, float] | None = None,
    booklets: int | None = None,
    test_pieces: int | None = None,
) -> list[Sheet]:
    """
    Range les patrons du présentoir et du livret sur du carton, et les écrit.

    Les platines de test sont sur la première feuille seulement. Les SVG sont en miroir
    si `export.cardboard_sheet.mirror`.
    """
    size = size or sheet_size("cardboard")
    sheets = nest(
        flat_pieces(booklets),
        sheet=size,
        first_sheet=calibration_pieces(test_pieces),
    )
    written = write_sheets(
        sheets,
        path,
        size,
        mirror=c.export.cardboard_sheet.mirror,
        color=c.materials.cardboard.color,
    )
    for placements in sheets:
        used = used_length(placements)
        area = sum(p.piece.outline.area for p in placements)
        logger.info("%d pièces, longueur utilisée %.0f mm", len(placements), used)
        if used:
            logger.info("Taux d'utilisation : %.0f %%", 100 * area / (used * size[1]))
    return written


def color_size(rank: int) -> tuple[float, float]:
    """Retourne la largeur et la hauteur de la feuille de la couleur de rang `rank`."""
    sheet = c.materials.colored_paper.sizes[rank]
    return sheet["width"], sheet["height"]


@dataclass
class PaperGroup:
    """Des pièces rangées ensemble : sur les feuilles d'un fichier, de cette taille."""

    pieces: list[Piece]
    path: Path
    size: tuple[float, float]
    color: str  # couleur du papier des feuilles
    double_sided: bool  # jauges gravées recto et verso


def paper_groups(
    pieces: list[Piece],
    path: Path,
    size: tuple[float, float] | None = None,
) -> list[PaperGroup]:
    """
    Retourne les groupes de pièces de papier qui se rangent ensemble.

    Un seul groupe sans `export.paper_sheet.by_color`. Sinon un groupe par couleur de
    cadran, avec les pages du livret de cette couleur, dans un fichier à son nom, de la
    taille de `materials.colored_paper.sizes` (sauf si `size` est donnée), puis le groupe
    des pièces sans couleur : seul à avoir les jauges recto verso.
    """
    sheet = size or sheet_size("paper")
    paper = c.materials.paper.color
    double_sided = c.export.paper_sheet.double_sided
    if not c.export.paper_sheet.by_color:
        return [PaperGroup(pieces, path, sheet, paper, double_sided)]
    groups = []
    names = [*c.materials.colored_paper.labels, ""]
    for rank, name in enumerate(names):
        group = [p for p in pieces if p.color == name]
        if not group:
            continue
        if not name:  # les pièces sans couleur : papier ordinaire, à 2 faces si voulu
            groups.append(PaperGroup(group, path, sheet, paper, double_sided))
            continue
        stem = f"{path.stem}-{name.lower().replace(' ', '-')}"
        fit = size or color_size(rank)
        color = c.materials.colored_paper.colors[rank]
        groups.append(
            PaperGroup(group, path.with_stem(stem), fit, color, double_sided=False),
        )
    return groups


def export_paper(  # noqa: PLR0913, PLR0917
    path: Path,
    proposals: list[str] | None = None,
    cards: list[int] | None = None,
    size: tuple[float, float] | None = None,
    booklets: int | None = None,
    test_pieces: int | None = None,
) -> list[Sheet]:
    """
    Range les cadrans, libellés, jauges et pages sur des feuilles de papier, et les écrit.

    Les platines de test sont sur la première feuille seulement. Avec
    `export.paper_sheet.by_color`, chaque couleur de cadran a ses feuilles, avec les pages
    du livret de cette couleur, dans un fichier à son nom, de la taille de
    `materials.colored_paper.sizes` : les autres pièces sont à part, sur la feuille de
    `materials.paper`.

    Avec `export.paper_sheet.double_sided`, les jauges sont 2 par papier. Les feuilles de ce
    papier sont `-recto`, avec la gravure du recto et les découpes, et `-verso`, avec la
    seule gravure du verso, en miroir : on la grave après avoir retourné la feuille de haut
    en bas.
    """
    tests = calibration_pieces(test_pieces)
    written: list[Sheet] = []
    groups = paper_groups(paper_pieces(proposals, cards, booklets), path, size)
    for group in groups:
        write = write_double_sided if group.double_sided else write_sheets
        # Les platines de test sont sur la première feuille du premier groupe
        first = tests if not written else ()
        sheets = nest(group.pieces, sheet=group.size, first_sheet=first)
        written += write(sheets, group.path, group.size, color=group.color)
    return written


def check_config() -> set[str]:
    """
    Vérifie la config et retourne ce qui est exporté : `cardboard`, `paper` et `pdf`.

    Lève ValueError s'il n'y a ni carton ni papier exporté, s'il n'y a pas une couleur et
    une taille de feuille par mention, si un nombre d'exemplaires est négatif, ou si les
    fentes et les traits gravés du présentoir ne tiennent pas avec leurs réglages.
    """
    exported = {
        sheet
        for sheet, chosen in (
            ("cardboard", c.export.cardboard_sheet.enable),
            ("paper", c.export.paper_sheet.enable),
            ("pdf", c.export.pdf.enable),
        )
        if chosen
    }
    if not exported & {"cardboard", "paper"}:
        msg = (
            "il faut exporter au moins le carton (export.cardboard_sheet.enable) "
            "ou le papier (export.paper_sheet.enable)"
        )
        raise ValueError(msg)
    labels, colors = c.materials.colored_paper.labels, c.materials.colored_paper.colors
    if len(labels) != len(colors):
        msg = (
            f"materials.colored_paper.labels ({len(labels)}) et .colors ({len(colors)}) "
            "doivent avoir la même taille"
        )
        raise ValueError(msg)
    if len(c.materials.colored_paper.sizes) != len(labels):
        msg = (
            "materials.colored_paper.sizes doit avoir une taille par couleur "
            "(materials.colored_paper.labels)"
        )
        raise ValueError(msg)
    amounts = {
        "merit_profile.general.amount": c.merit_profile.general.amount,
        "booklet.general.amount": c.booklet.general.amount,
        "accessories.test_board.amount": c.accessories.test_board.amount,
    }
    for name, amount in amounts.items():
        if amount < 0:
            msg = f"{name} ne peut pas être négatif"
            raise ValueError(msg)
    # Les fentes et les coins gravés lèvent ValueError quand leurs réglages sont incohérents
    wrap_cuts()
    wrap_corner_marks()
    return exported


def export(folder: Path) -> None:
    """Écrit dans `folder` ce que dit la config : SVG du carton et du papier, PDF."""
    exported = check_config()
    setup_logging()
    folder.mkdir(parents=True, exist_ok=True)
    sheets: list[Sheet] = []
    if "cardboard" in exported:
        sheets += export_cardboard(folder / CARDBOARD_FILE)
    if "paper" in exported:
        sheets += export_paper(folder / PAPER_FILE)
    if "pdf" in exported:
        write_pdf(sheets, folder / PDF_FILE)
