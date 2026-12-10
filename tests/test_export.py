"""Vérifie le rangement des patrons sur la feuille et l'export SVG."""

import logging
import re
from collections.abc import Callable
from itertools import combinations, pairwise
from math import hypot, pi
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import pytest
from build123d import *
from PIL import ImageColor

from kijuma import card
from kijuma import config as c
from kijuma import utils as u
from kijuma.booklet import bend_length, leaf, spine_width
from kijuma.booklet import width as booklet_width
from kijuma.dial import dial_angle, dial_sheet, engraving_marks
from kijuma.export import (
    CARDBOARD_FILE,
    LOG_HANDLER,
    PAPER_FILE,
    PDF_FILE,
    check_config,
    export_cardboard,
    export_paper,
    paper_groups,
    setup_logging,
    sheet_path,
)
from kijuma.flat import flat_piece, flat_placement, inverted
from kijuma.label import label_text
from kijuma.layout import top_arc_radius
from kijuma.nest import (
    EXPORT_RESOLUTION,
    Piece,
    Placement,
    Point,
    end_lines,
    fold_line_count,
    fold_lines,
    hex_color,
    line_style,
    nest,
    parallel_folds,
    used_length,
)
from kijuma.pieces import (
    calibration_piece,
    calibration_pieces,
    calibration_smileys,
    card_pairs,
    cover_piece,
    dial_pieces,
    flat_pieces,
    paper_pieces,
)
from kijuma.smiley import mood, smiley_lines
from kijuma.svg import export_svg, group_ids
from kijuma.wrap import back_strokes, wrap_corner_marks

EYES_AND_MOUTH = 3
TOLERANCE = 1e-3  # mm
ARC_TOLERANCE = 0.4  # mm, écart toléré entre l'arc gravé et le rayon de la base
ROTATION_STEP = 90  # pas grossier, pour que le test reste rapide
SHEET = (1000, 700)  # feuille assez grande pour tout ranger, quelle que soit la config
# Les patrons des cadrans, puis du fond, sont les premiers du papier
DIALS = len(c.materials.colored_paper.mentions) + 1
# Feuille où un cadran et le fond tiennent, mais pas tout le papier
SMALL_SHEET = (260, 180)


@pytest.fixture(scope="module")
def placements() -> list[Placement]:
    """Les patrons du présentoir et des cadrans, rangés sur l'unique feuille nécessaire."""
    (sheet,) = nest(flat_pieces(), sheet=SHEET, step=ROTATION_STEP)
    return sheet


def placed_outlines(placements: list[Placement]) -> list[Face]:
    """Retourne les contours de découpe, à leur place sur la feuille."""
    return [p.placed().outline for p in placements]


def test_every_piece_is_placed(placements: list[Placement]) -> None:
    """Le présentoir et la couverture du livret ont un patron, en carton."""
    labels = sorted(p.piece.label for p in placements)
    assert labels == sorted(
        [c.merit_profile.display_stand.group_label, c.booklet.cover.group_label],
    )


def test_dials_are_cut_in_paper() -> None:
    """Chaque cadran, puis le fond, a son patron en papier, avant les libellés et jauges."""
    labels = [p.label for p in paper_pieces()]
    assert labels[:DIALS] == [
        *u.dial_labels(),
        c.merit_profile.backdrop.group_label,
    ]
    assert not set(u.dial_labels()) & {p.label for p in flat_pieces()}


def test_pieces_stay_apart(placements: list[Placement]) -> None:
    """Deux patrons sont séparés d'au moins l'écart demandé, à un pixel près."""
    outlines = placed_outlines(placements)
    gap = min(a.distance_to(b) for a, b in combinations(outlines, 2))
    assert gap >= c.export.nesting.gap - EXPORT_RESOLUTION


def test_pieces_stay_within_margins(placements: list[Placement]) -> None:
    """Les patrons restent dans la feuille, à distance de son bord."""
    length, width = SHEET
    margin = c.export.nesting.margin - EXPORT_RESOLUTION
    for outline in placed_outlines(placements):
        box = outline.bounding_box()
        assert margin <= box.min.X <= box.max.X <= length - margin
        assert margin <= box.min.Y <= box.max.Y <= width - margin


def svg_layers(root: ET.Element) -> dict[str, list[ET.Element]]:
    """Retourne les tracés de chaque type de calque, toutes pièces confondues."""
    layers: dict[str, list[ET.Element]] = {}
    for group in root.iter("{http://www.w3.org/2000/svg}g"):
        kind = (group.get("id") or "").rpartition("/")[2]
        # Les groupes de pièces n'ont que des calques, les calques que des tracés
        layers.setdefault(kind, []).extend(c for c in group if not c.tag.endswith("}g"))
    return layers


def test_svg_has_a_group_per_piece(placements: list[Placement], tmp_path: Path) -> None:
    """Chaque pièce a son groupe, directement à la racine, avec ses propres calques."""
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    groups = {g.get("id"): g for g in root}
    assert sorted(map(str, groups)) == sorted([*(p.piece.label for p in placements), "Fin"])
    for label, group in groups.items():
        if label == "Fin":
            continue
        ids = [layer.get("id") for layer in group]
        assert ids
        assert all(i is not None and i.startswith(f"{label}/") for i in ids)
        assert f"{label}/Decoupe" in ids
        # Le groupe a l'axe Y vers le haut, comme le groupe qui englobait tout avant
        assert group.get("transform") == "scale(1,-1)"


def line_ends(line: ET.Element) -> tuple[Point, Point]:
    """Retourne les 2 bouts d'une balise `line` SVG, en mm."""
    return (
        (float(line.get("x1", "")), float(line.get("y1", ""))),
        (float(line.get("x2", "")), float(line.get("y2", ""))),
    )


def test_svg_has_a_rectangle_where_the_placement_ends(
    placements: list[Placement],
    tmp_path: Path,
) -> None:
    """Le groupe `Fin` a le rectangle qui entoure les pièces, à `gap` de chaque côté."""
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    (end,) = (g for g in root if g.get("id") == "Fin")
    (layer,) = end
    box = Compound(children=placed_outlines(placements)).bounding_box()
    gap = c.export.nesting.gap
    left, bottom = max(box.min.X - gap, 0), max(box.min.Y - gap, 0)
    right = min(box.max.X + gap, SHEET[0])
    top = min(box.max.Y + gap, SHEET[1])
    expected = [
        ((left, bottom), (right, bottom)),
        ((right, bottom), (right, top)),
        ((right, top), (left, top)),
        ((left, top), (left, bottom)),
    ]
    assert len(layer) == len(expected)
    for want, got in zip(expected, layer, strict=True):
        for (wx, wy), (gx, gy) in zip(want, line_ends(got), strict=True):
            assert (wx, wy) == pytest.approx((gx, gy), abs=TOLERANCE)
    red, green, blue = ImageColor.getrgb(hex_color(c.export.end_line.color))[:3]
    assert layer.get("stroke") == f"rgb({red},{green},{blue})"


def test_svg_has_no_end_line_when_the_sheet_is_nearly_full(
    placements: list[Placement],
    tmp_path: Path,
) -> None:
    """Quand il reste trop peu de feuille après les pièces, il n'y a pas de groupe `Fin`."""
    path = tmp_path / "kijuma.svg"
    length = used_length(placements) + c.export.nesting.gap + 1
    export_svg(placements, str(path), (length, SHEET[1]))
    root = ET.parse(path).getroot()  # noqa: S314
    assert "Fin" not in [g.get("id") for g in root]


def test_mirrored_piece_is_flipped_along_the_sheet_length(
    placements: list[Placement],
) -> None:
    """Le patron en miroir échange la gauche et la droite de la feuille, pas la hauteur."""
    length = SHEET[0]
    for placement in placements:
        piece = placement.placed()
        flipped = piece.mirrored(length)
        box, mirror = piece.outline.bounding_box(), flipped.outline.bounding_box()
        assert pytest.approx(length - box.max.X, abs=TOLERANCE) == mirror.min.X
        assert pytest.approx(length - box.min.X, abs=TOLERANCE) == mirror.max.X
        assert pytest.approx((box.min.Y, box.max.Y)) == (mirror.min.Y, mirror.max.Y)
        assert len(flipped.cuts) == len(piece.cuts)
        # La feuille est retournée : ses plis vallée sont des plis montagne
        assert len(flipped.folds) == len(piece.mountain_folds)
        assert len(flipped.mountain_folds) == len(piece.folds)
        assert len(flipped.engravings) == len(piece.engravings)
        assert flipped.mirrored(length).outline.area == pytest.approx(piece.outline.area)


def test_svg_mirror_flips_cuts_folds_engravings_and_the_end_line(
    placements: list[Placement],
    tmp_path: Path,
) -> None:
    """En miroir, les tracés du SVG sont retournés dans la feuille, avec la ligne de fin."""
    straight, flipped = tmp_path / "droit.svg", tmp_path / "miroir.svg"
    export_svg(placements, str(straight), SHEET)
    export_svg(placements, str(flipped), SHEET, mirror=True)

    def abscissas(path: Path) -> dict[str, list[float]]:
        """Retourne les abscisses des lignes de fin et des tracés, par type de calque."""
        root = ET.parse(path).getroot()  # noqa: S314
        (end,) = (g for g in root if g.get("id") == "Fin")
        (layer,) = end
        result = {"Fin": [x for line in layer for x, _ in line_ends(line)]}
        for kind, layers in svg_layers(root).items():
            if kind == "Fin":
                continue
            xs: list[float] = []
            for shape in layers:
                if shape.tag.endswith("}line"):
                    xs += [float(shape.get("x1", "")), float(shape.get("x2", ""))]
                    continue
                # Points d'un tracé : M et L ont (x, y), A finit par (x, y) après 5 nombres
                for command, numbers in re.findall(r"([MLA])([^MLA]*)", shape.get("d", "")):
                    values = [
                        float(n) for n in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", numbers)
                    ]
                    xs.append(values[5] if command == "A" else values[0])
            result[kind] = xs
        return result

    before, after = abscissas(straight), abscissas(flipped)
    mirrored = sorted(SHEET[0] - x for x in before["Fin"])
    assert sorted(after["Fin"]) == pytest.approx(mirrored, abs=TOLERANCE)
    # La feuille retournée : les plis vallée y sont des plis montagne, et inversement
    for kind, other in (
        ("Decoupe", "Decoupe"),
        ("Vallee", "Montagne"),
        ("Montagne", "Vallee"),
    ):
        assert before[kind]
        assert min(after[other]) == pytest.approx(SHEET[0] - max(before[kind]), abs=0.01)
        assert max(after[other]) == pytest.approx(SHEET[0] - min(before[kind]), abs=0.01)


def test_cardboard_is_mirrored_only_when_configured(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Le SVG du carton est en miroir avec `export.cardboard_sheet.mirror`, pas sans."""
    assert (
        c.export.cardboard_sheet.mirror is False
    )  # le carton n'est pas retourné par défaut
    pieces = [flat_pieces(0)[0]]
    monkeypatch.setattr("kijuma.export.flat_pieces", lambda _=None: pieces)
    monkeypatch.setattr("kijuma.export.calibration_pieces", lambda _=None: [])
    size = (1000, 700)
    ends = []
    for mirror in (False, True):
        monkeypatch.setattr(c.export.cardboard_sheet, "mirror", mirror)
        (sheet,) = export_cardboard(tmp_path / f"{mirror}.svg", size)
        root = ET.parse(tmp_path / f"{mirror}.svg").getroot()  # noqa: S314
        (end,) = (g for g in root if g.get("id") == "Fin")
        (layer,) = end
        ends.append(sorted({x for line in layer for x, _ in line_ends(line)}))
        assert sheet.size == size
    assert ends[1] == pytest.approx(sorted(size[0] - x for x in ends[0]), abs=TOLERANCE)


def test_svg_group_ids_stay_unique_for_copies() -> None:
    """Deux pièces de même label ont des groupes distincts."""
    pieces = [flat_piece("A", dial_sheet(0)[1])] * 2 + [flat_piece("B", dial_sheet(0)[1])]
    assert group_ids(pieces) == ["A", "A 2", "B"]


def test_svg_has_cuts_and_folds(placements: list[Placement], tmp_path: Path) -> None:
    """Le SVG a un calque de découpe et un de pliage, et pas de cadre."""
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    layers = svg_layers(root)
    assert "Cadre" not in layers
    assert layers["Decoupe"]
    assert layers["Vallee"]
    assert layers["Montagne"]


def test_parallel_folds_are_lines_around_the_fold() -> None:
    """Un pli est tracé par des lignes parallèles, écartées de `export.valley_line.gap`."""
    fold = Edge.make_line((10, 5, 0), (40, 25, 0))
    gap = c.export.valley_line.gap
    first, second = parallel_folds(fold, gap, 2)
    assert first.length == pytest.approx(fold.length)
    assert second.length == pytest.approx(fold.length)
    assert first.tangent_at(0.5).dot(second.tangent_at(0.5)) == pytest.approx(1)
    # Chacune est à la demi-écart du pli, de part et d'autre
    half = gap / 2
    middle = Vertex(*fold.center())
    assert first.distance_to(middle) == pytest.approx(half)
    assert second.distance_to(middle) == pytest.approx(half)
    assert (first.center() - second.center()).length == pytest.approx(gap)
    # Avec 3 lignes, celle du milieu est sur le pli ; avec 1, c'est le pli
    lines = parallel_folds(fold, gap, 3)
    assert lines[1].distance_to(middle) == pytest.approx(0)
    assert (lines[0].center() - lines[2].center()).length == pytest.approx(2 * gap)
    assert len(parallel_folds(fold, gap, 1)) == 1


@pytest.mark.parametrize(
    ("angle", "count"),
    [(0, 1), (45, 1), (45.5, 2), (90, 2), (90.5, 3), (135, 3), (135.5, 4), (180, 4)],
)
def test_a_fold_has_a_line_every_45_degrees(angle: float, count: int) -> None:
    """Un trait pour 45° ou moins, puis un de plus tous les 45°, jusqu'à 4 à 180°."""
    assert fold_line_count(angle) == count
    fold = Edge.make_line((0, 0, 0), (10, 0, 0))
    assert len(fold_lines([fold], 1, [angle])) == count


def test_a_fold_beyond_180_degrees_is_refused() -> None:
    """Un pli de plus de 180° n'a pas de trait : il est refusé."""
    with pytest.raises(ValueError, match="180"):
        fold_line_count(181)


def test_fold_marks_follow_the_angle_of_each_fold() -> None:
    """Chaque pli a ses traits : d'après son angle, sans angle 2 traits."""
    folds = [Edge.make_line((0, y, 0), (10, y, 0)) for y in (0, 5, 10)]
    piece = Piece("p", Face.make_rect(10, 10), [], folds, fold_angles=[30, 100])
    assert len(piece.valley_marks()) == 1 + 3 + 2
    swapped = piece.swapped()
    assert not swapped.valley_marks()
    assert len(swapped.mountain_marks()) == 1 + 3 + 2


def test_svg_draws_each_fold_once_when_single(
    placements: list[Placement],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avec un écart nul, les calques de pliage ont un seul trait par pli."""
    monkeypatch.setattr(c.export.valley_line, "gap", 0)
    monkeypatch.setattr(c.export.mountain_line, "gap", 0)
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    layers = svg_layers(root)
    valleys = sum(len(p.placed().folds) for p in placements)
    mountains = sum(len(p.placed().mountain_folds) for p in placements)
    assert len(layers["Vallee"]) == valleys
    assert len(layers["Montagne"]) == mountains


def test_svg_draws_a_line_every_45_degrees_of_each_fold(
    placements: list[Placement],
    tmp_path: Path,
) -> None:
    """Le calque de pliage a, pour chaque pli, un trait par tranche de 45° de son angle."""
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    layers = svg_layers(root)
    valleys = sum(len(p.placed().valley_marks()) for p in placements)
    mountains = sum(len(p.placed().mountain_marks()) for p in placements)
    assert len(layers["Vallee"]) == valleys > sum(len(p.piece.folds) for p in placements)
    assert len(layers["Montagne"]) == mountains
    # Un pli de 100° (le cale-pied) a 3 traits
    angles = [a for p in placements for a in p.piece.fold_angles + p.piece.mountain_angles]
    assert fold_line_count(100) == 3
    assert angles
    assert all(0 < a <= 180 for a in angles)


def test_svg_lines_use_the_configured_dashes(
    placements: list[Placement],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chaque type de calque a les pointillés de la config, continu s'ils sont vides."""
    monkeypatch.setattr(c.export.lines, "thickness", 0.5)
    monkeypatch.setattr(c.export.valley_line, "dashes", "2 1.5", raising=False)
    monkeypatch.setattr(c.export.mountain_line, "dashes", "5 1")
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    dashes: dict[str, set[str | None]] = {}
    for group in root.iter("{http://www.w3.org/2000/svg}g"):
        kind = (group.get("id") or "").rpartition("/")[2]
        dashes.setdefault(kind, set()).add(group.get("stroke-dasharray"))
    assert dashes["Vallee"] == {"2 1.5"}
    assert dashes["Montagne"] == {"5 1"}
    assert dashes["Decoupe"] == {None}


def test_lines_without_their_own_dashes_take_the_default_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`export.lines.dashes` est celui des traits qui ne définissent pas `dashes`."""
    monkeypatch.setattr(c.export.lines, "dashes", "3 1")
    assert line_style("cut")[2] == "3 1"
    assert line_style("engrave")[2] == "3 1"
    # `mountain_line` a ses propres pointillés
    assert line_style("mountain")[2] == c.export.mountain_line.dashes
    monkeypatch.setattr(c.export.mountain_line, "dashes", "5 1")
    assert line_style("mountain")[2] == "5 1"


def test_svg_has_the_size_of_the_sheet(placements: list[Placement], tmp_path: Path) -> None:
    """Le document SVG a la taille de la feuille, et son origine en bas à gauche."""
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), (650, 500))
    root = ET.parse(path).getroot()  # noqa: S314
    assert root.get("width") == "650mm"
    assert root.get("height") == "500mm"
    assert root.get("viewBox") == "0 -500 650 500"


def cut_count(pieces: list[Piece]) -> int:
    """Retourne le nombre de traits de découpe : contours et trous des pièces."""
    return sum(len(piece.cuts) for piece in pieces)


def test_paper_svg_has_cuts_and_text(
    tmp_path: Path,
    export_to: Callable[..., None],
) -> None:
    """Le SVG du papier a ses contours et trous à découper, et le texte du libellé."""
    path = tmp_path / "papier.svg"
    export_to(tmp_path, export_cardboard_sheet_enable=False, export_pdf_enable=False)
    root = ET.parse(path).getroot()  # noqa: S314
    layers = svg_layers(root)
    assert len(layers["Decoupe"]) == cut_count([*paper_pieces(), *calibration_pieces()])
    assert layers["Gravure"]


def test_main_paper_only(tmp_path: Path, export_to: Callable[..., None]) -> None:
    """Sans carton exporté, seul le SVG du papier est écrit."""
    folder = tmp_path / "sortie"
    export_to(folder, export_cardboard_sheet_enable=False, export_pdf_enable=False)
    assert [f.name for f in folder.iterdir()] == [PAPER_FILE]


def test_check_config_reads_what_is_exported(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le carton, le papier et le PDF sont exportés selon leurs `export` dans la config."""
    assert check_config() == {"cardboard", "paper", "pdf"}
    monkeypatch.setattr(c.export.pdf, "enable", False)
    assert check_config() == {"cardboard", "paper"}
    monkeypatch.setattr(c.export.cardboard_sheet, "enable", False)
    assert check_config() == {"paper"}


def test_main_exports_what_the_config_says(
    tmp_path: Path,
    export_to: Callable[..., None],
) -> None:
    """Ici le papier et son PDF, sans le carton."""
    export_to(
        tmp_path,
        export_cardboard_sheet_enable=False,
        accessories_dipsticks_participants="5",
    )
    assert sorted(f.name for f in tmp_path.iterdir()) == sorted([PAPER_FILE, PDF_FILE])


def test_check_config_rejects_a_pdf_without_cardboard_nor_paper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans carton ni papier exporté, le PDF seul est refusé avec un message."""
    monkeypatch.setattr(c.export.cardboard_sheet, "enable", False)
    monkeypatch.setattr(c.export.paper_sheet, "enable", False)
    with pytest.raises(ValueError, match="carton"):
        check_config()


def test_proposal_papers_are_engraved_with_their_text_only() -> None:
    """Les libellés exportés ne portent que leur texte : pas les traits des fentes."""
    piece = next(p for p in paper_pieces(["Pierre"]) if p.label.endswith("Pierre"))
    assert len(piece.engravings) == len(label_text("Pierre"))


def test_paper_has_a_label_per_proposal() -> None:
    """Chaque proposition a son libellé, avec son texte, en plus de la jauge."""
    pieces = paper_pieces(["Pierre", "Paul"])[DIALS:]
    assert len(pieces) == len(paper_pieces()[DIALS:]) + 1
    assert [p.label for p in pieces[:2]] == [
        f"{c.accessories.proposal_sheets.group_label} Pierre",
        f"{c.accessories.proposal_sheets.group_label} Paul",
    ]
    # Le texte gravé est celui de la proposition : deux textes différents, deux gravures
    lengths = [sum(w.length for w in p.engravings) for p in pieces[:2]]
    assert lengths[0] != pytest.approx(lengths[1])
    default = sum(w.length for w in paper_pieces()[DIALS].engravings)
    assert default != pytest.approx(lengths[0])


def test_export_proposals_override_the_default_label(
    tmp_path: Path,
    export_to: Callable[..., None],
) -> None:
    """Avec `proposal_sheets.propositions`, le SVG a un contour de plus par proposition."""
    export_to(
        tmp_path,
        export_cardboard_sheet_enable=False,
        export_pdf_enable=False,
        accessories_proposal_sheets_propositions=("A", "B", "C"),
    )
    root = ET.parse(tmp_path / PAPER_FILE).getroot()  # noqa: S314
    layers = svg_layers(root)
    assert len(layers["Decoupe"]) == cut_count(
        [*paper_pieces(["A", "B", "C"]), *calibration_pieces()],
    )


def test_default_proposals_come_from_the_comma_separated_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans `proposals`, il y a un libellé par proposition de la config."""
    monkeypatch.setattr(c.accessories.proposal_sheets, "propositions", ("A", "B"))
    labels = labelled(paper_pieces(booklets=0), c.accessories.proposal_sheets.group_label)
    assert labels == [
        f"{c.accessories.proposal_sheets.group_label} A",
        f"{c.accessories.proposal_sheets.group_label} B",
    ]


def test_paper_has_a_card_per_participant_count() -> None:
    """Chaque nombre de participants a sa jauge, et la valeur par défaut est conservée."""
    before = card.PARTICIPANTS_AMOUNT
    pieces = paper_pieces(cards=[8, 20])[DIALS:]
    assert [p.label for p in pieces[1:3]] == [
        f"{c.accessories.dipsticks.group_label} 8",
        f"{c.accessories.dipsticks.group_label} 20",
    ]
    # Plus il y a de participants, plus il y a de traits gravés
    assert len(pieces[2].engravings) > len(pieces[1].engravings)
    assert before == card.PARTICIPANTS_AMOUNT


def test_cards_are_paired_by_increasing_participants() -> None:
    """Les jauges, triées, sont 2 par papier : la dernière est seule si impair."""
    assert card_pairs([12, 5, 11, 10]) == [(5, 10), (11, 12)]
    assert card_pairs([5, 10, 11]) == [(5, 10), (11, None)]
    assert card_pairs([]) == []


def test_double_sided_cards_have_the_back_engraving(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avec `double_sided`, un papier a 2 jauges : le recto est gravé, le verso à part."""
    monkeypatch.setattr(c.export.paper_sheet, "double_sided", True)
    group = c.accessories.dipsticks.group_label
    pieces = paper_pieces(cards=[11, 5, 10])[DIALS:]
    cards = [p for p in pieces if p.label.startswith(group)]
    assert [p.label for p in cards] == [f"{group} 5-10", f"{group} 11"]
    both, alone = cards
    assert both.back
    assert not alone.back
    # Le verso est dans le contour du papier, et retourné (le recto reste à sa place)
    box, outline = Compound(both.back).bounding_box(), both.outline.bounding_box()
    assert box.min.X >= outline.min.X - TOLERANCE
    assert box.max.X <= outline.max.X + TOLERANCE
    with card.participants(10):
        marks = Compound(card.card_ticks() + card.card_digits()).bounding_box()
    assert pytest.approx(marks.size.X, abs=TOLERANCE) == box.size.X
    assert pytest.approx(marks.size.Y, abs=TOLERANCE) == box.size.Y


def test_double_sided_paper_exports_a_verso_sheet_aligned_with_the_recto(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le verso n'a que les gravures, retournées haut-bas, dans le contour du recto."""
    monkeypatch.setattr(c.export.paper_sheet, "double_sided", True)
    sheets = export_paper(tmp_path / PAPER_FILE, cards=[5, 10, 11, 12], size=SHEET)
    assert [s.name for s in sheets] == ["papier-recto", "papier-verso"]
    assert {path.name for path in tmp_path.iterdir()} == {
        "papier-recto.svg",
        "papier-verso.svg",
    }
    recto, verso = sheets
    assert verso.size == recto.size
    assert len(verso.placements) == len(card_pairs([5, 10, 11, 12]))
    for placement in verso.placements:
        piece = placement.piece
        assert piece.engravings
        assert not piece.cuts
        assert not piece.valley_marks()
        outline = next(
            p.placed().outline.bounding_box()
            for p in recto.placements
            if p.piece.label == piece.label
        )
        box = Compound(piece.engravings).bounding_box()
        # La feuille est retournée de haut en bas : x ne change pas, et y est symétrique
        assert box.min.X >= outline.min.X - TOLERANCE
        assert box.max.X <= outline.max.X + TOLERANCE
        assert recto.size[1] - box.max.Y >= outline.min.Y - TOLERANCE
        assert recto.size[1] - box.min.Y <= outline.max.Y + TOLERANCE
    # Sans découpe, la feuille n'a pas de rectangle de fin de rangement
    assert end_lines(verso.placements, verso.size) is None
    verso_svg = ET.parse(tmp_path / "papier-verso.svg").getroot()  # noqa: S314
    assert not svg_layers(verso_svg).get("Decoupe")


def test_single_sided_paper_is_unchanged(tmp_path: Path) -> None:
    """Sans `double_sided`, il n'y a ni recto ni verso : un papier par jauge."""
    sheets = export_paper(tmp_path / PAPER_FILE, cards=[5, 10], size=SHEET)
    assert [s.name for s in sheets] == ["papier"]
    assert all(not p.piece.back for p in sheets[0].placements)


def test_export_cards_add_cards(
    tmp_path: Path,
    export_to: Callable[..., None],
) -> None:
    """Avec les participants de la config, le SVG a un contour de découpe par jauge."""
    export_to(
        tmp_path,
        export_cardboard_sheet_enable=False,
        export_pdf_enable=False,
        accessories_dipsticks_participants="5, 8, 9",
    )
    root = ET.parse(tmp_path / PAPER_FILE).getroot()  # noqa: S314
    layers = svg_layers(root)
    assert len(layers["Decoupe"]) == cut_count(
        [*paper_pieces(cards=[5, 8, 9]), *calibration_pieces()],
    )


def test_sheet_files_are_numbered_only_when_there_are_several() -> None:
    """Une feuille seule garde le nom du fichier, plusieurs sont numérotées dès 1."""
    path = Path("export/papier.svg")
    assert sheet_path(path, 0, 1) == path
    assert sheet_path(path, 0, 2) == Path("export/papier-1.svg")
    assert sheet_path(path, 1, 2) == Path("export/papier-2.svg")


def test_main_writes_one_file_per_sheet(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    export_to: Callable[..., None],
) -> None:
    """Quand les pièces ne tiennent pas sur une feuille, chaque feuille a son SVG."""
    monkeypatch.setattr(c.materials.paper, "width", SMALL_SHEET[0])
    monkeypatch.setattr(c.materials.paper, "height", SMALL_SHEET[1])
    export_to(
        tmp_path,
        export_cardboard_sheet_enable=False,
        export_pdf_enable=False,
        accessories_dipsticks_participants="5, 8",
    )
    names = sorted(f.name for f in tmp_path.iterdir())
    assert len(names) > 1
    assert names == [f"papier-{i}.svg" for i in range(1, len(names) + 1)]


def test_export_paper_size_overrides_the_sheet(
    tmp_path: Path,
    export_to: Callable[..., None],
) -> None:
    """Avec `materials_paper_*`, la feuille de papier a cette taille."""
    config = {
        "export_cardboard_sheet_enable": False,
        "export_pdf_enable": False,
        "accessories_dipsticks_participants": "5, 8",
    }
    export_to(
        tmp_path,
        materials_paper_width=SMALL_SHEET[0],
        materials_paper_height=SMALL_SHEET[1],
        **config,
    )
    small = len(list(tmp_path.iterdir()))
    export_to(tmp_path / "grande", **config)
    assert small > len(list((tmp_path / "grande").iterdir()))

    # Chaque document SVG a la taille demandée
    first = ET.parse(min(tmp_path.glob("papier-*.svg"))).getroot()  # noqa: S314
    assert (first.get("width"), first.get("height")) == (
        f"{SMALL_SHEET[0]}mm",
        f"{SMALL_SHEET[1]}mm",
    )


def test_cover_is_one_strip_with_two_folds() -> None:
    """La couverture à plat est une bande : deux côtés, une tranche, deux plis."""
    piece = cover_piece()
    box = piece.outline.bounding_box()
    flap = (
        c.booklet.general.height
        - c.materials.cardboard.thickness
        - c.construction.bend.radius
    )
    assert pytest.approx(booklet_width()) == box.size.X
    assert pytest.approx(2 * flap + 2 * bend_length() + spine_width()) == box.size.Y
    # Les plis de la couverture sont des plis montagne
    assert not piece.folds
    assert len(piece.mountain_folds) == 2
    # Chaque pli est sur toute la largeur, au milieu d'un pli de la couverture
    for fold in piece.mountain_folds:
        assert fold.length == pytest.approx(booklet_width())
    first, second = sorted(piece.mountain_folds, key=lambda f: -f.center().Y)
    gap = first.center().Y - second.center().Y
    assert gap == pytest.approx(bend_length() + spine_width())
    # Les deux trous de rivet sont à découper
    assert len(piece.cuts) == 3
    assert not piece.engravings


def test_cover_area_is_the_one_of_the_cover() -> None:
    """La bande a l'aire des deux côtés, plus celle des plis et de la tranche."""
    area = cover_piece().outline.area
    flaps = leaf(0, 1, notched=True).faces().sort_by(Axis.Y)[0].area * 2
    assert area == pytest.approx(
        flaps + booklet_width() * (2 * bend_length() + spine_width()),
    )


def test_paper_pieces_have_the_booklet_pages() -> None:
    """Les pages du livret, une par cadran, ont leur patron sur le papier."""
    pages = [p for p in paper_pieces() if p.label.startswith(c.booklet.pages.group_label)]
    assert [p.label.split(" ", 1)[1] for p in pages] == list(
        u.dial_labels(),
    )
    for page in pages:
        assert len(page.cuts) == 2  # le contour et le trou du rivet


def test_flat_placement_brings_the_sketch_onto_the_flat_pattern() -> None:
    """Le déplacement trouvé pose l'esquisse d'un cadran exactement sur son développé."""
    _, sheet = dial_sheet(2 * u.tab_step_angle)
    flat, faces = unfold(sheet.sheet_local, sheet_parameters=sheet.sheet_parameters)
    place = flat_placement(flat, faces)
    main_face = max(flat.faces(), key=lambda f: f.area)
    sketch_face = faces[main_face].sheet_face
    assert sketch_face.moved(place).center() == pytest.approx(
        main_face.center(),
        abs=TOLERANCE,
    )


@pytest.mark.parametrize("rank", range(len(c.materials.colored_paper.mentions)))
def test_dial_pattern_has_its_engraving(rank: int) -> None:
    """Le patron d'un cadran a son smiley sur l'onglet, et l'arc."""
    _, sheet = dial_sheet(dial_angle(rank))
    piece = flat_piece("Cadran", sheet, engraving_marks(rank))
    assert len(piece.engravings) == EYES_AND_MOUTH + 1
    hole = next(
        w for w in piece.cuts if abs(w.length - pi * c.materials.rivets.diam) < TOLERANCE
    )
    center = hole.edges()[0].arc_center
    # Une rotation autour du rivet garde les distances
    *smiley, arc = (
        [hypot(v.X - center.X, v.Y - center.Y) for v in wire.vertices()]
        for wire in piece.engravings
    )
    base = u.tab_base_radius
    for radii in smiley:  # le smiley est sur l'onglet
        assert base < min(radii)
        assert max(radii) < u.dial_radius
    mean = sum(arc) / len(arc)
    assert pytest.approx(base, abs=ARC_TOLERANCE) == mean  # l'arc est à sa base
    # L'arc est une ligne seule, et non le contour d'un trait épais
    assert max(arc) - min(arc) < TOLERANCE
    assert sum(1 for e in piece.engravings[-1].edges()) == 1


def test_engravings_are_single_lines() -> None:
    """Les gravures du carton sont des lignes ouvertes, pas des contours de traits épais."""
    # Le texte du pied et les chiffres de la platine de test ont des traits fermés
    exempt = {
        c.merit_profile.display_stand.group_label,
        c.accessories.test_board.group_label,
    }
    for piece in (p for p in flat_pieces() if p.label not in exempt):
        assert not any(wire.is_closed for wire in piece.engravings)


def test_engravings_have_the_dials_and_the_cover() -> None:
    """Les cadrans gravent smiley et arc, les pages leur smiley, et la couverture rien."""
    counts = {p.label: len(p.engravings) for p in [*flat_pieces(), *paper_pieces()]}
    for label in u.dial_labels():
        assert counts[label] == EYES_AND_MOUTH + 1
    assert counts[c.booklet.cover.group_label] == 0
    for label in u.dial_labels():
        assert counts[f"{c.booklet.pages.group_label} {label}"] == EYES_AND_MOUTH
    # Le texte du pied est gravé sur le présentoir
    assert counts[c.merit_profile.display_stand.group_label] > 0


def labelled(pieces: list[Piece], prefix: str) -> list[str]:
    """Retourne les labels des pièces qui commencent par `prefix`."""
    return [p.label for p in pieces if p.label.startswith(prefix)]


def test_booklets_amount_gives_one_cover_and_one_set_of_pages_per_copy() -> None:
    """Chaque exemplaire du livret a sa couverture en carton et ses pages en papier."""
    cover = c.booklet.cover.group_label
    assert labelled(flat_pieces(3), cover) == [f"{cover} {n}" for n in (1, 2, 3)]
    pages = labelled(paper_pieces(booklets=2), c.booklet.pages.group_label)
    assert len(pages) == 2 * len(c.materials.colored_paper.mentions)
    assert len(set(pages)) == len(pages)  # les exemplaires sont numérotés


def test_booklets_amount_defaults_to_the_config() -> None:
    """Sans nombre donné, le livret est exporté `booklet.general.amount` fois."""
    with patch.object(c.booklet.general, "amount", 2):
        covers = labelled(flat_pieces(), c.booklet.cover.group_label)
    assert len(covers) == 2


def test_zero_booklets_exports_none() -> None:
    """Avec 0 exemplaire, ni couverture ni page n'est exportée."""
    labels = [p.label for p in [*flat_pieces(0), *paper_pieces(booklets=0)]]
    assert not any(
        label.startswith((c.booklet.cover.group_label, c.booklet.pages.group_label))
        for label in labels
    )


def test_export_booklets_set_the_number_of_copies(
    tmp_path: Path,
    export_to: Callable[..., None],
) -> None:
    """Avec `booklets` exemplaires, le papier a les pages d'autant de livrets."""
    export_to(
        tmp_path,
        export_cardboard_sheet_enable=False,
        export_pdf_enable=False,
        booklet_general_amount=2,
    )
    root = ET.parse(tmp_path / PAPER_FILE).getroot()  # noqa: S314
    layers = svg_layers(root)
    assert len(layers["Decoupe"]) == cut_count(
        [*paper_pieces(booklets=2), *calibration_pieces()],
    )


@pytest.mark.parametrize(
    "path",
    ["merit_profile.general", "booklet.general", "accessories.test_board"],
)
def test_check_config_rejects_a_negative_number_of_copies(
    monkeypatch: pytest.MonkeyPatch,
    path: str,
) -> None:
    """Un nombre d'exemplaires négatif est refusé."""
    group = c
    for name in path.split("."):
        group = getattr(group, name)
    monkeypatch.setattr(group, "amount", -1)
    with pytest.raises(ValueError, match="négatif"):
        check_config()


def test_back_text_is_engraved_on_the_back_panel_of_the_pattern() -> None:
    """Le texte est gravé en haut du panneau arrière du patron, centré, et lisible."""
    piece = flat_pieces()[0]
    # Après les coins de la feuille, sur le rabat, le patron n'a que le texte : l'arc du
    # panneau arrière n'est plus gravé
    texts = piece.engravings[len(wrap_corner_marks()) :]
    assert len(texts) == len(back_strokes())
    box = Compound(texts).bounding_box()
    for wire in texts:
        for vertex in wire.vertices():
            assert piece.outline.is_inside(vertex.center(), tolerance=1e-3)
    # C'est une copie du texte, non retournée : mêmes dimensions
    text = Compound(back_strokes()).bounding_box()
    outline = piece.outline.bounding_box()
    upright = outline.size.Y > outline.size.X
    sizes = (box.size.X, box.size.Y) if upright else (box.size.Y, box.size.X)
    assert pytest.approx((text.size.X, text.size.Y), abs=1e-3) == sizes
    # Il est centré sur l'axe du présentoir, à `back_text.y` au-dessus du rivet, dont
    # l'arc du haut est à `top_arc_radius` du dessus du patron
    height, radius = c.merit_profile.back_text.y, top_arc_radius()
    # Le dépliage pose le panneau dans un sens qui dépend de la forme : debout, ou tourné
    # d'un quart de tour vers la gauche, le haut du présentoir étant alors à gauche
    along = (lambda v: v.X) if upright else (lambda v: v.Y)
    up = (lambda v: v.Y) if upright else (lambda v: -v.X)
    top = up(outline.max) if upright else up(outline.min)
    assert pytest.approx(along(outline.center()), abs=1e-3) == along(box.center())
    assert pytest.approx(top - radius + height, abs=1e-3) == up(box.center())
    # Lu de l'extérieur, le texte va de gauche à droite sur le patron, comme à l'origine
    for wire, stroke in zip(texts, back_strokes(), strict=True):
        shift = along(wire.bounding_box().center()) - along(outline.center())
        assert shift == pytest.approx(stroke.bounding_box().center().X, abs=1e-3)


def test_inverted_piece_swaps_valley_and_mountain_folds() -> None:
    """Le patron de la tôle retournée échange les plis vallée et montagne."""
    outline = Polygon((0, 0), (10, 0), (10, 20), (0, 20), align=None)
    valley = Edge.make_line((0, 5, 0), (10, 5, 0))
    mountain = Edge.make_line((0, 15, 0), (10, 15, 0))
    piece = Piece(
        "plaque",
        Face(outline.wire()),
        [outline.wire()],
        [valley],
        mountain_folds=[mountain],
    )
    turned = inverted(piece)
    assert turned.folds == [mountain]
    assert turned.mountain_folds == [valley]
    assert turned.outline.area == pytest.approx(piece.outline.area)
    assert turned.cuts == piece.cuts


def test_display_stand_pattern_has_the_outer_faces_up() -> None:
    """Le patron du présentoir est celui du carton retourné : plis montagne et texte."""
    stand = flat_pieces(0)[0]
    # Le patron est à plat, à l'endroit, et son texte reste dedans
    assert stand.outline.normal_at().Z > 0
    for wire in stand.engravings:
        for vertex in wire.vertices():
            assert stand.outline.is_inside(vertex.center(), tolerance=1e-3)
    # Les plis de la paroi entre les panneaux, sur toute la largeur, sont des plis montagne
    assert any(
        f.length > c.merit_profile.display_stand.width / 2 for f in stand.mountain_folds
    )
    assert all(f.length < c.merit_profile.display_stand.width / 2 for f in stand.folds)
    # Le patron reste calé sur l'origine : ses découpes sont toutes dans son cadre
    box = stand.outline.bounding_box()
    cut = Compound(stand.cuts).bounding_box()
    assert pytest.approx(0, abs=1e-3) == box.min.X
    assert pytest.approx(0, abs=1e-3) == cut.min.X
    assert pytest.approx(box.max.X, abs=1e-3) == cut.max.X


def test_calibration_piece_is_a_folded_strip_with_zigzag_digits_smileys() -> None:
    """La platine de test est pliée par 2 traits, avec zigzag, chiffres et smileys."""
    length, width = c.accessories.test_board.width, c.accessories.test_board.height
    gap = c.accessories.test_board.fold_gap
    piece = calibration_piece()
    box = piece.outline.bounding_box()
    assert pytest.approx((width, length)) == (box.size.X, box.size.Y)
    # Un pli vallée, puis un pli montagne : parallèles, sur toute la longueur, espacés de
    # `fold_gap`, et centrés sur la platine
    assert len(piece.folds) == len(piece.mountain_folds) == 1
    first, second = piece.folds[0], piece.mountain_folds[0]
    for fold in (first, second):
        assert fold.length == pytest.approx(length)
        assert pytest.approx(fold.end_point().X) == fold.start_point().X
    assert pytest.approx(gap) == second.center().X - first.center().X
    assert pytest.approx(width / 2) == (first.center().X + second.center().X) / 2
    zigzag, *others = piece.engravings
    # Le zigzag est d'un côté des plis, les chiffres de l'autre, tous sur la platine
    assert first.center().X > zigzag.bounding_box().max.X
    digits = [w for w in others if w.bounding_box().center().X > second.center().X]
    digits_box = Compound(digits).bounding_box()
    assert second.center().X < digits_box.min.X
    assert length / 2 < digits_box.size.Y
    # Les smileys sont entre les plis
    smileys = [w for w in others if w not in digits]
    assert len(smileys) == len(calibration_smileys(width / 2, length))
    smileys_box = Compound(smileys).bounding_box()
    assert smileys_box.min.X > first.center().X
    assert smileys_box.max.X < second.center().X
    for wire in piece.engravings:
        inner = wire.bounding_box()
        assert inner.min.X >= box.min.X
        assert inner.max.X <= box.max.X
        assert inner.min.Y >= box.min.Y
        assert inner.max.Y <= box.max.Y


def test_calibration_smileys_are_all_the_moods_between_the_folds() -> None:
    """Il y a un smiley par type : yeux et bouche, du sourire en haut à la colère en bas."""
    width, length = c.accessories.test_board.height, c.accessories.test_board.width
    count = len(c.materials.colored_paper.mentions)
    wires = calibration_smileys(width / 2, length)
    expected = [
        smiley_lines((0, 0), mood(rank, count), c.booklet.pages.smiley_size)
        for rank in range(count)
    ]
    assert len(wires) == sum(len(x) for x in expected)
    # Chaque smiley est sous le précédent, de la même taille
    tops = [
        Compound(wires[sum(len(x) for x in expected[:rank]) :][: len(expected[rank])])
        .bounding_box()
        .max.Y
        for rank in range(count)
    ]
    assert tops == sorted(tops, reverse=True)
    assert all(a > b for a, b in pairwise(tops))


def test_calibration_pieces_follow_their_amount() -> None:
    """Il y a `test_pieces` platines, ou le nombre demandé, numérotées."""
    assert len(calibration_pieces()) == c.accessories.test_board.amount
    labels = [p.label for p in calibration_pieces(3)]
    assert len(set(labels)) == 3
    assert not calibration_pieces(0)


def test_calibration_piece_has_rounded_corners() -> None:
    """Les coins de la platine sont arrondis du rayon `construction.fillet.large`."""
    outline = calibration_piece().outline
    length, width = c.accessories.test_board.width, c.accessories.test_board.height
    assert (
        outline.area
        < width * length - (4 - pi) * c.construction.fillet.large**2 + TOLERANCE
    )
    assert not any(v.X in (0, width) and v.Y in (0, length) for v in outline.vertices())


def test_flat_and_paper_pieces_have_no_test_piece() -> None:
    """Les platines de test ne sont pas dans les patrons : elles vont sur la 1re feuille."""
    for pieces in (flat_pieces(), paper_pieces()):
        assert not labelled(pieces, c.accessories.test_board.group_label)


def test_export_test_pieces_set_the_number_of_copies(
    tmp_path: Path,
    export_to: Callable[..., None],
) -> None:
    """Avec `accessories.test_board.amount`, chaque SVG a autant de platines de test."""
    export_to(
        tmp_path,
        accessories_test_board_amount=2,
        booklet_general_amount=0,
        materials_cardboard_width=1000,
        materials_cardboard_height=700,
    )
    for name, pieces in (
        (CARDBOARD_FILE, [*flat_pieces(0), *calibration_pieces(2)]),
        (PAPER_FILE, [*paper_pieces(booklets=0), *calibration_pieces(2)]),
    ):
        root = ET.parse(tmp_path / name).getroot()  # noqa: S314
        layers = svg_layers(root)
        assert len(layers["Decoupe"]) == cut_count(pieces)


def test_wrap_slits_are_cut_lines_on_the_wrap() -> None:
    """Les fentes horizontales sont des traits de découpe, placés sur le rabat développé."""
    piece = flat_pieces(0)[0]
    slits = piece.cuts[-2:]
    assert [len(w.edges()) for w in slits] == [5, 5]
    assert all(not w.is_closed for w in slits)

    # La fente circulaire les précède : l'arc et ses 2 queues arrondies, sans épaisseur
    arc = piece.cuts[-3]
    assert len(arc.edges()) == 7
    assert not arc.is_closed
    assert piece.outline.is_inside(arc.bounding_box().center())

    # Elles sont écartées comme dans le rabat, leurs arcs face à face
    boxes = [w.bounding_box() for w in slits]
    assert all(piece.outline.is_inside(b.center()) for b in boxes)
    assert (boxes[0].center() - boxes[1].center()).length == pytest.approx(
        c.accessories.proposal_sheets.height
        + 2 * c.merit_profile.proposal_slots.gap
        - (
            c.merit_profile.proposal_slots.arc_width / 2
            - c.merit_profile.proposal_slots.arc_offset
        ),
        abs=0.01,
    )


def test_wrap_corner_marks_are_engraved_on_the_wrap() -> None:
    """Les 2 coins du haut de la feuille de proposition sont gravés sur le rabat à plat."""
    piece = flat_pieces(0)[0]
    marks = [
        w
        for w in piece.engravings
        if len(w.edges()) == 3
        and w.length
        == pytest.approx(
            2 * (c.accessories.proposal_sheets.corner_size - c.construction.fillet.large)
            + pi * c.construction.fillet.large / 2,
            abs=0.01,
        )
    ]
    assert len(marks) == 2
    assert all(piece.outline.is_inside(w.bounding_box().center()) for w in marks)


def test_display_stand_pattern_has_no_arc_engraved_on_the_back_panel() -> None:
    """Le patron du présentoir ne grave plus l'arc du diamètre des cadrans."""
    stand = flat_pieces(0)[0]
    assert not [
        w
        for w in stand.engravings
        if w.length == pytest.approx(pi * u.dial_radius, abs=0.01)
    ]


def test_paper_pieces_of_a_dial_share_its_color() -> None:
    """Le cadran et ses pages du livret portent sa couleur, les autres pièces aucune."""
    pieces = paper_pieces(booklets=2)
    for label in u.dial_labels():
        names = [p.label for p in pieces if p.color == label]
        assert names[0] == label
        assert len(names) == 1 + 2
    assert all(p.color == "" for p in pieces if p.color not in u.dial_labels())
    assert any(p.color == "" for p in pieces)


def test_paper_is_written_one_file_per_color(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avec `by_color`, chaque couleur a son fichier, et les autres pièces le leur."""
    monkeypatch.setattr(c.export.paper_sheet, "by_color", True)
    sheets = export_paper(tmp_path / PAPER_FILE)
    stems = sorted(f.stem for f in tmp_path.glob("*.svg"))
    expected = [f"papier-{label.lower().replace(' ', '-')}" for label in u.dial_labels()]
    assert stems == sorted([*expected, "papier"])
    assert len(sheets) == len(stems)
    # Chaque feuille ne porte que les pièces de sa couleur, et la feuille des autres aucune
    for sheet in sheets:
        colors = {p.piece.color for p in sheet.placements} - {""}
        assert len(colors) == (0 if sheet.name == "papier" else 1)
    assert {s.name for s in sheets} == set(stems)


def test_color_sheets_have_their_own_size(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Une feuille de couleur a la taille de sa mention, sinon celle du groupe."""
    labels = u.dial_labels()
    papers = tuple(  # le dernier cadran n'a pas de taille : il prend celle du groupe
        {**paper, "width": 650 + 10 * i, "height": 480 + i}
        if i < len(labels) - 1
        else paper
        for i, paper in enumerate(c.materials.colored_paper.mentions)
    )
    monkeypatch.setattr(c.export.paper_sheet, "by_color", True)
    monkeypatch.setattr(c.materials.colored_paper, "mentions", papers)
    monkeypatch.setattr(c.materials.paper, "width", 700)
    monkeypatch.setattr(c.materials.paper, "height", 500)
    expected: dict[str, tuple[float, float]] = {
        f"papier-{label.lower().replace(' ', '-')}": (
            float(size["width"]),
            float(size["height"]),
        )
        for label, size in zip(labels[:-1], papers, strict=False)
    }
    expected["papier"] = (700, 500)
    expected[f"papier-{labels[-1].lower().replace(' ', '-')}"] = (
        c.materials.colored_paper.width,
        c.materials.colored_paper.height,
    )
    for sheet in export_paper(tmp_path / PAPER_FILE):
        assert sheet.size == expected[sheet.name]


def test_setup_logging_adds_its_handler_once() -> None:
    """Appelée deux fois, la mise en place des logs n'ajoute pas deux afficheurs."""
    package = logging.getLogger("kijuma")
    before = list(package.handlers)
    try:
        setup_logging()
        setup_logging()
        assert package.handlers.count(LOG_HANDLER) == 1
    finally:
        package.handlers[:] = before


def test_paper_groups_are_one_per_color_then_the_plain_paper(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Avec `by_color`, chaque couleur a son fichier et sa taille, les jauges le papier."""
    monkeypatch.setattr(c.export.paper_sheet, "by_color", True)
    monkeypatch.setattr(c.export.paper_sheet, "double_sided", True)
    pieces = paper_pieces(["Pierre"], [5, 10], booklets=1, profiles=1)
    groups = paper_groups(pieces, tmp_path / PAPER_FILE)
    labels = u.dial_labels()
    assert [g.path.stem for g in groups[:-1]] == [
        f"papier-{label.lower().replace(' ', '-')}" for label in labels
    ]
    assert groups[-1].path == tmp_path / PAPER_FILE
    assert [g.double_sided for g in groups] == [False] * len(labels) + [True]
    assert sum(len(g.pieces) for g in groups) == len(pieces)
    # Une taille donnée l'emporte sur celles des couleurs
    assert {g.size for g in paper_groups(pieces, tmp_path / PAPER_FILE, (100, 80))} == {
        (100, 80),
    }
    monkeypatch.setattr(c.export.paper_sheet, "by_color", False)
    (only,) = paper_groups(pieces, tmp_path / PAPER_FILE)
    assert len(only.pieces) == len(pieces)


def test_check_config_checks_the_slits_and_the_corner_marks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Des fentes ou des coins gravés qui ne tiennent pas sont refusés dès la config."""
    monkeypatch.setattr(c.merit_profile.proposal_slots, "arc_offset", 100)
    with pytest.raises(ValueError, match="arc_offset"):
        check_config()
    monkeypatch.undo()
    monkeypatch.setattr(c.accessories.proposal_sheets, "corner_size", 1)
    with pytest.raises(ValueError, match="corner_size"):
        check_config()


def test_check_config_wants_a_label_and_a_color_for_each_mention(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chaque mention doit avoir un label et une couleur, et rien d'autre que la taille."""
    first, *others = c.materials.colored_paper.mentions
    incomplete = ({"label": first["label"]}, *others)
    monkeypatch.setattr(c.materials.colored_paper, "mentions", incomplete)
    with pytest.raises(ValueError, match=r"colored_paper\.mentions"):
        check_config()


def test_sheets_have_the_color_of_their_material(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Le carton, le papier et chaque feuille de couleur ont celle de la vue 3D."""
    monkeypatch.setattr(c.export.paper_sheet, "by_color", True)
    colors = {s.name: s.color for s in export_paper(tmp_path / PAPER_FILE)}
    expected = {
        f"papier-{label.lower().replace(' ', '-')}": color
        for label, color in zip(
            u.dial_labels(),
            u.dial_colors(),
            strict=True,
        )
    }
    assert colors == {**expected, "papier": c.materials.paper.color}
    monkeypatch.setattr(c.export.paper_sheet, "by_color", False)
    assert {s.color for s in export_paper(tmp_path / PAPER_FILE)} == {
        c.materials.paper.color,
    }


def test_merit_profiles_amount_repeats_the_stand_and_the_dials() -> None:
    """Chaque profil de mérite a son présentoir et ses cadrans, numérotés s'il y en a 2."""
    stand = c.merit_profile.display_stand.group_label
    dials = u.dial_labels()
    pieces = [*flat_pieces(0, profiles=2), *paper_pieces(booklets=0, profiles=2)]
    labels = [p.label for p in pieces]
    assert [stand + " 1", stand + " 2"] == [x for x in labels if x.startswith(stand)]
    for dial in dials:
        assert [f"{dial} 1", f"{dial} 2"] == [x for x in labels if x.startswith(dial)]
    # Un seul profil : les noms ne changent pas
    single = [p.label for p in [*flat_pieces(0, profiles=1), *paper_pieces(booklets=0)]]
    assert stand in single
    assert set(dials) <= set(single)


def test_merit_profiles_amount_defaults_to_the_config() -> None:
    """Sans nombre donné, il y a `merit_profile.general.amount` profils de mérite."""
    with patch.object(c.merit_profile.general, "amount", 2):
        stands = [
            p
            for p in flat_pieces(0)
            if p.label.startswith(c.merit_profile.display_stand.group_label)
        ]
        dials = [p for p in dial_pieces() if p.color == u.dial_labels()[0]]
    assert len(stands) == len(dials) == 2


def test_zero_merit_profiles_exports_neither_stand_nor_dials() -> None:
    """Avec 0 profil, ni présentoir ni cadran n'est exporté."""
    assert not flat_pieces(0, profiles=0)
    assert not [p for p in paper_pieces(booklets=0, profiles=0) if p.color]


def test_two_stands_two_covers_and_three_test_boards_fit_on_a_single_sheet() -> None:
    """Les platines de test se rangent dans les trous : 650 x 500 suffit pour tout."""
    sheets = nest(
        flat_pieces(booklets=2, profiles=2),
        sheet=(650, 500),
        first_sheet=calibration_pieces(3),
    )
    assert len(sheets) == 1


def test_stand_folds_are_valleys_or_mountains_by_their_direction() -> None:
    """Les plis du présentoir sont vallée ou montagne selon leur sens, des deux."""
    stand = flat_pieces(0)[0]
    assert stand.folds
    assert stand.mountain_folds
    # Les pliages rentrent tous dans le patron, sur sa surface
    box = stand.outline.bounding_box()
    for fold in [*stand.folds, *stand.mountain_folds]:
        assert box.min.X - TOLERANCE <= fold.center().X <= box.max.X + TOLERANCE
        assert box.min.Y - TOLERANCE <= fold.center().Y <= box.max.Y + TOLERANCE


def test_calibration_piece_has_a_valley_and_a_mountain_fold() -> None:
    """La platine de test a un pli vallée, du côté du zigzag, et un pli montagne."""
    piece = calibration_piece()
    assert len(piece.folds) == len(piece.mountain_folds) == 1
    assert piece.folds[0].center().X < piece.mountain_folds[0].center().X


def test_calibration_board_folds_use_the_angle_of_the_board() -> None:
    """Les plis de la platine de test, de 20°, n'ont qu'un trait chacun."""
    board = calibration_piece()
    assert c.accessories.test_board.fold_angle <= 45
    assert len(board.valley_marks()) == len(board.mountain_marks()) == 1
