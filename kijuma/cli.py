"""Ligne de commande `kijuma` : afficher le modèle (`show`) et exporter les patrons."""

import argparse
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path

from .options import CONFIG, use_config_file

VIEWER_HOST = "127.0.0.1"
VIEWER_PORT = 3939  # port par défaut d'OCP Viewer
VIEWER_TIMEOUT = 20  # temps laissé au viewer pour démarrer, en secondes
BROWSER_TIMEOUT = 30  # temps laissé au navigateur pour se connecter, en secondes
BROWSER_REGISTERED = "Browser as viewer client registered"  # ce que dit le viewer
CONFIG_FILE = "kijuma.yml"  # fichier écrit par `kijuma config`, par défaut
MODULE = "kijuma.main"  # module qui construit le modèle et l'envoie au viewer


def port_open(port: int, host: str = VIEWER_HOST) -> bool:
    """Retourne si quelque chose écoute sur ce port."""
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


class Viewer:
    """Un OCP Viewer lancé par `kijuma`, dont on sait quand un navigateur s'y connecte."""

    def __init__(self, process: subprocess.Popen[str]) -> None:
        """Suit le `process` du viewer, dont la sortie est reprise en tâche de fond."""
        self.process = process
        self.browser = threading.Event()  # levé à chaque connexion d'un navigateur
        threading.Thread(target=self.relay, daemon=True).start()

    def relay(self) -> None:
        """Affiche la sortie du viewer, et note les connexions du navigateur."""
        for line in self.process.stdout or ():
            print(line, end="")
            if BROWSER_REGISTERED in line:
                self.browser.set()

    def terminate(self) -> None:
        """Arrête le viewer."""
        self.process.terminate()


def start_viewer(port: int = VIEWER_PORT) -> Viewer | None:
    """
    Lance OCP Viewer et attend qu'il écoute, ou retourne `None` s'il tourne déjà.

    Lève TimeoutError si le viewer ne répond pas à temps, et RuntimeError s'il s'arrête.
    """
    if port_open(port):
        return None
    command = [sys.executable, "-m", "ocp_viewer", "--port", str(port)]
    process = subprocess.Popen(  # noqa: S603
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},  # pour voir la sortie au fil de l'eau
    )
    viewer = Viewer(process)
    deadline = time.monotonic() + VIEWER_TIMEOUT
    while not port_open(port):
        if process.poll() is not None:
            msg = f"le viewer s'est arrêté (code {process.returncode})"
            raise RuntimeError(msg)
        if time.monotonic() > deadline:
            viewer.terminate()
            msg = f"le viewer n'écoute pas sur le port {port}"
            raise TimeoutError(msg)
        time.sleep(0.2)
    return viewer


def show(port: int = VIEWER_PORT, *, open_browser: bool = False) -> None:
    """
    Lance le viewer, puis met à jour la vue à chaque modification du code.

    Le navigateur n'est ouvert que si `open_browser` est vrai, sinon c'est à l'utilisateur
    de se connecter à l'adresse affichée.
    """
    try:
        import ocp_viewer  # noqa: PLC0415
        import watchfiles  # noqa: F401, PLC0415
    except ImportError:
        msg = "`kijuma show` demande le groupe de dépendances de développement (`uv sync`)"
        raise SystemExit(msg) from None
    from .watcher import watch_module  # noqa: PLC0415

    viewer = start_viewer(port)
    url = f"http://{VIEWER_HOST}:{port}/viewer"
    print(f"Viewer sur {url}")
    ocp_viewer.set_port(port)
    try:
        if viewer:
            # Le modèle n'est envoyé qu'une fois un navigateur connecté : sinon il serait
            # perdu, et il faudrait enregistrer un fichier pour le voir
            if open_browser:
                webbrowser.open(url)
            print("En attente du navigateur...")
            viewer.browser.wait(BROWSER_TIMEOUT)
            viewer.browser.clear()
        watch_module(MODULE, viewer.browser if viewer else None)
    except KeyboardInterrupt:
        pass
    finally:
        if viewer:
            viewer.terminate()


def write_config(path: Path) -> None:
    """Écrit une copie de `config.yml` dans `path`. Lève FileExistsError s'il existe."""
    with path.open("x", encoding="utf-8") as file:
        file.write(CONFIG.read_text(encoding="utf-8"))


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée : `show`, `export [dossier]` ou `config [fichier]`."""
    parser = argparse.ArgumentParser(
        prog="kijuma",
        description="Commande permettant la réalisation d'un kit en carton pour"
        "effectuer des scrutins au jugement majoritaire (https://github.com/lypwig/kijuma).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('kijuma')}",
    )
    parser.add_argument(
        "--config",
        type=Path,
        metavar="FICHIER",
        help=f"fichier de config, au format de `kijuma config`, avec les seules valeurs à "
        f"changer (défaut : ./{CONFIG_FILE} s'il existe)",
    )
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
    show_parser.add_argument(
        "--open",
        action="store_true",
        help="ouvrir le viewer dans le navigateur (sinon, s'y connecter soi-même)",
    )
    export_parser = commands.add_parser(
        "export",
        help="exporter les patrons en SVG et la prévisualisation en PDF",
    )
    export_parser.add_argument(
        "folder",
        nargs="?",
        default="export",
        help="dossier de sortie (défaut : export)",
    )
    config_parser = commands.add_parser(
        "config",
        help="écrire le fichier de config par défaut, à modifier puis à utiliser avec "
        "--config (erreur si le fichier existe)",
    )
    config_parser.add_argument(
        "file",
        nargs="?",
        default=CONFIG_FILE,
        help=f"fichier à écrire (défaut : {CONFIG_FILE})",
    )

    # Le fichier de config est retenu avant d'importer le modèle, qui en déduit des
    # constantes à son import
    args = parser.parse_args(argv)
    config = args.config
    if config is None and args.command != "config" and Path(CONFIG_FILE).is_file():
        config = Path(CONFIG_FILE)  # sans `--config`, le fichier du dossier courant
    try:
        use_config_file(config)
    except ValueError as error:
        parser.error(str(error))
    if args.command == "export":
        from .export import check_config, export  # noqa: PLC0415

        try:
            check_config()
        except ValueError as error:
            parser.error(f"config : {error}")
        export(Path(args.folder))
        return
    if args.command == "config":
        try:
            write_config(Path(args.file))
        except OSError as error:
            parser.error(f"{error.strerror} : {args.file}")
        print(f"Config écrite dans {args.file}")
        return
    show(args.port, open_browser=args.open)


if __name__ == "__main__":
    main()
