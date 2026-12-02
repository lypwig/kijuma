"""Ligne de commande `kijuma` : afficher le modèle (`show`) et exporter les patrons."""

import argparse
import socket
import subprocess
import sys
import time
from collections.abc import Sequence

VIEWER_HOST = "127.0.0.1"
VIEWER_PORT = 3939  # port par défaut d'OCP Viewer
VIEWER_TIMEOUT = 20  # temps laissé au viewer pour démarrer, en secondes
MODULE = "kijuma.main"  # module qui construit le modèle et l'envoie au viewer


def port_open(port: int, host: str = VIEWER_HOST) -> bool:
    """Retourne si quelque chose écoute sur ce port."""
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def start_viewer(port: int = VIEWER_PORT) -> subprocess.Popen[bytes] | None:
    """
    Lance OCP Viewer et attend qu'il écoute, ou retourne `None` s'il tourne déjà.

    Lève TimeoutError si le viewer ne répond pas à temps, et RuntimeError s'il s'arrête.
    """
    if port_open(port):
        return None
    command = [sys.executable, "-m", "ocp_viewer", "--port", str(port)]
    viewer = subprocess.Popen(command)  # noqa: S603
    deadline = time.monotonic() + VIEWER_TIMEOUT
    while not port_open(port):
        if viewer.poll() is not None:
            msg = f"le viewer s'est arrêté (code {viewer.returncode})"
            raise RuntimeError(msg)
        if time.monotonic() > deadline:
            viewer.terminate()
            msg = f"le viewer n'écoute pas sur le port {port}"
            raise TimeoutError(msg)
        time.sleep(0.2)
    return viewer


def show(port: int = VIEWER_PORT) -> None:
    """Lance le viewer, puis met à jour la vue à chaque modification du code."""
    try:
        import ocp_viewer  # noqa: PLC0415
        import watchfiles  # noqa: F401, PLC0415
    except ImportError:
        msg = "`kijuma show` demande le groupe de dépendances de développement (`uv sync`)"
        raise SystemExit(msg) from None
    from .watcher import watch_module  # noqa: PLC0415

    viewer = start_viewer(port)
    print(f"Viewer sur http://{VIEWER_HOST}:{port}/viewer")
    ocp_viewer.set_port(port)
    try:
        watch_module(MODULE)
    except KeyboardInterrupt:
        pass
    finally:
        if viewer:
            viewer.terminate()


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée : `kijuma show` ou `kijuma export [options]`."""
    parser = argparse.ArgumentParser(prog="kijuma", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    show_parser = commands.add_parser(
        "show",
        help="lancer le viewer 3D et le mettre à jour à chaque modification du code",
    )
    show_parser.add_argument(
        "--port",
        type=int,
        default=VIEWER_PORT,
        help=f"port du viewer (défaut : {VIEWER_PORT})",
    )
    commands.add_parser(
        "export",
        help="exporter les patrons en SVG, et en PDF (voir `kijuma export --help`)",
        add_help=False,
    )

    # Les options de `export` sont celles de `kijuma.export`, qui les décrit lui-même
    args, rest = parser.parse_known_args(argv)
    if args.command == "export":
        from .export import main as export_main  # noqa: PLC0415

        export_main(rest, prog="kijuma export")
        return
    if rest:
        parser.error(f"arguments inconnus : {' '.join(rest)}")
    show(args.port)


if __name__ == "__main__":
    main()
