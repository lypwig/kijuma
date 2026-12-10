"""Écrit en PDF les feuilles exportées, une page chacune, à leur taille réelle."""

import logging
from collections.abc import Sequence
from math import ceil
from pathlib import Path

from build123d import Edge, GeomType
from build123d.topology import Shape
from PIL import ImageColor

from . import config as c
from .nest import Piece, Sheet, end_lines, hex_color, line_style

logger = logging.getLogger(__name__)

POINTS_PER_MM = 72 / 25.4  # un point PDF vaut 1/72 de pouce
CURVE_STEP = 0.25  # longueur des segments qui approchent une courbe, en mm
LABEL_COLOR = "gray"

Point = tuple[float, float]


def edge_points(edge: Edge) -> list[Point]:
    """Retourne les points de la polyligne qui approche l'arête, en mm."""
    is_line = edge.geom_type == GeomType.LINE
    count = 1 if is_line else max(2, ceil(edge.length / CURVE_STEP))
    points = [edge.position_at(i / count) for i in range(count + 1)]
    return [(p.X, p.Y) for p in points]


def parse_dashes(text: str) -> list[float]:
    """Retourne les longueurs d'un `stroke-dasharray` : tiret, blanc, tiret, blanc..."""
    return [float(value) for value in text.replace(",", " ").split()]


def number(value: float) -> str:
    """Retourne un nombre de PDF, sans exposant et sans zéros inutiles."""
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


def stroke_style(line: tuple[float, str, str]) -> str:
    """
    Retourne les opérateurs PDF d'un trait, en mm.

    La couleur et les pointillés sont ceux de `line` ; l'épaisseur est celle du PDF, pas
    celle du SVG, qui est faite pour la découpe.
    """
    _, color, dashes = line
    red, green, blue = (channel / 255 for channel in ImageColor.getrgb(hex_color(color)))
    pattern = " ".join(number(length) for length in parse_dashes(dashes))
    return (
        f"{number(c.export.pdf.line_thickness)} w "
        f"{number(red)} {number(green)} {number(blue)} RG "
        f"[{pattern}] 0 d"
    )


def stroke_shapes(shapes: Sequence[Shape], line: tuple[float, str, str]) -> list[str]:
    """Retourne les opérateurs PDF qui tracent les arêtes des formes, avec ce trait."""
    commands = [stroke_style(line)]
    for shape in shapes:
        for edge in shape.edges():
            (x, y), *others = edge_points(edge)
            path = [f"{number(x)} {number(y)} m"]
            path += [f"{number(a)} {number(b)} l" for a, b in others]
            commands.append(" ".join(path) + " S")
    return commands


def piece_commands(piece: Piece) -> list[str]:
    """Retourne les opérateurs d'un patron placé : gravures, pliages, puis découpes."""
    return [
        *stroke_shapes(piece.engravings, line_style("engrave")),
        *stroke_shapes(piece.valley_marks(), line_style("valley")),
        *stroke_shapes(piece.mountain_marks(), line_style("mountain")),
        *stroke_shapes(piece.cuts, line_style("cut")),
    ]


def escape(text: str) -> str:
    """Retourne le texte, échappé pour une chaîne PDF."""
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def page_content(sheet: Sheet) -> bytes:
    """Retourne le contenu de la page : la feuille en mm, et son nom en haut à gauche."""
    _, width = sheet.size
    size = c.export.pdf.label_size / POINTS_PER_MM  # en mm, comme le reste de la page
    commands = [f"{number(POINTS_PER_MM)} 0 0 {number(POINTS_PER_MM)} 0 0 cm", "1 J"]
    if sheet.color:
        # Le fond est la couleur de la matière, comme sur la vue 3D
        red, green, blue = (
            channel / 255 for channel in ImageColor.getrgb(hex_color(sheet.color))
        )
        length, height = sheet.size
        commands += [
            f"{number(red)} {number(green)} {number(blue)} rg",
            f"0 0 {number(length)} {number(height)} re f",
        ]
    for placement in sheet.placements:
        commands += piece_commands(placement.placed())

    # Le rectangle qui entoure les patrons découpés
    if lines := end_lines(sheet.placements, sheet.size):
        commands.append(stroke_style(line_style("end")))
        for (x0, y0), (x1, y1) in lines:
            commands.append(f"{number(x0)} {number(y0)} m {number(x1)} {number(y1)} l S")

    # Le nom est dans la marge de la feuille, là où il ne gêne aucun patron
    red, green, blue = (channel / 255 for channel in ImageColor.getrgb(LABEL_COLOR)[:3])
    x, y = c.export.nesting.margin, width - c.export.nesting.margin - size
    commands += [
        "BT",
        f"{number(red)} {number(green)} {number(blue)} rg",
        f"/F1 {number(size)} Tf",
        f"{number(x)} {number(y)} Td",
        f"({escape(sheet.name)}) Tj",
        "ET",
    ]
    return "\n".join(commands).encode("cp1252", errors="replace")


def build_pdf(sheets: list[Sheet]) -> bytes:
    """Retourne le PDF des feuilles : une page à la taille de chacune, en vectoriel."""
    # Objets 1 à 3 : le catalogue, l'arbre des pages et la police, puis deux par page
    first_page = 4
    kids = " ".join(f"{first_page + 2 * i} 0 R" for i in range(len(sheets)))
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(sheets)} >>".encode(),
        (
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
            b"/Encoding /WinAnsiEncoding >>"
        ),
    ]
    for i, sheet in enumerate(sheets):
        length, width = (round(side * POINTS_PER_MM, 3) for side in sheet.size)
        content = page_content(sheet)
        bodies.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {length:g} {width:g}] "
            f"/Resources << /Font << /F1 3 0 R >> >> "
            f"/Contents {first_page + 2 * i + 1} 0 R >>".encode(),
        )
        bodies.append(
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        )

    document = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(bodies, start=1):
        offsets.append(len(document))
        document += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"
    table = len(document)
    document += f"xref\n0 {len(bodies) + 1}\n0000000000 65535 f \n".encode()
    document += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    document += (
        f"trailer\n<< /Size {len(bodies) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF\n"
    ).encode()
    return bytes(document)


def write_pdf(sheets: list[Sheet], path: Path) -> None:
    """Écrit le PDF de toutes les feuilles, une page chacune."""
    logger.info("Écriture de %s", path)
    path.write_bytes(build_pdf(sheets))
