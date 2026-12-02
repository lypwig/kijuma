"""Surveille les modifications du module Python et met à jour la vue."""

import runpy
import sys
import time
import traceback
from pathlib import Path

PACKAGE = Path(__file__).parent


def run_module(module: str, protected: set[str]) -> None:
    """Exécute le module donné, à neuf : les modules importés depuis sont rechargés."""
    for name in list(sys.modules):
        if name not in protected:
            del sys.modules[name]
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


def watch_module(module: str, root: Path = PACKAGE) -> None:
    """Exécute le module, puis de nouveau dès qu'un fichier Python de `root` change."""
    # Imports lourds ou de développement : faits ici, une seule fois, et pas à l'import
    import build123d  # noqa: F401, PLC0415
    import ocp_viewer  # noqa: F401, PLC0415
    from watchfiles import PythonFilter, watch  # noqa: PLC0415

    protected = set(sys.modules)
    run_module(module, protected)
    for _ in watch(root, watch_filter=PythonFilter()):
        run_module(module, protected)
