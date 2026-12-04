r"""
Les options de la ligne de commande, générées d'après `config.py` et ses commentaires.

Chaque valeur de la config est une option `--nom-de-la-valeur`, dont le type est celui de
sa valeur par défaut et le texte d'aide son commentaire. Les options données remplacent la
valeur de la config, et les valeurs qui en dépendent sont recalculées : le fichier est
évalué de nouveau, dans l'ordre, avec les valeurs données.

Les tuples s'écrivent en séparant leurs valeurs par des tirets, ou par des x quand ce sont
des nombres : `--animated-votes=5-5-5-5-5`, `--export-paper-sheet-size=700x500`. Un tiret
dans un texte s'écrit `\-`. Un tuple de tuples, de longueur libre, s'écrit comme en Python.
"""

import argparse
import ast
import io
import re
import sys
import tokenize
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

CONFIG = Path(__file__).with_name("config.py")
OVERRIDES: dict[str, object] = {}  # valeurs données en ligne de commande, par nom
NUMBER, TEXT, FLAG = "number", "text", "flag"  # les types simples d'une option
SIMPLE = (NUMBER, TEXT)
HEADER = re.compile(r"#\s*(={3}|-{3})\s*(.*?)\s*(?:={3}|-{3})\s*$")  # `# === Titre ===`
TUPLE_ARGUMENTS = 2  # `tuple[T, ...]` : le type, et les points de suspension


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
    node: ast.expr

    @property
    def flag(self) -> str:
        """Retourne l'option de la ligne de commande : `--nom-de-la-valeur`."""
        return "--" + self.name.replace("_", "-")


def spec_of(value: object) -> Spec:
    """Retourne comment s'écrit `value` : son type, ou la forme de son tuple."""
    if isinstance(value, bool):
        return FLAG
    if isinstance(value, int | float):
        return NUMBER
    if isinstance(value, str):
        return TEXT
    if isinstance(value, tuple):
        return tuple(spec_of(item) for item in value)
    return None


def annotation_spec(annotation: ast.expr) -> Spec:
    """
    Retourne la forme annotée d'une valeur : `tuple[int, ...]` est de longueur libre.

    Un tuple libre de valeurs qui ne sont pas simples ne s'écrit qu'en Python : `None`.
    """
    if not (
        isinstance(annotation, ast.Subscript)
        and isinstance(annotation.value, ast.Name)
        and annotation.value.id == "tuple"
        and isinstance(annotation.slice, ast.Tuple)
        and len(annotation.slice.elts) == TUPLE_ARGUMENTS
        and ast.unparse(annotation.slice.elts[1]) == "..."
    ):
        return None
    kinds = {"int": NUMBER, "float": NUMBER, "str": TEXT}
    item = ast.unparse(annotation.slice.elts[0])
    return Many(kinds[item]) if item in kinds else None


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


def evaluate(overrides: dict[str, object]) -> dict[str, object]:
    """
    Retourne les valeurs de la config, avec `overrides` à la place de celles du fichier.

    Les valeurs qui dépendent d'une autre sont recalculées avec celle qui est donnée.
    """
    values: dict[str, object] = {}
    for option in options():
        if option.name in overrides:
            values[option.name] = overrides[option.name]
        else:
            code = compile(ast.Expression(option.node), str(CONFIG), "eval")
            values[option.name] = eval(code, dict(values))  # noqa: S307
    return values


def options() -> list[Option]:
    """Retourne les valeurs de la config dans l'ordre du fichier, avec leur aide."""
    return read_options(CONFIG.read_text(encoding="utf-8"))


def read_comments(source: str) -> tuple[dict[int, str], dict[int, tuple[str, str]]]:
    """Retourne les commentaires en fin de ligne, et les titres, par numéro de ligne."""
    comments: dict[int, str] = {}
    headers: dict[int, tuple[str, str]] = {}
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        if not token.line.strip().startswith("#"):
            comments[token.start[0]] = token.string.lstrip("# ").strip()
        elif match := HEADER.match(token.string):
            headers[token.start[0]] = match.group(1), match.group(2)
    return comments, headers


@cache
def read_options(source: str) -> list[Option]:
    """Retourne les valeurs du texte de la config, dans l'ordre, avec leur aide."""
    comments, headers = read_comments(source)
    found: list[Option] = []
    values: dict[str, object] = {}
    section = subsection = ""
    marks = sorted(headers)
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name, annotation = node.targets[0].id, None
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name, annotation = node.target.id, node.annotation
        else:
            continue
        if node.value is None:
            continue

        # Les titres `=== Section ===` et `--- Sous-section ---` qui précèdent la valeur
        while marks and marks[0] < node.lineno:
            kind, title = headers[marks.pop(0)]
            section, subsection = (title, "") if kind == "===" else (section, title)
        group = f"{section} — {subsection}" if subsection else section
        code = compile(ast.Expression(node.value), str(CONFIG), "eval")
        values[name] = eval(code, dict(values))  # noqa: S307
        spec = spec_of(values[name]) if annotation is None else annotation_spec(annotation)
        lines = range(node.lineno, (node.end_lineno or node.lineno) + 1)
        comment = next((comments[line] for line in lines if line in comments), "")
        found.append(Option(name, values[name], spec, comment, group, node.value))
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


def overrides_of(args: argparse.Namespace) -> dict[str, object]:
    """Retourne les valeurs de la config données dans la ligne de commande analysée."""
    return {
        option.name: getattr(args, option.name)
        for option in options()
        if hasattr(args, option.name)
    }


def apply_overrides(namespace: dict[str, object]) -> None:
    """Met dans `namespace`, la config, les valeurs données, et celles qui en dépendent."""
    if not OVERRIDES:
        return
    default = evaluate({})
    namespace.update(
        {
            name: value
            for name, value in evaluate(OVERRIDES).items()
            if name in OVERRIDES or value != default[name]
        },
    )


def set_overrides(values: dict[str, object]) -> None:
    """
    Retient les valeurs données dans la ligne de commande, et les met dans la config.

    La config qui n'est pas encore importée les prend à son import, comme à chaque
    rechargement du viewer. Mais les valeurs qui en sont déduites à l'import, dans les
    autres modules, ne le sont qu'avec une config donnée avant leur import.
    """
    module = sys.modules.get(f"{__package__}.config")
    if module and OVERRIDES:
        # Les valeurs données avant, et qui ne le sont plus, reviennent à celles du fichier
        default, before = evaluate({}), evaluate(OVERRIDES)
        module.__dict__.update({n: v for n, v in default.items() if before[n] != v})
    OVERRIDES.clear()
    OVERRIDES.update(values)
    if module:
        apply_overrides(vars(module))
