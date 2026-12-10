"""Vérifie le PDF des feuilles exportées."""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
from build123d import Edge, Face, Location, Wire

from kijuma import config as c
from kijuma.export import PDF_FILE
from kijuma.nest import Piece, Placement, Sheet, line_style
from kijuma.pdf import (
    POINTS_PER_MM,
    build_pdf,
    edge_points,
    escape,
    number,
    page_content,
    parse_dashes,
    stroke_style,
    write_pdf,
)

MIN_CURVE_POINTS = 100


def square_sheet(name: str, size: tuple[float, float] = (60, 40)) -> Sheet:
    """Retourne une feuille avec un carré de 10 mm à (5, 5), plis et gravure compris."""
    outline = Face.make_rect(10, 10).moved(Location((5, 5, 0)))
    fold = Edge.make_line((5, 10), (15, 10))
    engraving = Wire([Edge.make_line((6, 6), (9, 6))])
    mountain = Edge.make_line((5, 8), (15, 8))
    piece = Piece(
        "Carré",
        outline,
        [outline.outer_wire()],
        [fold],
        [engraving],
        mountain_folds=[mountain],
    )
    return Sheet(name, size, [Placement(piece, (0, 0))])


def test_parse_dashes_reads_a_dasharray() -> None:
    """Le motif est lu comme un `stroke-dasharray`, avec espaces ou virgules."""
    assert parse_dashes("3 1.5") == [3, 1.5]
    assert parse_dashes("3,1") == [3, 1]
    assert parse_dashes("") == []


def test_number_has_no_exponent_nor_useless_zeros() -> None:
    """Les nombres du PDF s'écrivent simplement."""
    assert number(3) == "3"
    assert number(0.5) == "0.5"
    assert number(0.00001) == "0"
    assert number(1e-3) == "0.001"


def test_stroke_style_has_weight_color_and_dashes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le trait a l'épaisseur du PDF, la couleur RVB et les pointillés du trait donné."""
    monkeypatch.setattr(c.export.pdf, "line_thickness", 0.5)
    assert stroke_style((0.001, "red", "")) == "0.5 w 1 0 0 RG [] 0 d"
    assert stroke_style((0.001, "blue", "3 2")) == "0.5 w 0 0 1 RG [3 2] 0 d"


def test_escape_protects_pdf_strings() -> None:
    """Les parenthèses et antislashs d'un nom ne cassent pas la chaîne PDF."""
    assert escape(r"a(b)\c") == r"a\(b\)\\c"


def test_edge_points_approach_a_curve() -> None:
    """Un arc est approché par des points sur lui, une droite par ses deux bouts."""
    assert edge_points(Edge.make_line((0, 0), (5, 0))) == [(0, 0), (5, 0)]
    assert len(edge_points(Edge.make_circle(10))) > MIN_CURVE_POINTS


def test_pdf_has_one_page_per_sheet_at_real_size() -> None:
    """Chaque feuille est une page, de sa taille en points."""
    sheets = [square_sheet("a", (60, 40)), square_sheet("b", (100, 50))]
    text = build_pdf(sheets).decode("cp1252")
    assert text.startswith("%PDF-")
    assert text.rstrip().endswith("%%EOF")
    assert "/Count 2" in text
    boxes = re.findall(r"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", text)
    assert [(float(w), float(h)) for w, h in boxes] == [
        pytest.approx((60 * POINTS_PER_MM, 40 * POINTS_PER_MM), abs=1e-3),
        pytest.approx((100 * POINTS_PER_MM, 50 * POINTS_PER_MM), abs=1e-3),
    ]


def test_pdf_cross_reference_points_at_every_object() -> None:
    """La table des références donne la position exacte de chaque objet."""
    data = build_pdf([square_sheet("a"), square_sheet("b")])
    found = re.search(rb"startxref\n(\d+)", data)
    assert found
    start = int(found.group(1))
    assert data[start : start + 4] == b"xref"
    offsets = [int(m) for m in re.findall(rb"(\d{10}) 00000 n", data)]
    for number_, offset in enumerate(offsets, start=1):
        assert data[offset:].startswith(b"%d 0 obj" % number_)


def test_pdf_draws_cuts_folds_and_engravings_with_their_style() -> None:
    """Chaque type de trait a son style, et les pliages leurs pointillés."""
    text = build_pdf([square_sheet("a")]).decode("cp1252")
    for name in ("cut", "valley", "mountain", "engrave"):
        assert stroke_style(line_style(name)) in text
    for name in ("valley", "mountain"):
        dashes = line_style(name)[2]
        assert f"[{' '.join(number(d) for d in parse_dashes(dashes))}] 0 d" in text


def test_pdf_draws_two_lines_per_fold_unless_single(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un pli est tracé de deux lignes parallèles, ou d'une seule avec `single`."""
    sheet = square_sheet("a")
    double = build_pdf([sheet]).decode("cp1252").count(" S\n")
    monkeypatch.setattr(c.export.valley_line, "gap", 0)
    monkeypatch.setattr(c.export.mountain_line, "gap", 0)
    single = build_pdf([sheet]).decode("cp1252").count(" S\n")
    # Un pli vallée et un pli montagne : une ligne de moins pour chacun
    assert double == single + 2


def test_pdf_has_a_rectangle_around_the_pieces() -> None:
    """Le rectangle de fin suit la bounding box des pièces, à `gap` de chaque côté."""
    text = build_pdf([square_sheet("a", (60, 40))]).decode("cp1252")
    assert stroke_style(line_style("end")) in text
    # Le carré de test va de 0 à 10 mm : le rectangle en est à l'écart de `gap`
    gap = c.export.nesting.gap
    zero, far = number(0), number(10 + gap)
    assert f"{zero} {zero} m {far} {zero} l S" in text
    assert f"{far} {zero} m {far} {far} l S" in text
    assert f"{far} {far} m {zero} {far} l S" in text
    assert f"{zero} {far} m {zero} {zero} l S" in text


def test_pdf_has_no_end_line_when_the_sheet_is_nearly_full() -> None:
    """Quand il reste trop peu de feuille, la ligne de fin n'est pas tracée."""
    text = build_pdf([square_sheet("a", (14.5, 40))]).decode("cp1252")
    assert stroke_style(line_style("end")) not in text


def test_pdf_label_has_the_configured_size(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le nom de la feuille est écrit à la taille de la config, en points."""
    monkeypatch.setattr(c.export.pdf, "label_size", 12)
    text = build_pdf([square_sheet("carton-1")]).decode("cp1252")
    size = 12 / POINTS_PER_MM  # le contenu est en mm
    assert f"/F1 {number(size)} Tf" in text
    assert "(carton-1) Tj" in text
    monkeypatch.setattr(c.export.pdf, "label_size", 20)
    other = build_pdf([square_sheet("carton-1")]).decode("cp1252")
    assert f"/F1 {number(20 / POINTS_PER_MM)} Tf" in other


def test_write_pdf_and_main_option(
    tmp_path: Path,
    export_to: Callable[..., None],
) -> None:
    """`write_pdf` écrit le fichier, que l'export ajoute avec `pdf` dans la liste."""
    write_pdf([square_sheet("a")], tmp_path / "x.pdf")
    assert (tmp_path / "x.pdf").read_bytes().startswith(b"%PDF-")
    config = {"accessories_dipsticks_participants": "5"}
    export_to(tmp_path / "avec", export_cardboard_sheet_enable=False, **config)
    assert (tmp_path / "avec" / PDF_FILE).read_bytes().startswith(b"%PDF-")
    export_to(
        tmp_path / "sans",
        export_cardboard_sheet_enable=False,
        export_pdf_enable=False,
        **config,
    )
    assert not (tmp_path / "sans" / PDF_FILE).exists()


def test_page_background_is_the_color_of_the_sheet() -> None:
    """Le fond de la page est la couleur de la matière : rien sans couleur."""
    plain = page_content(square_sheet("Feuille")).decode("cp1252")
    assert " re f" not in plain
    sheet = square_sheet("Feuille")
    sheet.color = "f00"
    content = page_content(sheet).decode("cp1252")
    assert "1 0 0 rg\n0 0 60 40 re f" in content
    # Le fond est dessiné avant les traits
    assert content.index("re f") < content.index(" S")
