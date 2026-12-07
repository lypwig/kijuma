"""Surveille les modifications du module Python et de sa config, et met à jour la vue."""

import runpy
import sys
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path

from . import options

PACKAGE = Path(__file__).parent
REFRESH_STEP = 500  # délai entre deux vérifications de `refresh`, en ms
SETTLE_STEP = 500  # silence attendu après une modification avant de relancer, en ms
SETTLE_MAX = 10_000  # durée maximale d'attente de ce silence, en ms
KEPT = ("cli", "options", "watcher")  # modules du paquet que le rechargement ne touche pas


def protected_modules() -> set[str]:
    """
    Retourne les modules que le rechargement garde : tout sauf le modèle.

    Le modèle est ce qui est dans le paquet, hors `KEPT` : la config, le dessin des pièces,
    l'export. Ils peuvent déjà être importés quand le watcher démarre, par exemple par la
    vérification de la config de `kijuma show` : les garder les ferait ignorer toute
    modification du code ou de la config.
    """
    package = __package__ or ""
    model = {
        name
        for name in sys.modules
        if name.startswith(f"{package}.") and name.removeprefix(f"{package}.") not in KEPT
    }
    return set(sys.modules) - model


def run_module(module: str, protected: set[str]) -> None:
    """Exécute le module donné, à neuf : les modules importés depuis sont rechargés."""
    for name in list(sys.modules):
        if name not in protected:
            del sys.modules[name]
            # Le paquet garde le sous-module en attribut, et `from . import config` le
            # préfère à un nouvel import : sans cela, l'ancienne version resterait en usage
            parent, _, child = name.rpartition(".")
            if parent in sys.modules and hasattr(sys.modules[parent], child):
                delattr(sys.modules[parent], child)
    argv = sys.argv
    sys.argv = [module]
    start = time.perf_counter()
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    except (Exception, SystemExit):  # noqa: BLE001
        traceback.print_exc()
    finally:
        sys.argv = argv
    print(f"-> {time.perf_counter() - start:.2f}s")


def is_source(_change: object, path: str) -> bool:
    """Retourne si le fichier change le modèle : du Python, ou la config YAML."""
    return path.endswith((".py", ".yml")) and "__pycache__" not in path


def config_files() -> tuple[Path, ...]:
    """Retourne les fichiers de config à surveiller : `config.yml` et `--config`."""
    given = (options.USER_CONFIG,) if options.USER_CONFIG else ()
    return options.CONFIG, *given


def is_watched(files: tuple[Path, ...]) -> Callable[[object, str], bool]:
    """Retourne le filtre des changements : les sources, et ces fichiers de tout nom."""
    resolved = {file.resolve() for file in files}
    return lambda change, path: is_source(change, path) or Path(path).resolve() in resolved


def config_stamp(files: tuple[Path, ...]) -> tuple[tuple[int, int, int] | None, ...]:
    """
    Retourne l'état de chaque fichier : inode, date de modification et taille.

    `git apply` et la plupart des éditeurs remplacent un fichier au lieu de l'écrire : le
    suivi par fichier reste sur l'ancien, qui n'existe plus, et ne voit plus rien. Comparer
    cet état à chaque tour de `watch` rattrape ces changements.
    """
    stamps = []
    for file in files:
        try:
            stat = file.stat()
        except OSError:
            stamps.append(None)
        else:
            stamps.append((stat.st_ino, stat.st_mtime_ns, stat.st_size))
    return tuple(stamps)


def watch_module(
    module: str,
    refresh: threading.Event | None = None,
    root: Path = PACKAGE,
) -> None:
    """
    Exécute le module, puis de nouveau dès qu'un fichier de `root` ou de config change.

    Il l'est aussi dès que `refresh` est levé, par exemple quand le navigateur se
    reconnecte : il a alors perdu le modèle.
    """
    # Imports lourds ou de développement : faits ici, une seule fois, et pas à l'import
    import build123d  # noqa: F401, PLC0415
    import ocp_viewer  # noqa: F401, PLC0415
    from watchfiles import watch  # noqa: PLC0415

    files = config_files()
    protected = protected_modules()
    stamp = config_stamp(files)
    run_module(module, protected)
    # Sans modification, `watch` rend la main régulièrement : de quoi voir `refresh`. Les
    # modifications sont regroupées jusqu'à un moment de silence : un `git apply` ou un
    # enregistrement de plusieurs fichiers ne doit pas lancer le modèle à moitié écrit.
    for changes in watch(
        root,
        *files,
        watch_filter=is_watched(files),
        step=SETTLE_STEP,
        debounce=SETTLE_MAX,
        rust_timeout=REFRESH_STEP,
        yield_on_timeout=True,
    ):
        replaced = config_stamp(files) != stamp
        stamp = config_stamp(files)
        if changes or replaced or (refresh and refresh.is_set()):
            if refresh:
                refresh.clear()
            # Le fichier de `--config` a pu changer : ses valeurs sont relues d'abord
            if options.reload_config_file():
                run_module(module, protected)
