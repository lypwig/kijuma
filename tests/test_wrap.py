"""Vérifie le rabat du présentoir : fentes, arcs, coins gravés et texte du dos."""

from datetime import date
from math import asin, cos, degrees, hypot, radians, sin, sqrt

import pytest
from build123d import *

from kijuma import config as c
from kijuma import utils as u
from kijuma.layout import tab_line_start, top_arc_radius
from kijuma.strips import strips
from kijuma.wrap import (
    back_outer_plane,
    back_sheet_strokes,
    back_strokes,
    back_text,
    stand_engraving,
    wrap_arc_slit,
    wrap_arc_start,
    wrap_corner_marks,
    wrap_lines,
    wrap_slits,
    wrap_tab_direction,
)

from .helpers import (
    FLAT_NORMAL,
    TOLERANCE,
    has_material,
    wrap_arc_end,
    wrap_outer_y,
    wrap_tab_out,
)


def test_front_panel_is_the_wrap(body: Solid) -> None:
    """Le panneau avant est le rabat : sous la découpe en V, sans tranche à droite."""
    wraps = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.PLANE
        and f.normal_at().Y < -FLAT_NORMAL
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == f.center().Y
    ]
    assert len(wraps) == 1, "face extérieure du rabat introuvable"
    box = wraps[0].bounding_box()
    half, disc = (
        c.merit_profile.display_stand.width / 2,
        c.merit_profile.dials.disc_diameter / 2,
    )
    # Le rabat part du bord droit et va vers la gauche, jusqu'au bord gauche du présentoir,
    # comme le panneau arrière : sous le tenon, il n'a pas de dépouille
    assert pytest.approx(-half, abs=TOLERANCE) == box.min.X
    assert pytest.approx(half, abs=TOLERANCE) == box.max.X
    assert pytest.approx(-half, abs=TOLERANCE) == box.min.Z
    assert pytest.approx(disc, abs=TOLERANCE) == box.max.Z
    # Il n'y a plus de tranche : le bord droit du présentoir est celui des panneaux
    assert pytest.approx(half, abs=TOLERANCE) == body.bounding_box().max.X


def test_front_panel_is_folded_at_the_bottom(body: Solid) -> None:
    """Le panneau avant est plié par le bas, comme le panneau arrière : une seule tôle."""
    bottom = [
        f
        for f in body.faces()
        if f.geom_type == GeomType.CYLINDER
        and -c.merit_profile.display_stand.width / 2 > f.center().Z
    ]
    # Deux plis, sur toute la largeur du panneau arrière
    assert len(bottom) >= 2
    widths = [f.bounding_box().size.X for f in bottom]
    assert max(widths) == pytest.approx(c.merit_profile.display_stand.width, abs=TOLERANCE)


def test_wrap_has_disc_and_rivet_hole(body: Solid) -> None:
    """Le rabat a le disque des cadrans, et un trou pour la tige du rivet en son centre."""
    circles = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
    ]
    holes = [
        e
        for e in circles
        if c.materials.rivets.diam / 2 == pytest.approx(e.radius)
        and hypot(e.arc_center.X, e.arc_center.Z) < TOLERANCE
    ]
    assert len(holes) == 1
    assert pytest.approx(0, abs=TOLERANCE) == holes[0].arc_center.X
    assert pytest.approx(0, abs=TOLERANCE) == holes[0].arc_center.Z
    assert any(
        pytest.approx(c.merit_profile.dials.disc_diameter / 2) == e.radius for e in circles
    )


def corner_fillet_centers() -> list[tuple[float, float]]:
    """Retourne les centres des arrondis du haut des arcs, et du côté droit du rabat."""
    # Le haut de l'arc : le bord de la découpe, qui part du rivet, rejoint le cercle à angle
    # droit. Le centre est à `r` sous le bord, et à `rayon - r` du rivet : ses abscisses le
    # long du bord et en dessous de lui forment un triangle rectangle.
    large = c.construction.fillet.large
    angle = radians(u.travel_margin)

    def top(radius: float) -> tuple[float, float]:
        near = sqrt((radius - large) ** 2 - large**2)
        return (
            -near * cos(angle) - large * sin(angle),
            near * sin(angle) - large * cos(angle),
        )

    # À gauche, le cercle est celui de la gravure, qui laisse les onglets accessibles. À
    # droite, c'est le diamètre des cadrans, que le panneau cache : le côté droit a le haut
    # de l'arc, son pied sur la découpe oblique, et la rencontre de celle-ci avec le côté
    radius = u.dial_radius
    left, right = top(u.tab_base_radius), top(radius)
    dx, dy = wrap_tab_direction()
    nx, ny = wrap_tab_out()
    r, half = large, c.merit_profile.display_stand.width / 2
    along = sqrt((radius + r) ** 2 - r**2)
    foot = -(along * dx + r * nx), along * dy + r * ny
    reach = (half - r - r * nx) / -dx
    side = half - r, reach * dy - r * ny
    return [left, (-right[0], right[1]), foot, side]


def oblique_fillet_centers() -> list[tuple[float, float]]:
    """Retourne les centres des congés de la découpe oblique gauche : pied et côté."""
    dx, dy = wrap_tab_direction()
    nx, ny = wrap_tab_out()
    r = c.construction.fillet.large
    # Au pied de l'arc de la gravure, le coin rentrant est entre l'arc et la découpe
    # oblique : le centre est dans le vide, à `r` de la découpe et à `rayon + r` du rivet
    base = u.tab_base_radius
    along = sqrt((base + r) ** 2 - r**2)
    foot = along * dx + r * nx, along * dy + r * ny
    # Au côté gauche, le coin est entre la découpe oblique et le côté : le centre est à `r`
    # de l'un et de l'autre, côté matière
    x = -c.merit_profile.display_stand.width / 2 + r
    side = x, (-r - x * nx) / ny
    return [foot, side]


def strip_arcs(body: Solid) -> list[Edge]:
    """Retourne les mini arrondis du bord de l'échancrure du tenon de droite."""
    (strip,) = strips()
    reach = u.notch_half(strip.width) + c.construction.fillet.light * 2
    return [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(c.construction.fillet.light, abs=TOLERANCE) == e.radius
        and hypot(e.arc_center.X - strip.center[0], e.arc_center.Z - strip.center[1])
        < reach + abs(strip.depth) + c.construction.fillet.light
    ]


def test_strip_notch_mouth_is_rounded(body: Solid) -> None:
    """Les 2 coins du rabat qui bordent l'entrée de l'échancrure du tenon sont arrondis."""
    assert len(strip_arcs(body)) == 2


def wrap_arcs(body: Solid) -> list[Edge]:
    """Retourne les arcs d'arrondi du rabat, sans le rivet ni l'échancrure du tenon."""
    notch = strip_arcs(body)
    return [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and any(
            pytest.approx(r, abs=TOLERANCE) == e.radius
            for r in (c.construction.fillet.large, c.construction.fillet.light)
        )
        # Le trou du rivet, au centre, peut avoir le même rayon que les angles
        and hypot(e.arc_center.X, e.arc_center.Z) > c.materials.rivets.diam
        and e not in notch
    ]


def by_place(point: tuple[float, float]) -> tuple[float, float]:
    """Retourne la clé de tri d'un centre, insensible au bruit de calcul."""
    return round(point[0], 1), round(point[1], 1)


def test_wrap_has_eight_rounded_corners(body: Solid) -> None:
    """Les 2 arcs, leurs pieds, les côtés bas et le disque sont arrondis."""
    centers = sorted(
        ((e.arc_center.X, e.arc_center.Z) for e in wrap_arcs(body)),
        key=by_place,
    )
    # Les coins rentrants du disque : à `construction.fillet.light` au-dessus des bords de
    # la découpe
    small = c.construction.fillet.light
    gap = degrees(asin(small / (u.disc_radius + small)))
    disc = [
        u.polar_point(u.disc_radius + small, angle)
        for angle in (u.travel_margin + gap, 180 - u.travel_margin - gap)
    ]
    expected = sorted(
        [*disc, *oblique_fillet_centers(), *corner_fillet_centers()],
        key=by_place,
    )
    assert len(centers) == len(expected)
    for center, target in zip(centers, expected, strict=True):
        assert hypot(center[0] - target[0], center[1] - target[1]) < TOLERANCE


def test_wrap_left_edge_follows_the_dial_engraving_circle(body: Solid) -> None:
    """La découpe rejoint le cercle de la gravure des cadrans, puis l'arc descend."""
    radius = u.tab_base_radius
    (x1, z1), (x2, z2) = wrap_arc_start(), wrap_arc_end()
    assert hypot(x1, z1) == pytest.approx(radius)
    assert hypot(x2, z2) == pytest.approx(radius)
    assert z1 == pytest.approx(u.cut_height(x1))  # sur le bord de la découpe en V
    # Il rejoint la découpe oblique, qui passe par le rivet
    dx, dy = wrap_tab_direction()
    assert x2 * dy - z2 * dx == pytest.approx(0, abs=TOLERANCE)

    # L'arc est centré sur le rivet, comme la gravure : le rabat ne s'en écarte jamais
    arcs = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(radius, abs=TOLERANCE) == e.radius
        and e.center().X < 0
    ]
    assert len(arcs) == 1
    assert hypot(arcs[0].arc_center.X, arcs[0].arc_center.Z) < TOLERANCE
    # Il passe par la gauche du cercle, entre ses 2 bouts arrondis
    box = arcs[0].bounding_box()
    assert pytest.approx(-radius, abs=TOLERANCE) == box.min.X
    assert box.max.Z > 0 > box.min.Z
    assert z1 > box.max.Z
    assert z2 - radius < box.min.Z

    # Le bord de la découpe va du disque à l'arc : l'arrondi raccourcit son bout
    edges = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and e.center().X < 0
        and e.center().Z > 0
        and pytest.approx(u.cut_height(e.center().X), abs=TOLERANCE) == e.center().Z
    ]
    assert len(edges) == 1
    far = max(hypot(p.X, p.Z) for p in (edges[0].position_at(0), edges[0].position_at(1)))
    assert far == pytest.approx(
        sqrt((radius - c.construction.fillet.large) ** 2 - c.construction.fillet.large**2),
        abs=TOLERANCE,
    )


def test_wrap_circular_slit_follows_the_bottom_of_the_dipstick(body: Solid) -> None:
    """La fente circulaire est un trait : l'arc, puis des queues le long de la jauge."""
    slit = wrap_arc_slit()
    assert not slit.is_closed
    circles = [e for e in slit.edges() if e.geom_type == GeomType.CIRCLE]
    lines = [e for e in slit.edges() if e.geom_type == GeomType.LINE]
    ring = c.merit_profile.dipstick_slots.diameter / 2
    large = c.construction.fillet.large
    (arc,) = [e for e in circles if e.radius == pytest.approx(ring)]
    assert pytest.approx(0, abs=TOLERANCE) == arc.arc_center.X
    # Un congé large à chaque virage, de part et d'autre de l'arc
    fillets = [e for e in circles if e is not arc]
    assert len(fillets) == 2
    assert all(f.radius == pytest.approx(large) for f in fillets)
    assert len(lines) == 4

    # Chaque bout de l'arc descend à la verticale jusqu'au bas de la jauge...
    bottom = -c.accessories.dipsticks.bottom_depth
    verticals = sorted(
        (e for e in lines if abs(e.start_point().X - e.end_point().X) < TOLERANCE),
        key=lambda e: e.center().X,
    )
    assert len(verticals) == 2
    for line, x in zip(verticals, (-ring, ring), strict=True):
        assert pytest.approx(x, abs=TOLERANCE) == line.center().X
        assert pytest.approx(0, abs=TOLERANCE) == max(
            line.start_point().Y,
            line.end_point().Y,
        )
        # Elle s'arrête un congé avant le bas
        assert pytest.approx(bottom + large, abs=TOLERANCE) == min(
            line.start_point().Y,
            line.end_point().Y,
        )

    # ... puis, après le congé, part à l'horizontale vers l'extérieur, à la hauteur du bas,
    # jusqu'à l'arrondi des coins de la jauge
    horizontals = [e for e in lines if e not in verticals]
    reach = c.accessories.dipsticks
    stop = ring + c.merit_profile.dipstick_slots.tail
    limit = (u.disc_radius + reach.ear_length) * cos(radians(u.travel_margin)) - large
    assert stop <= limit
    for line in horizontals:
        assert pytest.approx(bottom, abs=TOLERANCE) == line.start_point().Y
        assert pytest.approx(bottom, abs=TOLERANCE) == line.end_point().Y
        xs = sorted(abs(p.X) for p in (line.start_point(), line.end_point()))
        assert pytest.approx(ring + large, abs=TOLERANCE) == xs[0]
        assert pytest.approx(stop, abs=TOLERANCE) == xs[1]

    # Sans épaisseur, la fente n'évide pas le panneau : il n'a pas de bout arrondi de fente
    holes = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.CIRCLE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and pytest.approx(1, abs=TOLERANCE) == e.radius
    ]
    assert not holes


def test_wrap_horizontal_slits_have_their_own_width() -> None:
    """Chaque fente horizontale a sa largeur, centrée sur le rivet."""
    slots = c.merit_profile.proposal_slots
    middle = -slots.y
    edge = c.accessories.proposal_sheets.height / 2 + slots.gap
    for slit, side in zip(wrap_slits(), (-1, 1), strict=True):
        box = slit.bounding_box()
        assert pytest.approx(slots.width, abs=TOLERANCE) == box.size.X
        assert pytest.approx(0, abs=TOLERANCE) == box.center().X
        # Le trait est à la moitié de l'écart du milieu, et l'arc va vers le centre
        line = middle + side * edge
        bulge = slots.arc_width / 2 - slots.arc_offset
        assert pytest.approx(bulge, abs=TOLERANCE) == box.size.Y
        assert (box.max.Y if side > 0 else box.min.Y) == pytest.approx(line, abs=TOLERANCE)


def test_wrap_horizontal_slits_have_a_shifted_arc_and_no_fillet() -> None:
    """Chaque fente est 2 traits, 2 congés et un arc dont le centre est décalé."""
    slots = c.merit_profile.proposal_slots
    middle = -slots.y
    edge = c.accessories.proposal_sheets.height / 2 + slots.gap
    for slit, side in zip(wrap_slits(), (-1, 1), strict=True):
        circles = [e for e in slit.edges() if e.geom_type == GeomType.CIRCLE]
        (arc,) = [e for e in circles if e.radius == pytest.approx(slots.arc_width / 2)]
        fillets = [e for e in circles if e is not arc]
        assert len(fillets) == 2
        assert all(f.radius == pytest.approx(c.construction.fillet.large) for f in fillets)
        lines = [e for e in slit.edges() if e.geom_type == GeomType.LINE]
        assert len(lines) == 2
        assert all(abs(e.start_point().Y - e.end_point().Y) < TOLERANCE for e in lines)

        # Le centre est au milieu du trait, décalé vers l'extérieur
        assert arc.radius == pytest.approx(slots.arc_width / 2)
        center = arc.arc_center
        assert pytest.approx(0, abs=TOLERANCE) == center.X
        assert pytest.approx(
            middle + side * (edge + slots.arc_offset),
            abs=0.01,
        ) == (center.Y)
        # Et l'arc dépasse du trait vers le centre du libellé
        box = arc.bounding_box()
        assert (box.min.Y if side > 0 else box.max.Y) == pytest.approx(
            middle + side * (edge + slots.arc_offset - slots.arc_width / 2),
            abs=TOLERANCE,
        )


def test_wrap_slit_arc_must_fit_the_slit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un arc plus grand que la fente, ou qui ne dépasse pas du trait, est refusé."""
    monkeypatch.setattr(c.merit_profile.proposal_slots, "arc_width", 400)
    with pytest.raises(ValueError, match="arc_width"):
        wrap_slits()
    monkeypatch.setattr(c.merit_profile.proposal_slots, "arc_width", 30)
    monkeypatch.setattr(c.merit_profile.proposal_slots, "arc_offset", 15)
    with pytest.raises(ValueError, match="arc_offset"):
        wrap_slits()


def test_wrap_lines_lie_on_both_faces_of_the_wrap(body: Solid) -> None:
    """Les fentes sont visibles en traits fins, sur les 2 faces du rabat."""
    lines = wrap_lines()
    assert len(lines.wires()) == 6
    for wire in lines.wires():
        assert all(v.distance_to(body) < TOLERANCE for v in wire.vertices())
    # Ce sont des traits de découpe, à leur style
    assert lines.label == c.assembly.cut.label
    assert lines.color is not None
    assert tuple(lines.color) == tuple(u.rgb(c.assembly.cut.color))
    ys = {round(v.Y, 3) for v in lines.vertices()}
    assert ys == {0, round(c.materials.cardboard.thickness, 3)}


def test_wrap_horizontal_slits_are_a_single_open_line() -> None:
    """Les fentes sont de simples traits : un fil ouvert, sans épaisseur."""
    for slit in wrap_slits():
        assert not slit.is_closed
        assert len(slit.edges()) == 5


def test_back_panel_is_cut_on_the_left_along_the_engraving_arc(body: Solid) -> None:
    """Le panneau arrière est découpé à gauche, du cercle de la gravure jusqu'au côté."""
    half = c.merit_profile.display_stand.width / 2
    middle = u.base_back - c.materials.cardboard.thickness / 2
    # Entre les 2 bords de la découpe, horizontal en haut et radial en bas : la direction
    # moyenne, au-delà du cercle
    top = (-1, 0)
    x, z = tab_line_start()
    bottom = x / hypot(x, z), z / hypot(x, z)
    mean = top[0] + bottom[0], top[1] + bottom[1]
    scale = (u.tab_base_radius + half) / 2 / hypot(*mean)
    assert not has_material(body, (mean[0] * scale, middle, mean[1] * scale))
    # En deçà du cercle de la gravure, comme au-dessus de la découpe, il y a de la matière
    inner = (u.tab_base_radius - 2) / hypot(*mean)
    assert has_material(body, (mean[0] * inner, middle, mean[1] * inner))
    assert has_material(body, (-half + 5, middle, 15))
    # Le bord haut est horizontal, à `window_margin` sous la découpe en V au côté du
    # panneau : de la matière juste au-dessus, rien dessous
    level = u.cut_height(half) - c.merit_profile.display_stand.window_margin
    edge = -(u.tab_base_radius + half) / 2
    assert has_material(body, (edge, middle, level + 1))
    assert not has_material(body, (edge, middle, level - 1))
    # Sous la découpe oblique, le panneau arrière est plein
    assert has_material(body, (-half + 5, middle, -half + 5))


def test_wrap_edge_goes_down_vertically_from_the_oblique_cut_to_the_bottom(
    body: Solid,
) -> None:
    """Sous la découpe oblique, le bord du rabat descend jusqu'au pli du bas."""
    x = -c.merit_profile.display_stand.width / 2
    verticals = [
        e
        for e in body.edges()
        if e.geom_type == GeomType.LINE
        and pytest.approx(wrap_outer_y(), abs=TOLERANCE) == e.center().Y
        and abs(e.position_at(0).X - x) < TOLERANCE
        and abs(e.position_at(1).X - x) < TOLERANCE
        and min(e.position_at(0).Z, e.position_at(1).Z)
        == pytest.approx(-c.merit_profile.display_stand.width / 2)
    ]
    assert verticals, "bord vertical du rabat introuvable jusqu'au bas du présentoir"


def test_back_text_gathers_the_project_values_and_the_date() -> None:
    """Le texte du dos suit le gabarit : description, nom, version, date, adresse."""
    version = u.project_info().version
    expected = f"Kit de jugement majoritaire\nKijuma v{version}\n"
    assert (
        back_text(date(2026, 12, 1)) == expected + "codeberg.org/lipwig/kijuma\n01/12/2026"
    )


def test_back_text_follows_the_template(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le gabarit de config donne le texte : variables entre accolades, espaces tolérés."""
    info = u.project_info()
    template = "{{title}} / {{ name }} / {{homepage}} / {{title}}"
    monkeypatch.setattr(c.merit_profile.back_text, "template", template)
    assert back_text() == f"Kijuma / {info.name} / {info.homepage} / Kijuma"
    # Sans variable, le texte est celui du gabarit
    monkeypatch.setattr(c.merit_profile.back_text, "template", "Rien à remplacer")
    assert back_text() == "Rien à remplacer"


def test_back_text_can_have_several_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un retour à la ligne du gabarit grave 2 lignes, centrées sur l'axe du présentoir."""
    one = Compound(back_strokes()).bounding_box()
    monkeypatch.setattr(
        c.merit_profile.back_text,
        "template",
        "{{title}} v{{version}}\n{{url}}",
    )
    box = Compound(back_strokes()).bounding_box()
    # Les lignes se suivent vers le bas : 2 lignes sont moins hautes que 4
    assert box.size.Y + c.merit_profile.back_text.spacing < one.size.Y
    # Elles restent centrées sur l'axe, à `back_text.y` au-dessus de l'axe des cadrans
    assert pytest.approx(0, abs=TOLERANCE) == box.center().X
    assert pytest.approx(c.merit_profile.back_text.y, abs=TOLERANCE) == box.center().Y


def test_back_text_must_fit_under_the_top_arc(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un texte qui dépasse de l'arc du haut du panneau arrière est refusé."""
    monkeypatch.setattr(c.merit_profile.back_text, "template", "x" * 200)  # trop large
    with pytest.raises(ValueError, match="trop grand"):
        back_strokes()
    monkeypatch.undo()
    monkeypatch.setattr(c.merit_profile.back_text, "y", top_arc_radius())
    with pytest.raises(ValueError, match="trop grand"):
        back_strokes()


def test_back_text_refuses_an_unknown_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Une variable inconnue du gabarit est une erreur, qui nomme la variable."""
    monkeypatch.setattr(c.merit_profile.back_text, "template", "{{title}} - {{auteur}}")
    with pytest.raises(ValueError, match="auteur"):
        back_text()


def test_back_text_is_engraved_on_the_outer_face_of_the_back_panel() -> None:
    """Le texte est sur la face extérieure du panneau arrière, en haut, lu de derrière."""
    engraving = stand_engraving()
    assert engraving.label == c.assembly.engraving.label
    assert not engraving.solids()
    # La gravure est d'un seul tenant : le texte, puis les coins de la feuille, devant
    marks = len(wrap_corner_marks())
    assert len(engraving.wires()) == len(back_strokes()) + marks
    text = Compound([w for w in engraving.wires() if w.center().Y > 1])
    assert len(text.wires()) == len(back_strokes())
    # Il est dans le plan de la face extérieure, au-dessus du rivet, au milieu
    for vertex in text.vertices():
        assert pytest.approx(u.base_back, abs=TOLERANCE) == vertex.Y
        assert vertex.Z > 0
    box = text.bounding_box()
    assert pytest.approx(0, abs=TOLERANCE) == box.center().X
    assert pytest.approx(c.merit_profile.back_text.y, abs=TOLERANCE) == box.center().Z
    assert hypot(box.max.X, box.max.Z) < top_arc_radius()


def test_corner_marks_frame_the_proposal_sheet() -> None:
    """Les 2 coins du haut de la feuille sont des L arrondis, de `corner_size` de côté."""
    sheet = c.accessories.proposal_sheets
    middle = -c.merit_profile.proposal_slots.y
    marks = wrap_corner_marks()
    assert len(marks) == 2
    corners = set()
    for mark in marks:
        box = mark.bounding_box()
        assert not mark.is_closed
        assert pytest.approx(sheet.corner_size, abs=TOLERANCE) == box.size.X
        assert pytest.approx(sheet.corner_size, abs=TOLERANCE) == box.size.Y
        # 2 côtés droits, et un congé large entre eux, du coin de la feuille
        (arc,) = mark.edges().filter_by(GeomType.CIRCLE)
        assert arc.radius == pytest.approx(c.construction.fillet.large)
        assert len(mark.edges().filter_by(GeomType.LINE)) == 2
        # Le coin est celui de la feuille, côté extérieur
        x = box.max.X if box.center().X > 0 else box.min.X
        y = box.max.Y if middle < box.center().Y else box.min.Y
        corners.add((round(x, 3), round(y - middle, 3)))
    half = (sheet.width / 2, sheet.height / 2)
    assert corners == {(round(sx * half[0], 3), round(half[1], 3)) for sx in (-1, 1)}


def test_corner_marks_are_engraved_on_the_front_face() -> None:
    """Les coins sont gravés sur la face avant du rabat, à y = 0, avec le texte du dos."""
    fronts = [w for w in stand_engraving().wires() if w.center().Y < 1]
    assert len(fronts) == len(wrap_corner_marks())
    assert all(pytest.approx(0, abs=TOLERANCE) == v.Y for w in fronts for v in w.vertices())


def test_corner_marks_must_be_longer_than_the_fillet(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un côté plus court que le congé est refusé."""
    monkeypatch.setattr(c.accessories.proposal_sheets, "corner_size", 2)
    with pytest.raises(ValueError, match="corner_size"):
        wrap_corner_marks()


def test_back_text_reads_from_behind() -> None:
    """Le texte est lisible de derrière : de gauche à droite, c'est vers -X."""
    plane = back_outer_plane()
    assert pytest.approx(-1) == plane.x_dir.X
    assert pytest.approx(1) == plane.z_dir.Y  # la face regarde vers l'arrière
    # Dans la tôle, dessinée vue de devant, le texte est retourné de gauche à droite
    flat, read = back_sheet_strokes(), back_strokes()
    for sheet, stroke in zip(flat, read, strict=True):
        assert (
            pytest.approx(
                -stroke.bounding_box().center().X,
            )
            == sheet.bounding_box().center().X
        )
        assert (
            pytest.approx(
                stroke.bounding_box().center().Y,
            )
            == sheet.bounding_box().center().Y
        )
