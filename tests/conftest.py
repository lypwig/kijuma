"""Réglages communs aux tests."""

from collections.abc import Generator

import pytest

from kijuma import config as c


@pytest.fixture(scope="session", autouse=True)
def default_contents() -> Generator[None]:
    """Les tests ne dépendent pas des propositions ni des jauges choisies dans la config."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(c, "proposal_text_content", "Proposition")
        patch.setattr(c, "card_participants", "")
        yield
