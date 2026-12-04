"""
Valeurs de la config : celles de `config.yml`, remplacées par la ligne de commande.

Chaque valeur du fichier est un attribut de ce module (`config.base_size`). Leurs types
sont dans `config.pyi`.
"""

from . import options


def compute(overrides: dict[str, object]) -> dict[str, object]:
    """Retourne les valeurs de la config, `overrides` remplaçant celles du fichier."""
    return {option.name: option.default for option in options.options()} | overrides


globals().update(compute(options.OVERRIDES))
