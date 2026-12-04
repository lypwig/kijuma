"""Vérifie le rangement des patrons sur la feuille et l'export SVG."""

import re
from itertools import combinations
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
from kijuma.base import foot_strokes
from kijuma.booklet import bend_length, leaf, spine_width
from kijuma.dial import dial_angle, dial_sheet, engraving_marks
from kijuma.export import (
    CARDBOARD_FILE,
    PAPER_FILE,
    PDF_FILE,
    calibration_piece,
    calibration_pieces,
    cover_piece,
    export_cardboard,
    export_svg,
    flat_piece,
    flat_pieces,
    flat_placement,
    group_ids,
    main,
    paper_pieces,
    parse_export_sheets,
    parse_participants,
    parse_proposals,
    parse_size,
    sheet_path,
)
from kijuma.nest import EXPORT_RESOLUTION, Piece, Placement, double_fold, nest, used_length

EYES_AND_MOUTH = 3
TOLERANCE = 1e-3  # mm
ROTATION_STEP = 90  # pas grossier, pour que le test reste rapide
SHEET = (1000, 700)  # feuille assez grande pour tout ranger, quelle que soit la config
DIALS = len(c.dials)  # les patrons des cadrans sont les premiers du papier
SMALL_SHEET = (250, 160)  # feuille où un cadran tient, mais pas tout le papier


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
    assert labels == sorted([c.base_group_label, c.booklet_cover_group_label])


def test_dials_are_cut_in_paper() -> None:
    """Chaque cadran a son patron, en papier, avant les libellés, jauges et pages."""
    labels = [p.label for p in paper_pieces()]
    assert labels[:DIALS] == [label for label, _ in c.dials]
    assert not {label for label, _ in c.dials} & {p.label for p in flat_pieces()}


def test_pieces_stay_apart(placements: list[Placement]) -> None:
    """Deux patrons sont séparés d'au moins l'écart demandé, à un pixel près."""
    outlines = placed_outlines(placements)
    gap = min(a.distance_to(b) for a, b in combinations(outlines, 2))
    assert gap >= c.export_gap - EXPORT_RESOLUTION


def test_pieces_stay_within_margins(placements: list[Placement]) -> None:
    """Les patrons restent dans la feuille, à distance de son bord."""
    length, width = SHEET
    margin = c.export_margin - EXPORT_RESOLUTION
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


def test_svg_has_a_line_where_the_placement_ends(
    placements: list[Placement],
    tmp_path: Path,
) -> None:
    """Un groupe `Fin` a une ligne verticale à l'écart des pièces, dans les marges."""
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    (end,) = (g for g in root if g.get("id") == "Fin")
    (layer,) = end
    (line,) = layer
    x = used_length(placements) + c.export_gap
    assert float(line.get("x1", "")) == pytest.approx(x, abs=TOLERANCE)
    assert float(line.get("x2", "")) == pytest.approx(x, abs=TOLERANCE)
    ends = {float(line.get("y1", "")), float(line.get("y2", ""))}
    assert ends == {c.export_margin, SHEET[1] - c.export_margin}
    red, green, blue = ImageColor.getrgb(c.export_end_line[1])[:3]
    assert layer.get("stroke") == f"rgb({red},{green},{blue})"


def test_svg_has_no_end_line_when_the_sheet_is_nearly_full(
    placements: list[Placement],
    tmp_path: Path,
) -> None:
    """Quand il reste trop peu de feuille après les pièces, il n'y a pas de groupe `Fin`."""
    path = tmp_path / "kijuma.svg"
    length = used_length(placements) + c.export_gap + 1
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
        assert len(flipped.folds) == len(piece.folds)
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
        result = {"Fin": [float(end[0][0].get("x1", ""))]}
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
    assert after["Fin"][0] == pytest.approx(SHEET[0] - before["Fin"][0], abs=TOLERANCE)
    for kind in ("Decoupe", "Pliage"):
        assert before[kind]
        assert min(after[kind]) == pytest.approx(SHEET[0] - max(before[kind]), abs=0.01)
        assert max(after[kind]) == pytest.approx(SHEET[0] - min(before[kind]), abs=0.01)


def test_cardboard_is_mirrored_only_when_configured(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Le SVG du carton est en miroir avec `export_cardboard_mirror`, pas sans."""
    assert c.export_cardboard_mirror is False  # le carton n'est pas retourné par défaut
    pieces = [flat_pieces(0)[0]]
    monkeypatch.setattr("kijuma.export.flat_pieces", lambda _=None: pieces)
    monkeypatch.setattr("kijuma.export.calibration_pieces", lambda _=None: [])
    size = (1000, 700)
    ends = []
    for mirror in (False, True):
        monkeypatch.setattr(c, "export_cardboard_mirror", mirror)
        (sheet,) = export_cardboard(tmp_path / f"{mirror}.svg", size)
        root = ET.parse(tmp_path / f"{mirror}.svg").getroot()  # noqa: S314
        (end,) = (g for g in root if g.get("id") == "Fin")
        ends.append(float(end[0][0].get("x1", "")))
        assert sheet.size == size
    assert ends[1] == pytest.approx(size[0] - ends[0], abs=TOLERANCE)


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
    assert layers["Pliage"]


def test_double_fold_is_two_parallel_lines_around_the_fold() -> None:
    """Un pli est tracé par deux lignes parallèles, écartées de `export_fold_gap`."""
    fold = Edge.make_line((10, 5, 0), (40, 25, 0))
    first, second = double_fold(fold)
    assert first.length == pytest.approx(fold.length)
    assert second.length == pytest.approx(fold.length)
    assert first.tangent_at(0.5).dot(second.tangent_at(0.5)) == pytest.approx(1)
    # Chacune est à la demi-écart du pli, de part et d'autre
    half = c.export_fold_gap / 2
    middle = Vertex(*fold.center())
    assert first.distance_to(middle) == pytest.approx(half)
    assert second.distance_to(middle) == pytest.approx(half)
    assert (first.center() - second.center()).length == pytest.approx(c.export_fold_gap)


def test_svg_draws_each_fold_once_when_single(
    placements: list[Placement],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avec `export_fold_gap` nul, le calque de pliage a un seul trait par pli."""
    monkeypatch.setattr(c, "export_fold_gap", 0)
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    folds = sum(len(p.placed().folds) for p in placements)
    assert len(svg_layers(root)["Pliage"]) == folds


def test_svg_draws_each_fold_twice(placements: list[Placement], tmp_path: Path) -> None:
    """Le calque de pliage a deux traits par pli."""
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    folds = sum(len(p.placed().folds) for p in placements)
    assert len(svg_layers(root)["Pliage"]) == 2 * folds


def test_svg_lines_use_the_configured_dashes(
    placements: list[Placement],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chaque type de calque a les pointillés de la config, continu s'ils sont vides."""
    monkeypatch.setattr(c, "export_fold_line", (0.5, "blue", "2 1.5"))
    monkeypatch.setattr(c, "export_cut_line", (0.5, "red", ""))
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path), SHEET)
    root = ET.parse(path).getroot()  # noqa: S314
    dashes: dict[str, set[str | None]] = {}
    for group in root.iter("{http://www.w3.org/2000/svg}g"):
        kind = (group.get("id") or "").rpartition("/")[2]
        dashes.setdefault(kind, set()).add(group.get("stroke-dasharray"))
    assert dashes["Pliage"] == {"2 1.5"}
    assert dashes["Decoupe"] == {None}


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


def test_paper_svg_has_cuts_and_text(tmp_path: Path) -> None:
    """Le SVG du papier a ses contours et trous à découper, et le texte du libellé."""
    path = tmp_path / "papier.svg"
    main([str(tmp_path), "--export_sheets", "paper"])
    root = ET.parse(path).getroot()  # noqa: S314
    layers = svg_layers(root)
    assert len(layers["Decoupe"]) == cut_count([*paper_pieces(), *calibration_pieces()])
    assert layers["Gravure"]


def test_main_paper_only(tmp_path: Path) -> None:
    """Avec `--paper`, seul le SVG du papier est écrit, dans le dossier créé au besoin."""
    folder = tmp_path / "sortie"
    main([str(folder), "--export_sheets", "paper"])
    assert [f.name for f in folder.iterdir()] == [PAPER_FILE]


def test_parse_export_sheets_reads_what_is_exported() -> None:
    """La liste est séparée par des virgules, sans espaces, majuscules ni doublons."""
    assert parse_export_sheets("cardboard,paper,pdf") == {"cardboard", "paper", "pdf"}
    assert parse_export_sheets(" Paper , PDF,paper ") == {"paper", "pdf"}
    assert parse_export_sheets("cardboard") == {"cardboard"}


@pytest.mark.parametrize("text", ["", "pdf", "carton", "paper,svg"])
def test_parse_export_sheets_rejects_invalid_text(text: str) -> None:
    """Une feuille inconnue, ou un PDF sans carton ni papier, est refusé."""
    with pytest.raises(ValueError, match=r"feuille|exporter"):
        parse_export_sheets(text)


def test_main_exports_what_the_config_says_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans `--export_sheets`, `export_sheets` décide : ici le papier et son PDF."""
    monkeypatch.setattr(c, "export_sheets", "paper,pdf")
    main([str(tmp_path), "--cards", "5"])
    assert sorted(f.name for f in tmp_path.iterdir()) == sorted([PAPER_FILE, PDF_FILE])


def test_main_export_sheets_option_overrides_the_config(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`--export_sheets` remplace la config, aussi sous son nom avec un tiret."""
    monkeypatch.setattr(c, "export_sheets", "paper,pdf")
    main([str(tmp_path / "un"), "--export_sheets", "paper", "--cards", "5"])
    assert [f.name for f in (tmp_path / "un").iterdir()] == [PAPER_FILE]
    main([str(tmp_path / "deux"), "--export-sheets", "paper", "--cards", "5"])
    assert [f.name for f in (tmp_path / "deux").iterdir()] == [PAPER_FILE]


@pytest.mark.parametrize("value", ["pdf", "carton"])
def test_main_export_sheets_option_rejects_invalid_text(tmp_path: Path, value: str) -> None:
    """Une liste invalide est refusée avec un message, sans rien écrire."""
    with pytest.raises(SystemExit):
        main([str(tmp_path), "--export_sheets", value])
    assert not list(tmp_path.iterdir())


def test_parse_proposals_splits_on_commas() -> None:
    """Les propositions sont séparées par des virgules, sans espaces ni vides."""
    assert parse_proposals(" Pierre, Paul ,,Jacques ") == ["Pierre", "Paul", "Jacques"]
    assert parse_proposals("") == []


def test_paper_has_a_label_per_proposal() -> None:
    """Chaque proposition a son libellé, avec son texte, en plus de la jauge."""
    pieces = paper_pieces(["Pierre", "Paul"])[DIALS:]
    assert len(pieces) == len(paper_pieces()[DIALS:]) + 1
    assert [p.label for p in pieces[:2]] == [
        f"{c.proposal_group_label} Pierre",
        f"{c.proposal_group_label} Paul",
    ]
    # Le texte gravé est celui de la proposition : deux textes différents, deux gravures
    lengths = [sum(w.length for w in p.engravings) for p in pieces[:2]]
    assert lengths[0] != pytest.approx(lengths[1])
    default = sum(w.length for w in paper_pieces()[DIALS].engravings)
    assert default != pytest.approx(lengths[0])


def test_main_proposals_option_overrides_the_default_label(tmp_path: Path) -> None:
    """Avec `--proposals`, le SVG a un contour de découpe de plus par proposition."""
    main([str(tmp_path), "--export_sheets", "paper", "--proposals", "A,B,C"])
    root = ET.parse(tmp_path / PAPER_FILE).getroot()  # noqa: S314
    layers = svg_layers(root)
    assert len(layers["Decoupe"]) == cut_count(
        [*paper_pieces(["A", "B", "C"]), *calibration_pieces()],
    )


def test_default_proposals_come_from_the_comma_separated_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans `proposals`, il y a un libellé par proposition de `proposal_text_content`."""
    monkeypatch.setattr(c, "proposal_text_content", "A, B")
    labels = labelled(paper_pieces(booklets=0), c.proposal_group_label)
    assert labels == [f"{c.proposal_group_label} A", f"{c.proposal_group_label} B"]


def test_parse_participants_like_a_print_range() -> None:
    """Les nombres sont séparés par des virgules, une plage s'écrit avec un tiret."""
    assert parse_participants("5,10-12, 25") == [5, 10, 11, 12, 25]
    assert parse_participants("") == []
    assert parse_participants("7-7") == [7]


@pytest.mark.parametrize("text", ["a", "5-", "-5", "12-10", "0", "3-b"])
def test_parse_participants_rejects_invalid_text(text: str) -> None:
    """Un texte qui n'est pas un nombre ou une plage croissante est refusé."""
    with pytest.raises(ValueError, match="participants"):
        parse_participants(text)


def test_paper_has_a_card_per_participant_count() -> None:
    """Chaque nombre de participants a sa jauge, et la valeur par défaut est conservée."""
    before = card.PARTICIPANTS_AMOUNT
    pieces = paper_pieces(cards=[8, 20])[DIALS:]
    assert [p.label for p in pieces[1:3]] == [
        f"{c.card_group_label} 8",
        f"{c.card_group_label} 20",
    ]
    # Plus il y a de participants, plus il y a de traits gravés
    assert len(pieces[2].engravings) > len(pieces[1].engravings)
    assert before == card.PARTICIPANTS_AMOUNT


def test_main_cards_option_adds_cards(tmp_path: Path) -> None:
    """Avec `--cards`, le SVG a un contour de découpe par jauge demandée."""
    main([str(tmp_path), "--export_sheets", "paper", "--cards", "5,8-9"])
    root = ET.parse(tmp_path / PAPER_FILE).getroot()  # noqa: S314
    layers = svg_layers(root)
    assert len(layers["Decoupe"]) == cut_count(
        [*paper_pieces(cards=[5, 8, 9]), *calibration_pieces()],
    )


def test_main_cards_option_rejects_a_bad_range(tmp_path: Path) -> None:
    """Une plage invalide fait échouer la commande avec une erreur d'usage."""
    with pytest.raises(SystemExit):
        main([str(tmp_path), "--export_sheets", "paper", "--cards", "9-5"])


def test_sheet_files_are_numbered_only_when_there_are_several() -> None:
    """Une feuille seule garde le nom du fichier, plusieurs sont numérotées dès 1."""
    path = Path("export/papier.svg")
    assert sheet_path(path, 0, 1) == path
    assert sheet_path(path, 0, 2) == Path("export/papier-1.svg")
    assert sheet_path(path, 1, 2) == Path("export/papier-2.svg")


def test_main_writes_one_file_per_sheet(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Quand les pièces ne tiennent pas sur une feuille, chaque feuille a son SVG."""
    monkeypatch.setattr(c, "export_paper_sheet_size", SMALL_SHEET)
    main([str(tmp_path), "--export_sheets", "paper", "--cards", "5,8"])
    names = sorted(f.name for f in tmp_path.iterdir())
    assert len(names) > 1
    assert names == [f"papier-{i}.svg" for i in range(1, len(names) + 1)]


def test_parse_size_reads_length_and_width() -> None:
    """La taille s'écrit LONGUEURxLARGEUR, et un texte vide laisse la configuration."""
    assert parse_size("1000x700") == (1000, 700)
    assert parse_size(" 29.7X21 ") == (29.7, 21)
    assert parse_size("") is None


@pytest.mark.parametrize("text", ["1000", "ax5", "10x", "0x5", "-3x4", "1x2x3"])
def test_parse_size_rejects_invalid_text(text: str) -> None:
    """Un texte qui n'est pas deux dimensions positives est refusé."""
    with pytest.raises(ValueError, match="taille"):
        parse_size(text)


def test_main_paper_size_option_overrides_the_sheet(tmp_path: Path) -> None:
    """Avec `--paper-size`, la feuille de papier a cette taille, pas celle de la config."""
    main(
        [
            str(tmp_path),
            "--export_sheets",
            "paper",
            "--paper-size",
            "250x160",
            "--cards",
            "5,8",
        ],
    )
    small = len(list(tmp_path.iterdir()))
    main([str(tmp_path / "grande"), "--export_sheets", "paper", "--cards", "5,8"])
    assert small > len(list((tmp_path / "grande").iterdir()))

    # Chaque document SVG a la taille demandée
    first = ET.parse(min(tmp_path.glob("papier-*.svg"))).getroot()  # noqa: S314
    assert (first.get("width"), first.get("height")) == ("250mm", "160mm")


def test_main_size_option_rejects_a_bad_size(tmp_path: Path) -> None:
    """Une taille invalide fait échouer la commande avec une erreur d'usage."""
    with pytest.raises(SystemExit):
        main([str(tmp_path), "--export_sheets", "paper", "--paper-size", "grande"])


def test_cover_is_one_strip_with_two_folds() -> None:
    """La couverture à plat est une bande : deux côtés, une tranche, deux plis."""
    piece = cover_piece()
    box = piece.outline.bounding_box()
    flap = c.booklet_size - c.cardboard_thickness - c.bend_radius
    assert pytest.approx(c.booklet_size) == box.size.X
    assert pytest.approx(2 * flap + 2 * bend_length() + spine_width()) == box.size.Y
    assert len(piece.folds) == 2  # noqa: PLR2004
    # Chaque pli est sur toute la largeur, au milieu d'un pli de la couverture
    for fold in piece.folds:
        assert fold.length == pytest.approx(c.booklet_size)
    first, second = sorted(piece.folds, key=lambda f: -f.center().Y)
    gap = first.center().Y - second.center().Y
    assert gap == pytest.approx(bend_length() + spine_width())
    # Les deux trous de rivet sont à découper
    assert len(piece.cuts) == 3  # noqa: PLR2004
    assert not piece.engravings


def test_cover_area_is_the_one_of_the_cover() -> None:
    """La bande a l'aire des deux côtés, plus celle des plis et de la tranche."""
    area = cover_piece().outline.area
    flaps = leaf(0, 1, notched=True).faces().sort_by(Axis.Y)[0].area * 2
    assert area == pytest.approx(
        flaps + c.booklet_size * (2 * bend_length() + spine_width()),
    )


def test_paper_pieces_have_the_booklet_pages() -> None:
    """Les pages du livret, une par cadran, ont leur patron sur le papier."""
    pages = [p for p in paper_pieces() if p.label.startswith(c.booklet_pages_group_label)]
    assert [p.label.split(" ", 1)[1] for p in pages] == [label for label, _ in c.dials]
    for page in pages:
        assert len(page.cuts) == 2  # le contour et le trou du rivet  # noqa: PLR2004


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


@pytest.mark.parametrize("rank", range(len(c.dials)))
def test_dial_pattern_has_its_engraving(rank: int) -> None:
    """Le patron d'un cadran a son smiley et son trait de largeur sur l'onglet, et l'arc."""
    _, sheet = dial_sheet(dial_angle(rank))
    piece = flat_piece("Cadran", sheet, engraving_marks(rank))
    assert len(piece.engravings) == EYES_AND_MOUTH + 2
    hole = next(w for w in piece.cuts if abs(w.length - pi * c.rivet_diam) < TOLERANCE)
    center = hole.edges()[0].arc_center
    # Une rotation autour du rivet garde les distances
    *smiley, mark, arc = (
        [hypot(v.X - center.X, v.Y - center.Y) for v in wire.vertices()]
        for wire in piece.engravings
    )
    base = u.tab_base_radius
    for radii in smiley:  # le smiley est sur l'onglet
        assert base < min(radii)
        assert max(radii) < u.dial_radius
    # Le trait de largeur va de la base de l'onglet au bord du cadran
    assert min(mark) == pytest.approx(base, abs=TOLERANCE)
    assert max(mark) == pytest.approx(u.dial_radius, abs=TOLERANCE)
    mean = sum(arc) / len(arc)
    assert pytest.approx(base, abs=c.line_width) == mean  # l'arc est à sa base
    # L'arc est une ligne seule, et non le contour d'un trait épais
    assert max(arc) - min(arc) < TOLERANCE
    assert sum(1 for e in piece.engravings[-1].edges()) == 1


def test_engravings_are_single_lines() -> None:
    """Les gravures du carton sont des lignes ouvertes, pas des contours de traits épais."""
    # Le texte du pied et les chiffres de la platine de test ont des traits fermés
    exempt = {c.base_group_label, c.test_piece_label}
    for piece in (p for p in flat_pieces() if p.label not in exempt):
        assert not any(wire.is_closed for wire in piece.engravings)


def test_engravings_have_the_dials_and_the_cover() -> None:
    """Les cadrans gravent smiley et arc, les pages leur smiley, et la couverture rien."""
    counts = {p.label: len(p.engravings) for p in [*flat_pieces(), *paper_pieces()]}
    for label, _ in c.dials:
        assert counts[label] == EYES_AND_MOUTH + 2
    assert counts[c.booklet_cover_group_label] == 0
    for label, _ in c.dials:
        assert counts[f"{c.booklet_pages_group_label} {label}"] == EYES_AND_MOUTH
    # Le texte du pied est gravé sur le présentoir
    assert counts[c.base_group_label] > 0


def labelled(pieces: list[Piece], prefix: str) -> list[str]:
    """Retourne les labels des pièces qui commencent par `prefix`."""
    return [p.label for p in pieces if p.label.startswith(prefix)]


def test_booklets_amount_gives_one_cover_and_one_set_of_pages_per_copy() -> None:
    """Chaque exemplaire du livret a sa couverture en carton et ses pages en papier."""
    cover = c.booklet_cover_group_label
    assert labelled(flat_pieces(3), cover) == [f"{cover} {n}" for n in (1, 2, 3)]
    pages = labelled(paper_pieces(booklets=2), c.booklet_pages_group_label)
    assert len(pages) == 2 * len(c.dials)
    assert len(set(pages)) == len(pages)  # les exemplaires sont numérotés


def test_booklets_amount_defaults_to_the_config() -> None:
    """Sans nombre donné, le livret est exporté `export_booklets_amount` fois."""
    with patch.object(c, "export_booklets_amount", 2):
        covers = labelled(flat_pieces(), c.booklet_cover_group_label)
    assert len(covers) == 2  # noqa: PLR2004


def test_zero_booklets_exports_none() -> None:
    """Avec 0 exemplaire, ni couverture ni page n'est exportée."""
    labels = [p.label for p in [*flat_pieces(0), *paper_pieces(booklets=0)]]
    assert not any(
        label.startswith((c.booklet_cover_group_label, c.booklet_pages_group_label))
        for label in labels
    )


def test_main_booklets_option_sets_the_number_of_copies(tmp_path: Path) -> None:
    """Avec `--booklets`, le papier a les pages d'autant d'exemplaires."""
    main([str(tmp_path), "--export_sheets", "paper", "--booklets", "2"])
    root = ET.parse(tmp_path / PAPER_FILE).getroot()  # noqa: S314
    layers = svg_layers(root)
    assert len(layers["Decoupe"]) == cut_count(
        [*paper_pieces(booklets=2), *calibration_pieces()],
    )


def test_main_booklets_option_rejects_a_negative_number(tmp_path: Path) -> None:
    """Un nombre d'exemplaires négatif est refusé."""
    with pytest.raises(SystemExit):
        main([str(tmp_path), "--booklets", "-1"])


def test_foot_text_is_engraved_on_the_foot_pattern() -> None:
    """Le texte du pied est gravé sur son patron, en travers de lui, tout entier dedans."""
    piece = flat_pieces()[0]
    assert piece.engravings
    box = Compound(piece.engravings).bounding_box()
    # Le pied est plié depuis le haut du patron, dans sa hauteur : le texte est en travers
    assert box.size.X > box.size.Y
    for wire in piece.engravings:
        for vertex in wire.vertices():
            assert piece.outline.is_inside(vertex.center(), tolerance=1e-3)
    text = Compound(foot_strokes()).bounding_box()
    assert pytest.approx(text.size.X, abs=1e-3) == box.size.Y
    assert pytest.approx(text.size.Y, abs=1e-3) == box.size.X
    # Le texte est à `base_foot_text_offset` du milieu du pied, et centré dans sa largeur
    fold = max(piece.folds, key=lambda f: f.center().Y)
    middle = box.center().Y - fold.center().Y
    assert middle == pytest.approx(
        c.base_size / 2 + c.base_foot_text_offset,
        abs=c.bend_radius + 1,
    )
    sideways = abs(box.center().X - fold.center().X)
    assert sideways == pytest.approx(0, abs=c.base_foot_text_size)


def test_calibration_piece_is_a_folded_strip_with_a_zigzag_and_digits() -> None:
    """La platine de test mesure 20x50, pliée au milieu, avec un zigzag et 10 chiffres."""
    width, length = c.test_piece_size
    piece = calibration_piece()
    box = piece.outline.bounding_box()
    assert pytest.approx((width, length)) == (box.size.X, box.size.Y)
    (fold,) = piece.folds
    assert fold.length == pytest.approx(length)
    assert pytest.approx(width / 2) == fold.center().X
    zigzag, *digits = piece.engravings
    # Le zigzag est d'un côté du pli, les chiffres de l'autre, tous sur la platine
    assert width / 2 > zigzag.bounding_box().max.X
    digits_box = Compound(digits).bounding_box()
    assert width / 2 < digits_box.min.X
    assert length / 2 < digits_box.size.Y
    for wire in piece.engravings:
        inner = wire.bounding_box()
        assert inner.min.X >= box.min.X
        assert inner.max.X <= box.max.X
        assert inner.min.Y >= box.min.Y
        assert inner.max.Y <= box.max.Y


def test_calibration_pieces_follow_their_amount() -> None:
    """Il y a `export_test_pieces_amount` platines, ou le nombre demandé, numérotées."""
    assert len(calibration_pieces()) == c.export_test_pieces_amount
    labels = [p.label for p in calibration_pieces(3)]
    assert len(set(labels)) == 3  # noqa: PLR2004
    assert not calibration_pieces(0)


def test_calibration_piece_has_rounded_corners() -> None:
    """Les coins de la platine sont arrondis du rayon `fillet`."""
    outline = calibration_piece().outline
    width, length = c.test_piece_size
    assert outline.area < width * length - (4 - pi) * c.fillet**2 + TOLERANCE
    assert not any(v.X in (0, width) and v.Y in (0, length) for v in outline.vertices())


def test_flat_and_paper_pieces_have_no_test_piece() -> None:
    """Les platines de test ne sont pas dans les patrons : elles vont sur la 1re feuille."""
    for pieces in (flat_pieces(), paper_pieces()):
        assert not labelled(pieces, c.test_piece_label)


def test_main_test_pieces_option_sets_the_number_of_copies(tmp_path: Path) -> None:
    """Avec `--test-pieces`, chaque SVG a autant de platines de test."""
    main(
        [
            str(tmp_path),
            "--test-pieces",
            "2",
            "--booklets",
            "0",
            "--cardboard-size",
            "1000x700",
        ],
    )
    for name, pieces in (
        (CARDBOARD_FILE, [*flat_pieces(0), *calibration_pieces(2)]),
        (PAPER_FILE, [*paper_pieces(booklets=0), *calibration_pieces(2)]),
    ):
        root = ET.parse(tmp_path / name).getroot()  # noqa: S314
        layers = svg_layers(root)
        assert len(layers["Decoupe"]) == cut_count(pieces)


def test_wrap_slits_are_cut_lines_on_the_wrap() -> None:
    """Les fentes verticales sont des traits de découpe, placés sur le rabat développé."""
    piece = flat_pieces(0)[0]
    slits = piece.cuts[-2:]
    assert [len(w.edges()) for w in slits] == [5, 5]
    assert all(not w.is_closed for w in slits)

    # La fente circulaire les précède : l'arc et ses 2 queues, sans épaisseur
    arc = piece.cuts[-3]
    assert len(arc.edges()) == 3  # noqa: PLR2004
    assert not arc.is_closed
    assert piece.outline.is_inside(arc.bounding_box().center())

    # Elles sont écartées comme dans le rabat, leurs queues face à face
    boxes = [w.bounding_box() for w in slits]
    assert all(piece.outline.is_inside(b.center()) for b in boxes)
    assert (boxes[0].center() - boxes[1].center()).length == pytest.approx(
        c.base_wrap_slot_spacing - (c.fillet + c.base_wrap_slot_v_tail),
        abs=0.01,
    )
