"""Le texte gravé d'un seul trait, avec la police monoligne de build123d."""

from build123d import *

FONT = "singleline"  # police de build123d : chaque lettre est un trait, sans contour


def text_strokes(text: str, size: float, spacing: float = 0) -> list[Wire]:
    """
    Construit les traits de `text`, centrés sur l'origine.

    Un retour à la ligne passe à la ligne suivante, `spacing` plus bas : chaque ligne est
    centrée sur l'origine, et l'ensemble aussi.
    """
    lines: list[Wire] = []
    for row, line in enumerate(text.split("\n")):
        if not line.strip():
            continue
        strokes = Compound.make_text(line, size, FONT)
        middle = strokes.bounding_box().center().X
        lines.extend(
            stroke.moved(Location((-middle, -row * spacing, 0)))
            for stroke in strokes.wires()
        )
    center = Compound(lines).bounding_box().center().Y if lines else 0
    return [stroke.moved(Location((0, -center, 0))) for stroke in lines]
