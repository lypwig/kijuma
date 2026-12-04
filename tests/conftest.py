"""Réglages communs aux tests."""

from collections.abc import Callable, Generator
from pathlib import Path

import pytest

from kijuma import config as c
from kijuma import options
from kijuma.export import export


@pytest.fixture(scope="session", autouse=True)
def default_contents() -> Generator[None]:
    """Les tests ne dépendent pas des propositions ni des jauges choisies dans la config."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(c, "viewer_ballot_propositions", ("Proposition",))
        patch.setattr(c, "viewer_ballot_participants", ())
        yield


@pytest.fixture(autouse=True)
def restore_config() -> Generator[None]:
    """Les options de la ligne de commande ne changent la config que le temps du test."""
    saved = dict(vars(c))
    yield
    options.OVERRIDES.clear()
    options.USER_CONFIG = None
    c.__dict__.update(saved)


@pytest.fixture
def export_to() -> Callable[..., None]:
    """Retourne la fonction qui exporte dans un dossier, avec ces valeurs de la config."""

    def run(folder: Path, **values: object) -> None:
        options.set_overrides(values)
        export(folder)

    return run
