r"""
Les options de la ligne de commande, générées d'après `config.yml` et ses commentaires.

Chaque valeur de la config est une option `--nom-de-la-valeur`, dont le type est celui de
sa valeur par défaut et le texte d'aide son commentaire. Les options données remplacent la
valeur de la config.

Les listes s'écrivent en séparant leurs valeurs par des tirets, ou par des x quand ce sont
des nombres : `--animated-votes=5-5-5-5-5`, `--export-paper-sheet-size=700x500`. Un tiret
dans un texte s'écrit `\-`. Une valeur qui n'est pas une liste simple s'écrit comme en
Python.
"""

import argparse
import ast
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml

ROOT_CONFIG = Path(__file__).parent.parent / "config.yml"  # à la racine du dépôt
# Installé, le fichier est dans le paquet (voir `force-include` dans pyproject.toml)
CONFIG = ROOT_CONFIG if ROOT_CONFIG.exists() else Path(__file__).with_name("config.yml")
STUB = Path(__file__).with_name("config.pyi")
OVERRIDES: dict[str, object] = {}  # valeurs données en ligne de commande, par nom
NUMBER, TEXT, FLAG = "number", "text", "flag"  # les types simples d'une option
SIMPLE = (NUMBER, TEXT)
HEADER = re.compile(r"#\s*(={3}|-{3})\s*(.*?)\s*(?:={3}|-{3})\s*$")  # `# === Titre ===`
ENTRY = re.compile(r"(\s*)([A-Za-z_]\w*):\s*(.*)$")  # `  nom: valeur  # aide`
FREE = "(liste)"  # fin du commentaire d'une liste de longueur libre


@dataclass
class Many:
    """Un tuple de longueur libre, dont toutes les valeurs sont du type `item`."""

    item: "Spec"


# Comment s'écrit une valeur : son type simple, la forme de son tuple ou `Many`. `None` pour
# une valeur qui ne s'écrit qu'en Python
Spec = str | tuple["Spec", ...] | Many | None


@dataclass
class Option:
    """Une valeur de la config, et ce qu'il faut pour en faire une option."""

    name: str
    default: object
    spec: Spec
    help: str
    group: str

    @property
    def flag(self) -> str:
        """Retourne l'option de la ligne de commande : `--nom-de-la-valeur`."""
        return "--" + self.name.replace("_", "-")


def spec_of(value: object, *, free: bool = False) -> Spec:
    """
    Retourne comment s'écrit `value` : son type, ou la forme de son tuple.

    Un tuple `free` est de longueur libre, et ses valeurs sont toutes du type de la 1ère.
    """
    if isinstance(value, bool):
        return FLAG
    if isinstance(value, int | float):
        return NUMBER
    if isinstance(value, str):
        return TEXT
    if isinstance(value, tuple):
        if not free:
            return tuple(spec_of(item) for item in value)
        item = spec_of(value[0]) if value else TEXT
        return Many(item) if item in SIMPLE else None
    return None


def flat_kinds(spec: Spec) -> list[str] | Many | None:
    """
    Retourne les types simples, à plat, d'un tuple de forme fixe, ou son `Many`.

    Retourne `None` si la valeur ne s'écrit pas avec des séparateurs, comme un tuple de
    tuples de longueur libre.
    """
    if isinstance(spec, Many):
        return spec if spec.item in SIMPLE else None
    if not isinstance(spec, tuple):
        return None
    kinds: list[str] = []
    for item in spec:
        if isinstance(item, str) and item in SIMPLE:
            kinds.append(item)
        elif isinstance(inner := flat_kinds(item), list):
            kinds += inner
        else:
            return None
    return kinds


def options() -> list[Option]:
    """Retourne les valeurs de la config dans l'ordre du fichier, avec leur aide."""
    return read_options(CONFIG.read_text(encoding="utf-8"))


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
def read_options(source: str, filename: str = CONFIG.name) -> list[Option]:
    """
    Retourne les valeurs du texte de la config, dans l'ordre, avec leur aide.

    Une valeur indentée sous une section est nommée `section_nom`, une autre garde son nom.
    Le commentaire d'une section est le titre de son groupe, et un titre `# --- X ---` en
    ouvre un sous-groupe.
    """
    found: list[Option] = []
    section = title = subsection = ""
    for number, line in enumerate(source.splitlines(), 1):
        if header := HEADER.match(line.strip()):
            subsection = header.group(2)
            continue
        if not (entry := ENTRY.match(line)):
            continue
        indent, key = entry.group(1), entry.group(2)
        text, comment = split_comment(entry.group(3))
        if not indent and not text:  # une section : `base:  # Présentoir`
            section, title, subsection = key, comment, ""
            continue
        if indent and not section:
            msg = f"{filename}, ligne {number} : {key} est hors d'une section"
            raise ValueError(msg)
        name = f"{section}_{key}" if indent else key
        group = f"{title} — {subsection}" if title and subsection else title or subsection
        try:
            value = to_tuple(yaml.safe_load(text))
        except yaml.YAMLError as error:
            msg = f"{filename}, ligne {number} : valeur de {name} invalide ({error})"
            raise ValueError(msg) from None
        spec = spec_of(value, free=comment.endswith(FREE))
        found.append(Option(name, value, spec, comment, group if indent else ""))
    return found


def split(text: str, *, numbers: bool) -> list[str]:
    """Sépare un tuple écrit : par des tirets, ou par des x aussi si ce sont des nombres."""
    separator = r"(?<!\\)[-x]" if numbers else r"(?<!\\)-"
    return [part.replace("\\-", "-") for part in re.split(separator, text)]


def parse_scalar(text: str, kind: str) -> int | float | str:
    """Retourne un nombre ou un texte : un nombre entier reste entier."""
    if kind == TEXT:
        return text
    try:
        number = float(text)
    except ValueError:
        msg = f"nombre invalide : {text!r}"
        raise ValueError(msg) from None
    return int(number) if number.is_integer() and "." not in text else number


def rebuild(spec: Spec, tokens: list[int | float | str]) -> object:
    """Remet à plat les valeurs `tokens` dans la forme du tuple `spec`."""
    if not isinstance(spec, tuple):
        return tokens.pop(0)
    return tuple(rebuild(item, tokens) for item in spec)


def parse(text: str, spec: Spec) -> object:
    """
    Retourne la valeur écrite dans `text`, de la forme `spec`. Lève ValueError si invalide.

    Un texte qui commence par une parenthèse ou un crochet est lu comme en Python.
    """
    if spec in SIMPLE:
        return parse_scalar(text, str(spec))
    if text.lstrip().startswith(("(", "[")) or spec is None:
        value = ast.literal_eval(text)
        return tuple(value) if isinstance(value, list) else value
    kinds = flat_kinds(spec)
    if kinds is None:
        msg = "écrire la valeur comme en Python, entre parenthèses"
        raise ValueError(msg)
    if isinstance(kinds, Many):
        parts = split(text, numbers=kinds.item == NUMBER) if text else []
        return tuple(parse_scalar(part, str(kinds.item)) for part in parts)
    parts = split(text, numbers=all(kind == NUMBER for kind in kinds))
    if len(parts) != len(kinds):
        msg = f"{len(kinds)} valeurs attendues, séparées par des tirets : {text!r}"
        raise ValueError(msg)
    return rebuild(spec, [parse_scalar(p, k) for p, k in zip(parts, kinds, strict=True)])


def number_text(number: float) -> str:
    """Retourne un nombre écrit sans zéros inutiles : 210, 0.001, 52.5."""
    return str(int(number)) if float(number).is_integer() else repr(float(number))


def separator_of(spec: Spec, name: str) -> str:
    """Retourne le séparateur affiché : `x` pour les tailles en nombres, sinon `-`."""
    kinds = flat_kinds(spec)
    items = [kinds.item] if isinstance(kinds, Many) else kinds or []
    numbers = bool(items) and all(kind == NUMBER for kind in items)
    return "x" if numbers and name.endswith("size") else "-"


def to_text(value: object, spec: Spec, name: str) -> str:
    """Retourne `value` écrite comme dans la ligne de commande : l'inverse de `parse`."""
    if not isinstance(value, tuple):
        return number_text(value) if isinstance(value, int | float) else str(value)
    if flat_kinds(spec) is None:
        return repr(value)
    flat: list[object] = list(value)
    while any(isinstance(item, tuple) for item in flat):
        flat = [x for item in flat for x in (item if isinstance(item, tuple) else (item,))]
    return separator_of(spec, name).join(
        number_text(item)
        if isinstance(item, int | float)
        else str(item).replace("-", "\\-")
        for item in flat
    )


def metavar(spec: Spec, name: str) -> str:
    """Retourne comment l'aide nomme la valeur : `N`, `TEXTE`, `NxN`, `N-N-...`."""
    names = {NUMBER: "N", TEXT: "TEXTE"}
    if spec in SIMPLE:
        return names[str(spec)]
    kinds = flat_kinds(spec)
    if kinds is None:
        return "PYTHON"
    separator = separator_of(spec, name)
    if isinstance(kinds, Many):
        item = names[str(kinds.item)]
        return f"{item}{separator}{item}{separator}..."
    return separator.join(names[kind] for kind in kinds)


def converter(option: Option) -> Callable[[str], object]:
    """Retourne la fonction qui lit l'option, et refuse proprement une valeur invalide."""

    def convert(text: str) -> object:
        try:
            return parse(text, option.spec)
        except (ValueError, SyntaxError) as error:
            raise argparse.ArgumentTypeError(str(error)) from None

    convert.__name__ = option.name
    return convert


def add_config_arguments(parser: argparse.ArgumentParser) -> None:
    """
    Ajoute à `parser` une option par valeur de la config, groupées comme dans le fichier.

    Une option absente de la ligne de commande n'est pas dans le résultat : la valeur de la
    config reste alors celle du fichier.
    """
    groups: dict[str, argparse._ArgumentGroup] = {}
    for option in options():
        if option.group not in groups:
            groups[option.group] = parser.add_argument_group(option.group or None)
        default = to_text(option.default, option.spec, option.name)
        text = f"{option.help} (défaut : {default or 'vide'})".replace("%", "%%")
        if option.spec == FLAG:
            groups[option.group].add_argument(
                option.flag,
                dest=option.name,
                action=argparse.BooleanOptionalAction,
                default=argparse.SUPPRESS,
                help=text,
            )
        else:
            groups[option.group].add_argument(
                option.flag,
                dest=option.name,
                type=converter(option),
                metavar=metavar(option.spec, option.name),
                default=argparse.SUPPRESS,
                help=text,
            )


def config_parser(
    prog: str | None,
    description: str | None = None,
    *,
    folder: bool = False,
) -> argparse.ArgumentParser:
    """Retourne un analyseur des options de la config, et du dossier si `folder`."""
    parser = argparse.ArgumentParser(prog=prog, description=description)
    if folder:
        parser.add_argument(
            "folder",
            nargs="?",
            default="export",
            type=Path,
            help="dossier de sortie",
        )
    add_config_arguments(parser)
    return parser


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
        if kind_of(option.default) != kind_of(default.default):
            msg = (
                f"{path.name} : {option.name} doit être de type "
                f"{kind_of(default.default)}, pas {kind_of(option.default)}"
            )
            raise ValueError(msg)
        if (
            isinstance(default.spec, tuple)
            and isinstance(option.default, tuple)
            and len(option.default) != len(default.spec)
        ):
            msg = f"{path.name} : {option.name} doit avoir {len(default.spec)} valeurs"
            raise ValueError(msg)
        values[option.name] = option.default
    return values


def overrides_of(args: argparse.Namespace) -> dict[str, object]:
    """Retourne les valeurs de la config données dans la ligne de commande analysée."""
    return {
        option.name: getattr(args, option.name)
        for option in options()
        if hasattr(args, option.name)
    }


def set_overrides(values: dict[str, object]) -> None:
    """
    Retient les valeurs données dans la ligne de commande, et les met dans la config.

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
    for option in options():
        free = isinstance(option.spec, Many)
        lines.append(f"{option.name}: {type_of(option.default, free=free)}")
    return "\n".join([*lines, STUB_DERIVED])


STUB_DERIVED = """
def compute(overrides: dict[str, object]) -> dict[str, object]: ...
"""


if __name__ == "__main__":
    STUB.write_text(stub_text(), encoding="utf-8")
