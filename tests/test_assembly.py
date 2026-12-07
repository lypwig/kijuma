"""Vérifie que les pièces de l'assemblage ne s'interpénètrent pas."""

from itertools import combinations
from math import cos, pi, radians, sin

import pytest
from build123d import *
from build123d.topology import Shape

from kijuma import config as c
from kijuma import utils as u
from kijuma.animation import dial_angles
from kijuma.assembly import accessories, merit_profile
from kijuma.base import base
from kijuma.booklet import booklet
from kijuma.rivet import rivet

# Seuil sous lequel on ignore le recouvrement : la tige du rivet et son trou ont le même
# diamètre, leurs cylindres confondus donnent environ 0,03 mm³ de bruit de calcul. Le
# cadran arrière tourné à fond laisse aussi un copeau de carton de 0,3 mm, entre sa fenêtre
# et le bord du disque, contre l'arrondi du disque du présentoir (0,02 mm³).
VOLUME_TOLERANCE = 0.1  # mm³

# Épaisseur empilée entre les 2 têtes du rivet : jauge, panneaux (le rabat est le panneau
# avant), cadrans et plis. Le rivet standard, plus court, serre l'empilement : sa tête
# arrière mord dans le carton de la différence, ce qui est voulu et n'est pas compté comme
# un recouvrement.
STACK = (
    2 * c.materials.cardboard.thickness
    + (len(c.materials.colored_paper.mentions) + 2) * u.PAPER_THICKNESS
)


def head_squeeze() -> float:
    """Retourne le volume dont la tête arrière du rivet mord dans le présentoir."""
    head_diam = c.materials.rivets.head_diam
    ring = pi * (head_diam**2 - c.materials.rivets.diam**2) / 4
    return ring * max(0, STACK - c.merit_profile.general.rivet_length)


# Positions testées, en degrés dans le sens de l'animation, depuis le repos des cadrans :
# les angles décroissent de l'arrière à l'avant, et ne dépassent pas la course.
POSITIONS = {
    "initial": (0, 0, 0, 0, 0),
    "arrière seul": (90, 0, 0, 0, 0),
    "arrière à fond": (c.merit_profile.dials.travel, 0, 0, 0, 0),
    "ensemble 30": (30, 30, 30, 30, 30),
    "ensemble 90": (90, 90, 90, 90, 90),
    "ensemble à fond": (c.merit_profile.dials.travel,) * 5,
    "deux paires": (90, 90, 30, 30, 0),
    "escalier 30": (120, 90, 60, 30, 0),
    "escalier 20": (99, 81, 60, 39, 21),
    "escalier fin": (12, 9, 6, 3, 0),
    "escalier haut": (c.merit_profile.dials.travel, 150, 120, 90, 60),
    "fin d'animation": tuple(dial_angles()),
}


@pytest.fixture(scope="module")
def parts() -> list[Shape]:
    """Retourne le présentoir, le rivet et les cadrans de l'assemblage."""
    children = {c.label: c for c in merit_profile().children}
    base_part = children[c.merit_profile.display_stand.group_label].children[0]
    base_part.label = c.merit_profile.display_stand.group_label
    # Chaque cadran est un groupe avec ses smileys : seul son carton compte ici
    dials = []
    for group in children[c.merit_profile.dials.group_label].children:
        dial_part = group.children[0]
        dial_part.label = group.label
        dials.append(dial_part)
    # Le cadran de fond est fixe, derrière les autres : il est en dernier
    backdrop_part = children[c.merit_profile.backdrop.group_label].children[0]
    backdrop_part.label = c.merit_profile.backdrop.group_label
    return [base_part, children[c.materials.rivets.label], *dials, backdrop_part]


def overlaps(parts: list[Shape], angles: tuple[float, ...]) -> list[str]:
    """Retourne les paires de pièces qui se superposent, avec le volume commun."""
    # Les cadrans pivotent autour de l'axe du rivet, qui passe par l'origine, depuis leur
    # repos, décalé de la marge de la course
    moved = [
        *parts[:2],
        *(
            d.rotate(Axis.Y, u.travel_margin + a)
            for d, a in zip(parts[2:-1], angles, strict=True)
        ),
        parts[-1],
    ]
    found = []
    for first, second in combinations(moved, 2):
        volume = sum(solid.volume for solid in (first & second).solids())
        if {first.label, second.label} == {
            c.merit_profile.display_stand.group_label,
            c.materials.rivets.label,
        }:
            volume -= head_squeeze()
        if volume > VOLUME_TOLERANCE:
            found.append(f"{first.label} / {second.label} : {volume:.3f} mm³")
    return found


@pytest.mark.parametrize("angles", POSITIONS.values(), ids=POSITIONS.keys())
def test_parts_do_not_intersect(parts: list[Shape], angles: tuple[float, ...]) -> None:
    """Aucune pièce ne traverse une autre, quelle que soit la position des cadrans."""
    assert not overlaps(parts, angles)


def test_rivet_has_an_identical_head_at_each_end() -> None:
    """Le rivet a une tête à chaque bout, et sa `length` est l'espace entre les deux."""
    head_diam, head_thickness = (
        c.materials.rivets.head_diam,
        c.materials.rivets.head_thickness,
    )
    part = rivet(c.merit_profile.general.rivet_length)
    box = part.bounding_box()
    assert pytest.approx(head_thickness) == box.max.Z
    assert (
        pytest.approx(-c.merit_profile.general.rivet_length - head_thickness) == box.min.Z
    )
    assert pytest.approx(head_diam) == box.size.X
    # Les deux têtes, de part et d'autre de la tige, ont le même volume
    size = (head_diam, head_diam, head_thickness)
    top = Pos(0, 0, head_thickness / 2) * Box(*size)
    bottom = Pos(0, 0, -c.merit_profile.general.rivet_length - head_thickness / 2) * Box(
        *size,
    )
    assert (part & top).volume == pytest.approx((part & bottom).volume)


def test_rivet_heads_rest_on_the_card_and_on_the_back_panel(parts: list[Shape]) -> None:
    """La tête avant est contre la jauge, et la tête arrière contre le panneau arrière."""
    # Si le rivet est plus court que l'empilement, la tête arrière s'enfonce dans le panneau
    rivet_box = parts[1].bounding_box()
    head_thickness = c.materials.rivets.head_thickness
    assert pytest.approx(-u.rivet_seat - head_thickness) == rivet_box.min.Y
    # Une colonne autour du rivet isole le panneau arrière, dont on prend la face arrière :
    # elle s'arrête juste derrière lui, avant le cale-pied replié
    stop = u.base_back + u.min_gap
    column = Pos(0, (stop - 50) / 2, 0) * Box(
        2 * c.materials.rivets.head_diam,
        stop + 50,
        2 * c.materials.rivets.head_diam,
    )
    back = (parts[0] & column).bounding_box().max.Y
    # Un rivet plus long que l'empilement (squeeze < 0) laisse sa tête arrière derrière le
    # panneau, de la différence
    squeeze = STACK - c.merit_profile.general.rivet_length
    expected = back - squeeze
    assert rivet_box.max.Y - head_thickness == pytest.approx(expected, abs=2 * u.min_gap)


def leaf_labels(shape: Shape) -> list[str]:
    """Retourne les labels des pièces, feuilles de l'arborescence de `shape`."""
    children = getattr(shape, "children", [])
    if not children:
        return [shape.label]
    return [label for child in children for label in leaf_labels(child)]


def test_every_engraving_is_labelled_the_same() -> None:
    """Toutes les gravures, du dos au livret, portent le même nom."""
    labels = [
        *leaf_labels(merit_profile()),
        *leaf_labels(accessories()),
        *leaf_labels(booklet()),
    ]
    # Les cadrans et les pages du livret, le présentoir (texte du dos et coins de la feuille
    # sur le rabat), la jauge, le libellé et la platine
    assert (
        labels.count(c.assembly.engraving.label)
        == 2 * len(c.materials.colored_paper.mentions) + 4
    )
    assert not {"Graduations", "Smileys", "Texte"} & set(labels)


def floor_groups() -> dict[str, Shape]:
    """Retourne les groupes du sol, par nom : jauges, propositions et platine."""
    return {p.label: p for p in accessories().children}


def test_floor_accessories_are_grouped_by_kind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Les accessoires du sol forment un groupe : jauges, propositions et platine."""
    monkeypatch.setattr(c.accessories.dipsticks, "participants", (5, 8, 9))
    monkeypatch.setattr(c.accessories.proposal_sheets, "propositions", ("A", "B"))
    assert accessories().label == c.accessories.general.group_label
    assert list(floor_groups()) == [
        c.accessories.dipsticks.floor_group_label,
        c.accessories.proposal_sheets.floor_group_label,
        c.accessories.test_board.group_label,
    ]
    # Seules la jauge et la proposition du rabat restent avec le profil de mérite
    labels = [p.label for p in merit_profile().children]
    assert c.accessories.dipsticks.group_label in labels
    assert c.accessories.proposal_sheets.group_label in labels
    assert c.accessories.test_board.group_label not in labels
    assert len(labels) == len({*labels})
    assert not {p.label for p in accessories().children} & set(labels)


def test_empty_floor_groups_are_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sans autre jauge ni proposition, seule la platine reste au sol."""
    monkeypatch.setattr(c.accessories.dipsticks, "participants", (5,))
    monkeypatch.setattr(c.accessories.proposal_sheets, "propositions", ("A",))
    assert list(floor_groups()) == [c.accessories.test_board.group_label]


def test_other_proposals_are_on_the_floor_left_of_the_display(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La 1ère proposition est sur le rabat, les autres sont posées au sol, une chacune."""
    monkeypatch.setattr(c.accessories.proposal_sheets, "propositions", ("A", "B", "C"))
    prefix = c.accessories.proposal_sheets.group_label
    assert [p.label for p in merit_profile().children].count(prefix) == 1  # celui du rabat
    sheets = floor_groups()[c.accessories.proposal_sheets.floor_group_label]
    assert [p.label for p in sheets.children] == [f"{prefix} B", f"{prefix} C"]


def test_other_cards_are_between_the_display_and_the_proposals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La 1ère jauge est sur le rabat, les autres au sol, avant les libellés."""
    monkeypatch.setattr(c.accessories.dipsticks, "participants", (5, 8, 9))
    monkeypatch.setattr(c.accessories.proposal_sheets, "propositions", ("A", "B"))
    groups = floor_groups()
    cards = {p.label: p for p in groups[c.accessories.dipsticks.floor_group_label].children}
    assert list(cards) == [f"{c.accessories.dipsticks.group_label} {n}" for n in (8, 9)]
    sheets = groups[c.accessories.proposal_sheets.floor_group_label]
    proposal = sheets.children[0]
    display = base().bounding_box()
    for floor_card in cards.values():
        box = floor_card.bounding_box()
        assert display.min.X - c.assembly.positions.x_gap == pytest.approx(
            box.max.X,
            abs=1,
        )
        assert box.min.X > proposal.bounding_box().max.X
    first = next(iter(cards.values()))
    gap = first.bounding_box().min.X - proposal.bounding_box().max.X
    assert gap == pytest.approx(c.assembly.positions.x_gap)


def test_test_board_is_folded_on_the_floor_left_of_the_proposals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La platine de test est au sol, pliée à chaque pli, à `x_gap` des libellés."""
    monkeypatch.setattr(c.accessories.proposal_sheets, "propositions", ("A", "B"))
    groups = floor_groups()
    board = groups[c.accessories.test_board.group_label]
    proposal = groups[c.accessories.proposal_sheets.floor_group_label].children[0]
    box = board.bounding_box()
    # Elle repose sur le sol, comme les libellés, le long du plan avant
    assert pytest.approx(-u.base_half_width) == box.min.Z
    assert pytest.approx(0) == box.min.Y
    assert pytest.approx(c.accessories.test_board.width) == box.size.Y
    assert (
        pytest.approx(
            c.assembly.positions.x_gap,
        )
        == proposal.bounding_box().min.X - box.max.X
    )

    # Chaque côté se plie de `fold_angle`, la tranche reste à plat : le côté du zigzag vers
    # le bas, celui des chiffres vers le haut. Le plus bas point est le bout d'un côté, le
    # plus haut est le coin de la face du dessus, au bout de l'autre
    gap, angle = (
        c.accessories.test_board.fold_gap,
        radians(c.accessories.test_board.fold_angle),
    )
    side = (c.accessories.test_board.height - gap) / 2
    thickness = c.materials.cardboard.thickness
    rise = 2 * side * sin(angle) + thickness * cos(angle)
    assert pytest.approx(rise, abs=0.05) == box.size.Z
    # Un seul carton : une tôle d'une pièce, comme le présentoir, avec ses plis arrondis
    cardboards = [ch for ch in board.children if ch.label == c.materials.cardboard.label]
    assert len(cardboards) == 1
    assert len(cardboards[0].solids()) == 1
    # La platine est plus courte que la pièce à plat, qui est pliée
    assert c.accessories.test_board.height > box.size.X

    # Elle porte ses gravures, sur la face du dessus : le zigzag, les chiffres, et les
    # smileys sur la tranche, à plat
    lines = next(ch for ch in board.children if ch.label == c.assembly.engraving.label)
    assert thickness < lines.bounding_box().max.Z


def test_test_board_follows_the_cards_when_there_are_no_other_proposals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans libellé au sol, la platine est à `x_gap` de la dernière jauge au sol."""
    monkeypatch.setattr(c.accessories.dipsticks, "participants", (5, 8))
    monkeypatch.setattr(c.accessories.proposal_sheets, "propositions", ("A",))
    groups = floor_groups()
    card = groups[c.accessories.dipsticks.floor_group_label].children[0]
    board = groups[c.accessories.test_board.group_label]
    gap = card.bounding_box().min.X - board.bounding_box().max.X
    assert gap == pytest.approx(c.assembly.positions.x_gap)
