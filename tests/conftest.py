"""Réglages communs aux tests."""

from collections.abc import Generator

import pytest

from kijuma import config as c
from kijuma import options


@pytest.fixture(scope="session", autouse=True)
def default_contents() -> Generator[None]:
    """Les tests ne dépendent pas des propositions ni des jauges choisies dans la config."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(c, "proposal_text_content", ("Proposition",))
        patch.setattr(c, "card_participants", ())
        yield


@pytest.fixture(autouse=True)
def restore_config() -> Generator[None]:
    """Les options de la ligne de commande ne changent la config que le temps du test."""
    saved = dict(vars(c))
    yield
    options.OVERRIDES.clear()
    c.__dict__.update(saved)
