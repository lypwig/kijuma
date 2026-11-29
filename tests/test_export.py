"""Vérifie le rangement des patrons sur la feuille et l'export SVG."""

from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from build123d import *

from kijuma import values as v
from kijuma.dial import dial_sheet
from kijuma.export import (
    PAPER_FILE,
    export_svg,
    flat_piece,
    flat_pieces,
    main,
    paper_pieces,
    parse_proposals,
)
from kijuma.nest import Placement, nest

ROTATION_STEP = 90  # pas grossier, pour que le test reste rapide


@pytest.fixture(scope="module")
def placements() -> list[Placement]:
    """Les patrons du socle et des cadrans, rangés sur la feuille."""
    return nest(flat_pieces(), step=ROTATION_STEP)


def placed_outlines(placements: list[Placement]) -> list[Face]:
    """Retourne les contours de découpe, à leur place sur la feuille."""
    return [p.placed().outline for p in placements]


def test_every_piece_is_placed(placements: list[Placement]) -> None:
    """Le socle et chaque cadran ont un patron sur la feuille."""
    labels = sorted(p.piece.label for p in placements)
    assert labels == sorted([v.base[0], *(label for label, _ in v.dials)])


def test_pieces_stay_apart(placements: list[Placement]) -> None:
    """Deux patrons sont séparés d'au moins l'écart demandé, à un pixel près."""
    outlines = placed_outlines(placements)
    gap = min(a.distance_to(b) for a, b in combinations(outlines, 2))
    assert gap >= v.export_gap - v.export_resolution


def test_pieces_stay_within_margins(placements: list[Placement]) -> None:
    """Les patrons restent dans la feuille, à distance de son bord."""
    length, width = v.export_cardboard_sheet_size
    margin = v.export_margin - v.export_resolution
    for outline in placed_outlines(placements):
        box = outline.bounding_box()
        assert margin <= box.min.X <= box.max.X <= length - margin
        assert margin <= box.min.Y <= box.max.Y <= width - margin


def test_svg_has_cuts_and_folds(placements: list[Placement], tmp_path: Path) -> None:
    """Le SVG a un calque de découpe, un de pliage, et un cadre."""
    path = tmp_path / "kijuma.svg"
    export_svg(placements, str(path))
    root = ET.parse(path).getroot()  # noqa: S314
    layers = {g.get("id"): list(g) for g in root.iter("{http://www.w3.org/2000/svg}g")}
    assert set(layers) >= {"Cadre", "Decoupe", "Pliage"}
    assert layers["Decoupe"]
    assert layers["Pliage"]


def test_flap_sides_are_cut() -> None:
    """Les côtés de la languette dépliée, contre la tôle voisine, sont à découper."""
    piece = flat_piece("Cadran", dial_sheet(0)[1])
    contour = sum(
        w.length for w in (piece.outline.outer_wire(), *piece.outline.inner_wires())
    )
    cut = sum(w.length for w in piece.cuts)
    # Sans les côtés, la languette, fusionnée à la tôle, n'aurait aucun trait de découpe
    assert cut > contour + v.dial_flap_fold


def test_paper_svg_has_cuts_and_text(tmp_path: Path) -> None:
    """Le SVG du papier a un contour à découper par pièce, et le texte du label."""
    path = tmp_path / "papier.svg"
    main([str(tmp_path), "--paper"])
    root = ET.parse(path).getroot()  # noqa: S314
    layers = {g.get("id"): list(g) for g in root.iter("{http://www.w3.org/2000/svg}g")}
    assert len(layers["Decoupe"]) == len(paper_pieces())
    assert layers["Gravure"]


def test_main_paper_only(tmp_path: Path) -> None:
    """Avec `--paper`, seul le SVG du papier est écrit, dans le dossier créé au besoin."""
    folder = tmp_path / "sortie"
    main([str(folder), "--paper"])
    assert [f.name for f in folder.iterdir()] == [PAPER_FILE]


def test_parse_proposals_splits_on_commas() -> None:
    """Les propositions sont séparées par des virgules, sans espaces ni vides."""
    assert parse_proposals(" Pierre, Paul ,,Jacques ") == ["Pierre", "Paul", "Jacques"]
    assert parse_proposals("") == []


def test_paper_has_a_label_per_proposal() -> None:
    """Chaque proposition a son label, avec son texte, en plus de la carte graduée."""
    pieces = paper_pieces(["Pierre", "Paul"])
    assert len(pieces) == len(paper_pieces()) + 1
    assert [p.label for p in pieces[:2]] == [
        f"{v.proposal_sheet[0]} Pierre",
        f"{v.proposal_sheet[0]} Paul",
    ]
    # Le texte gravé est celui de la proposition : deux textes différents, deux gravures
    lengths = [sum(w.length for w in p.engravings) for p in pieces[:2]]
    assert lengths[0] != pytest.approx(lengths[1])
    default = sum(w.length for w in paper_pieces()[0].engravings)
    assert default != pytest.approx(lengths[0])


def test_main_proposals_option_overrides_the_default_label(tmp_path: Path) -> None:
    """Avec `--proposals`, le SVG a un contour de découpe de plus par proposition."""
    main([str(tmp_path), "--paper", "--proposals", "A,B,C"])
    root = ET.parse(tmp_path / PAPER_FILE).getroot()  # noqa: S314
    layers = {g.get("id"): list(g) for g in root.iter("{http://www.w3.org/2000/svg}g")}
    assert len(layers["Decoupe"]) == len(paper_pieces(["A", "B", "C"]))
