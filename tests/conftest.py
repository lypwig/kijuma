"""Réglages communs aux tests."""

from collections.abc import Callable, Generator
from pathlib import Path

import pytest
from build123d import Solid

from kijuma import config as c
from kijuma import options
from kijuma.base import base
from kijuma.export import export


@pytest.fixture(scope="session", autouse=True)
def default_contents() -> Generator[None]:
    """Les tests ne dépendent pas du contenu, des feuilles ni des nombres de pièces."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(c.accessories.proposal_sheets, "propositions", ("Proposition",))
        patch.setattr(c.accessories.dipsticks, "participants", ())
        patch.setattr(c.export.paper_sheet, "by_color", False)
        patch.setattr(c.export.paper_sheet, "double_sided", False)
        for group in (c.merit_profile.general, c.booklet.general, c.accessories.test_board):
            patch.setattr(group, "amount", 1)
        yield


@pytest.fixture(autouse=True)
def restore_config() -> Generator[None]:
    """Les options de la ligne de commande ne changent la config que le temps du test."""
    saved = c.current()
    yield
    options.OVERRIDES.clear()
    options.USER_CONFIG = None
    c.apply(saved)


@pytest.fixture
def export_to() -> Callable[..., None]:
    """Retourne la fonction qui exporte dans un dossier, avec ces valeurs de la config."""

    def run(folder: Path, **values: object) -> None:
        options.set_overrides(values)
        export(folder)

    return run


@pytest.fixture(scope="module")
def body() -> Solid:
    """Retourne le corps du présentoir, construit une fois avec la configuration."""
    return max(base().solids(), key=lambda s: s.volume)
