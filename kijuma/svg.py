"""Écrit une feuille rangée en SVG : un groupe par pièce, un calque par type de trait."""

from collections import Counter
from xml.etree import ElementTree as ET

from build123d import *

from .nest import (
    Piece,
    Placement,
    end_lines,
    line_style,
)

END_GROUP = "Fin"  # groupe SVG de la ligne où s'arrête le rangement


SVG_NAMESPACE = "http://www.w3.org/2000/svg"


def add_layer(svg: ExportSVG, name: str, line: tuple[float, str, str]) -> None:
    """Ajoute au SVG le calque `name`, de trait (épaisseur, couleur, pointillés)."""
    weight, color, _ = line
    svg.add_layer(name, line_color=color, line_weight=weight, line_type=LineType.CONTINUOUS)


def group_ids(pieces: list[Piece]) -> list[str]:
    """Retourne l'identifiant du groupe de chaque patron : son label, rendu unique."""
    seen: Counter[str] = Counter()
    ids = []
    for piece in pieces:
        seen[piece.label] += 1
        count = seen[piece.label]
        ids.append(piece.label if count == 1 else f"{piece.label} {count}")
    return ids


def finish_svg(
    path: str,
    groups: list[str],
    sheet: tuple[float, float],
    dashes: dict[str, str],
) -> None:
    """
    Regroupe les calques `groupe/type` du SVG `path` par pièce, et lui donne la feuille.

    Le document a la taille de la feuille (longueur, largeur), son coin en bas à gauche en
    (0, 0), comme les placements. `dashes` donne les pointillés de chaque type de calque,
    en `stroke-dasharray` SVG, vide pour un trait continu.
    """
    ET.register_namespace("", SVG_NAMESPACE)
    tree = ET.parse(path)  # noqa: S314
    root = tree.getroot()
    length, width = sheet
    root.set("width", f"{length:g}mm")
    root.set("height", f"{width:g}mm")
    root.set("viewBox", f"0 {-width:g} {length:g} {width:g}")

    # Le groupe qui englobait tout n'existe plus : chaque groupe de pièce, à la racine,
    # reprend sa transformation (axe Y vers le haut) et ses attributs de trait
    container = root[0]
    wrappers = {
        group: ET.Element("g", {"id": group, **container.attrib}) for group in groups
    }
    for layer in list(container):
        group = (layer.get("id") or "").rpartition("/")[0]
        kind = (layer.get("id") or "").rpartition("/")[2]
        if dash := dashes.get(kind):
            layer.set("stroke-dasharray", dash)
        else:
            layer.attrib.pop("stroke-dasharray", None)
        if group in wrappers:
            wrappers[group].append(layer)
    root.remove(container)
    root.extend(wrapper for wrapper in wrappers.values() if len(wrapper))
    ET.indent(tree, "  ")
    tree.write(path, encoding="utf-8", xml_declaration=True)


def export_svg(
    placements: list[Placement],
    path: str,
    sheet: tuple[float, float],
    *,
    mirror: bool = False,
) -> None:
    """
    Écrit le SVG de la feuille `sheet` (longueur, largeur) : un groupe par pièce.

    Le groupe d'une pièce, à la racine du SVG et portant son label, contient ses calques
    Decoupe, Vallee, Montagne et Gravure, nommés `label/calque`. Leurs pointillés viennent
    de la config. Chaque pli est tracé par une ou deux lignes (`Piece.valley_marks`). Un
    dernier groupe, `Fin`, est le rectangle qui entoure les patrons découpés, à l'écart de
    `export.nesting.gap`, sauf s'il reste trop peu de feuille.

    Avec `mirror`, toute la feuille est retournée en miroir, d'avant en arrière : le carton
    se pose verso vers le haut, sans que les pièces sortent de la feuille.
    """
    length = sheet[0]
    moved = [p.placed() for p in placements]
    if mirror:
        moved = [piece.mirrored(length) for piece in moved]
    groups = group_ids(moved)
    kinds = (
        ("Decoupe", line_style("cut")),
        ("Vallee", line_style("valley")),
        ("Montagne", line_style("mountain")),
        ("Gravure", line_style("engrave")),
        (END_GROUP, line_style("end")),
    )
    svg = ExportSVG(unit=Unit.MM, margin=0)
    for group in groups:
        for kind, line in kinds[:-1]:
            add_layer(svg, f"{group}/{kind}", line)
    add_layer(svg, f"{END_GROUP}/{END_GROUP}", line_style("end"))
    for group, piece in zip(groups, moved, strict=True):
        svg.add_shape(piece.cuts, f"{group}/Decoupe")
        svg.add_shape(piece.valley_marks(), f"{group}/Vallee")
        svg.add_shape(piece.mountain_marks(), f"{group}/Montagne")
        svg.add_shape(piece.engravings, f"{group}/Gravure")
    for start, end in end_lines(placements, sheet) or []:
        line = Edge.make_line(start, end)
        if mirror:
            line = line.mirror(Plane.YZ).moved(Location((length, 0, 0)))
        svg.add_shape(line, f"{END_GROUP}/{END_GROUP}")
    svg.write(path)
    finish_svg(path, [*groups, END_GROUP], sheet, {k: line[2] for k, line in kinds})
