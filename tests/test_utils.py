"""Vérifie les fonctions utilitaires : points polaires, pièces peintes, projet."""

import subprocess
import sys
import tomllib
from math import hypot
from pathlib import Path

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u

TOLERANCE = 1e-6


@pytest.mark.parametrize(
    ("radius", "angle", "expected"),
    [(5, 0, (5, 0)), (5, 90, (0, 5)), (2, 180, (-2, 0)), (3, 270, (0, -3))],
)
def test_polar_point_is_at_the_radius_and_angle(
    radius: float,
    angle: float,
    expected: tuple[float, float],
) -> None:
    """Le point polaire est à `radius` de l'origine, `angle` degrés après l'axe X."""
    assert u.polar_point(radius, angle) == pytest.approx(expected, abs=TOLERANCE)


def test_polar_vertices_are_found_at_the_polar_points() -> None:
    """Les sommets d'une esquisse sont retrouvés par leur rayon et leur angle."""
    with BuildSketch() as sketch:
        Circle(10)
    found = u.polar_vertices(sketch.vertices(), 0, [10])
    assert len(found) == 1
    assert hypot(found[0].X - 10, found[0].Y) < u.TOLERANCE


def test_painted_gives_the_label_and_the_color() -> None:
    """La pièce peinte a le label et la couleur du style, et c'est la même pièce."""
    part = Part(Box(1, 1, 1))
    assert u.painted(part, c.construction.rivets.label, c.construction.rivets.color) is part
    assert part.label == c.construction.rivets.label
    assert part.color is not None
    assert tuple(part.color) == tuple(u.rgb(c.construction.rivets.color))


def test_paper_sheet_is_thin_paper_in_front_of_the_xz_plane() -> None:
    """La feuille a l'épaisseur du papier, de y = -épaisseur à 0, et son style."""
    sheet = u.paper_sheet(Face.make_rect(10, 20))
    box = sheet.bounding_box()
    assert pytest.approx((10, 20)) == (box.size.X, box.size.Z)
    assert pytest.approx((-u.PAPER_THICKNESS, 0)) == (box.min.Y, box.max.Y)
    assert sheet.label == c.materials.paper.label


def test_engrave_gives_lines_the_engraving_style() -> None:
    """La gravure est faite de lignes seules, dans `plane`, au style des gravures."""
    plane = Plane.XZ.offset(1)
    line = Wire([Edge.make_line((0, 0), (2, 0))])
    engraving = u.engrave([line, line.moved(Location((0, 1, 0)))], plane)
    assert len(engraving.wires()) == 2  # noqa: PLR2004
    assert not engraving.solids()
    box = engraving.bounding_box()
    # Le plan XZ a sa normale vers -Y : les lignes sont à y = -1
    assert pytest.approx((-1, -1)) == (box.min.Y, box.max.Y)
    assert engraving.label == c.assembly.engraving.label


def test_project_info_is_read_from_the_pyproject() -> None:
    """Le nom, la version, la description et la page d'accueil viennent du pyproject."""
    with Path("pyproject.toml").open("rb") as file:
        data = tomllib.load(file)["project"]
    assert u.project_info() == (
        data["name"],
        data["version"],
        data["description"],
        data["urls"]["Homepage"],
    )


def test_back_front_is_one_board_in_front_of_the_back() -> None:
    """La face avant du panneau arrière est à une épaisseur de carton de son dos."""
    assert u.base_back - u.back_front == pytest.approx(c.materials.cardboard.thickness)


def test_paper_thickness_comes_from_its_weight_and_density() -> None:
    """L'épaisseur du papier (mm) est son grammage (g/m²) sur sa masse volumique (kg/m³)."""
    assert pytest.approx(c.materials.paper.grammage / u.PAPER_DENSITY) == u.PAPER_THICKNESS
    # 240 g/m² à 800 kg/m³ : 0,3 mm
    assert pytest.approx(0.3) == u.PAPER_THICKNESS


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("aaa", (2 / 3,) * 3),
        ("#ff0000", (1, 0, 0)),
        ("00FF00", (0, 1, 0)),
        ("red", (1, 0, 0)),
    ],
)
def test_rgb_reads_hexadecimal_colors(
    text: str,
    expected: tuple[float, float, float],
) -> None:
    """Une couleur s'écrit en hexa de 3 ou 6 chiffres, avec ou sans `#`."""
    assert tuple(u.rgb(text))[:3] == pytest.approx(expected)


def test_rgb_rejects_an_invalid_color() -> None:
    """Une couleur invalide est refusée avec un message."""
    with pytest.raises(ValueError, match="couleur invalide"):
        u.rgb("zzz")


def test_dials_labels_and_colors_must_have_the_same_size() -> None:
    """Des labels et des couleurs de cadrans en nombres différents sont refusés."""
    code = (
        "from kijuma import options\n"
        "options.set_overrides({'merit_profile_dials_labels': ('A',)})\n"
        "import kijuma.utils"
    )
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert (
        "merit_profile_dials_labels (1) et merit_profile_dials_colors (5)" in result.stderr
    )
