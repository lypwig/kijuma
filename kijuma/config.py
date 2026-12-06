"""
Valeurs de la config : celles de `config.yml`, remplacées par le fichier `--config`.

Chaque section du fichier est un attribut de ce module, et chaque groupe un attribut de
sa section : `config.merit_profile.dials.votes`. Leurs types sont dans `config.pyi`.
"""

from types import SimpleNamespace

from . import options


def compute(overrides: dict[str, object]) -> dict[str, object]:
    """Retourne les valeurs à plat, `overrides` remplaçant celles du fichier."""
    return {option.name: option.value for option in options.options()} | overrides


def namespace(path: tuple[str, ...]) -> SimpleNamespace:
    """Retourne l'objet de la section ou du groupe `path`, créé s'il n'existe pas."""
    node = globals().setdefault(path[0], SimpleNamespace())
    for part in path[1:]:
        if not hasattr(node, part):
            setattr(node, part, SimpleNamespace())
        node = getattr(node, part)
    return node


def apply(values: dict[str, object]) -> None:
    """Met ces valeurs à plat (`section_groupe_cle`) dans la config."""
    paths = {option.name: option.path for option in options.options()}
    for name, value in values.items():
        *parents, key = paths[name]
        setattr(namespace(tuple(parents)), key, value)


def current() -> dict[str, object]:
    """Retourne les valeurs actuelles à plat, pour les remettre ensuite avec `apply`."""
    values: dict[str, object] = {}
    for option in options.options():
        *parents, key = option.path
        values[option.name] = getattr(namespace(tuple(parents)), key)
    return values


apply(compute(options.OVERRIDES))
