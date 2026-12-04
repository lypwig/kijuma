"""
Lecture de la config : `config.yml`, et un fichier de config donné avec `--config`.

Le fichier a 2 niveaux : `base:` puis `size:` donne la valeur `base_size`. Une valeur dont
le nom n'a pas de `_` reste au 1er niveau. Les listes de longueur libre ont un commentaire
qui finit par "(liste)", les autres ont une longueur fixe.
"""

import re
import sys
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml

ROOT_CONFIG = Path(__file__).parent.parent / "config.yml"  # à la racine du dépôt
# Installé, le fichier est dans le paquet (voir `force-include` dans pyproject.toml)
CONFIG = ROOT_CONFIG if ROOT_CONFIG.exists() else Path(__file__).with_name("config.yml")
STUB = Path(__file__).with_name("config.pyi")
OVERRIDES: dict[
    str,
    object,
] = {}  # valeurs du fichier donné, qui remplacent celles de CONFIG
USER_CONFIG: Path | None = None  # fichier de config donné avec `--config`
ENTRY = re.compile(r"(\s*)([A-Za-z_]\w*):\s*(.*)$")  # `  nom: valeur  # commentaire`
FREE = "(liste)"  # fin du commentaire d'une liste de longueur libre


@dataclass
class Option:
    """Une valeur de la config : son nom, sa valeur, et si sa liste est libre."""

    name: str
    value: object
    free: bool


def options() -> list[Option]:
    """Retourne les valeurs de `config.yml` dans l'ordre du fichier."""
    return read_options(CONFIG.read_text(encoding="utf-8"), CONFIG.name)


def split_comment(text: str) -> tuple[str, str]:
    """Sépare une valeur écrite de son commentaire : `#` hors des guillemets."""
    quote = ""
    escaped = False
    for i, char in enumerate(text):
        if escaped:
            escaped = False
        elif quote:
            escaped = char == "\\" and quote == '"'
            quote = "" if char == quote else quote
        elif char in "\"'":
            quote = char
        elif char == "#" and (i == 0 or text[i - 1].isspace()):
            return text[:i].strip(), text[i + 1 :].strip()
    return text.strip(), ""


def to_tuple(value: object) -> object:
    """Retourne la valeur lue du YAML, avec ses listes en tuples."""
    if isinstance(value, list):
        return tuple(to_tuple(item) for item in value)
    return value


@cache
def read_options(source: str, filename: str) -> list[Option]:
    """
    Retourne les valeurs du texte de la config, dans l'ordre.

    Une valeur indentée sous une section est nommée `section_nom`, une autre garde son nom.
    Lève ValueError, avec `filename` et la ligne, si le texte est invalide.
    """
    found: list[Option] = []
    section = ""
    for number, line in enumerate(source.splitlines(), 1):
        if not (entry := ENTRY.fullmatch(line)):
            continue
        indent, key = entry.group(1), entry.group(2)
        text, comment = split_comment(entry.group(3))
        if not indent and not text:  # une section : `base:  # Présentoir`
            section = key
            continue
        if indent and not section:
            msg = f"{filename}, ligne {number} : {key} est hors d'une section"
            raise ValueError(msg)
        name = f"{section}_{key}" if indent else key
        try:
            value = to_tuple(yaml.safe_load(text))
        except yaml.YAMLError as error:
            msg = f"{filename}, ligne {number} : valeur de {name} invalide ({error})"
            raise ValueError(msg) from None
        found.append(Option(name, value, comment.endswith(FREE)))
    return found


def kind_of(value: object) -> str:
    """Retourne la sorte d'une valeur : booléen, nombre, texte ou liste."""
    if isinstance(value, bool):
        return "booléen"
    if isinstance(value, int | float):
        return "nombre"
    return "liste" if isinstance(value, tuple) else type(value).__name__


def load_file(path: Path) -> dict[str, object]:
    """
    Retourne les valeurs du fichier de config `path`, au même format que `config.yml`.

    Le fichier ne donne que les valeurs à changer. Lève ValueError si l'une n'existe pas,
    n'est pas du même type que celle de `config.yml`, ou n'a pas la bonne longueur.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        msg = f"fichier de config illisible : {error.strerror} ({path})"
        raise ValueError(msg) from None
    defaults = {option.name: option for option in options()}
    values: dict[str, object] = {}
    for option in read_options(text, path.name):
        if (default := defaults.get(option.name)) is None:
            msg = f"{path.name} : valeur inconnue {option.name!r}"
            raise ValueError(msg)
        if kind_of(option.value) != kind_of(default.value):
            msg = (
                f"{path.name} : {option.name} doit être de type "
                f"{kind_of(default.value)}, pas {kind_of(option.value)}"
            )
            raise ValueError(msg)
        if (
            isinstance(default.value, tuple)
            and isinstance(option.value, tuple)
            and not default.free
            and len(option.value) != len(default.value)
        ):
            msg = f"{path.name} : {option.name} doit avoir {len(default.value)} valeurs"
            raise ValueError(msg)
        values[option.name] = option.value
    return values


def set_overrides(values: dict[str, object]) -> None:
    """
    Retient les valeurs du fichier de config donné, et les met dans la config.

    Une config qui n'est pas encore importée les prend à son import, comme à chaque
    rechargement du viewer. Mais les valeurs qui en sont déduites à l'import, dans les
    autres modules, ne le sont qu'avec une config donnée avant leur import.
    """
    module = sys.modules.get(f"{__package__}.config")
    if module and OVERRIDES:
        # Les valeurs données avant, et qui ne le sont plus, reviennent à celles du fichier
        default, before = module.compute({}), module.compute(OVERRIDES)
        module.__dict__.update({n: v for n, v in default.items() if before[n] != v})
    OVERRIDES.clear()
    OVERRIDES.update(values)
    if module:
        default, after = module.compute({}), module.compute(OVERRIDES)
        module.__dict__.update(
            {n: v for n, v in after.items() if n in OVERRIDES or v != default[n]},
        )


def use_config_file(path: Path | None) -> None:
    """
    Utilise le fichier de config `path` (aucun si `None`), en plus de `config.yml`.

    Lève ValueError, sans rien changer, si le fichier est invalide.
    """
    values = load_file(path) if path else {}
    global USER_CONFIG  # noqa: PLW0603
    USER_CONFIG = path
    set_overrides(values)


def reload_config_file() -> bool:
    """
    Relit le fichier de config donné, qui a pu changer. Retourne s'il est valide.

    S'il ne l'est pas, le message est affiché et les valeurs d'avant sont gardées.
    """
    if USER_CONFIG is None:
        return True
    try:
        set_overrides(load_file(USER_CONFIG))
    except ValueError as error:
        print(f"Config invalide, modèle inchangé : {error}")
        return False
    return True


def type_of(value: object, *, free: bool) -> str:
    """Retourne le type, écrit pour le stub, d'une valeur de la config."""
    if isinstance(value, tuple):
        if free:
            return f"tuple[{type_of(value[0], free=False) if value else 'str'}, ...]"
        return f"tuple[{', '.join(type_of(item, free=False) for item in value)}]"
    return type(value).__name__


def stub_text() -> str:
    """Retourne le texte de `config.pyi`, les types des valeurs de la config."""
    lines = [
        "# Types des valeurs de `config.yml`, générés par `uv run poe stub`",
        "",
    ]
    lines += [f"{o.name}: {type_of(o.value, free=o.free)}" for o in options()]
    return "\n".join([*lines, STUB_DERIVED])


STUB_DERIVED = """
def compute(overrides: dict[str, object]) -> dict[str, object]: ...
"""


if __name__ == "__main__":
    STUB.write_text(stub_text(), encoding="utf-8")
