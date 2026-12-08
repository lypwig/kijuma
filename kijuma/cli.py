"""Ligne de commande `kijuma` : afficher le modèle (`show`) et exporter les patrons."""

import argparse
import socket
import threading
import webbrowser
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path
from typing import Protocol

from .options import CONFIG, use_config_file

VIEWER_HOST = "127.0.0.1"
VIEWER_PORT = 3939  # port par défaut d'OCP Viewer
ANY_HOST = ("0.0.0.0", "::", "")  # noqa: S104 (adresses qui écoutent sur toutes les interfaces)
BROWSER_TIMEOUT = 30  # temps laissé au navigateur pour se connecter, en secondes
BROWSER_POLL = 0.2  # délai entre deux vérifications du navigateur connecté, en secondes
CONFIG_FILE = "kijuma.yml"  # fichier écrit par `kijuma config`, par défaut
MODULE = "kijuma.main"  # module qui construit le modèle et l'envoie au viewer


def port_open(port: int, host: str = VIEWER_HOST) -> bool:
    """Retourne si quelque chose écoute sur ce port (en local pour 0.0.0.0)."""
    try:
        with socket.create_connection(
            (VIEWER_HOST if host in ANY_HOST else host, port),
            0.5,
        ):
            return True
    except OSError:
        return False


class ViewerBrowser(Protocol):
    """Le navigateur connecté au viewer : ce dont `Viewer` a besoin."""

    def close(self) -> None:
        """Ferme la connexion du navigateur."""
        ...


class ViewerState(Protocol):
    """L'état du serveur du viewer : le navigateur connecté, s'il y en a un."""

    @property
    def browser(self) -> ViewerBrowser | None:
        """Le navigateur connecté, ou `None`."""
        ...


class ViewerServer(Protocol):
    """Le serveur du viewer, lancé dans un thread."""

    def serve_forever(self) -> None:
        """Sert jusqu'à `shutdown`."""
        ...

    def shutdown(self) -> None:
        """Arrête le serveur."""
        ...


class Viewer:
    """Un OCP Viewer lancé dans un thread, dont on sait quand un navigateur s'y connecte."""

    def __init__(self, state: ViewerState, server: ViewerServer) -> None:
        """Démarre `server`, dont `state` retient le navigateur connecté."""
        self.state = state
        self.server = server
        self.browser = threading.Event()  # levé à chaque connexion d'un navigateur
        self.stopped = threading.Event()
        threading.Thread(
            target=server.serve_forever,
            name="ocp-viewer",
            daemon=True,
        ).start()
        threading.Thread(target=self.watch_browser, daemon=True).start()

    def watch_browser(self) -> None:
        """Lève `browser` à chaque nouvelle connexion d'un navigateur."""
        known = None
        while not self.stopped.wait(BROWSER_POLL):
            current = self.state.browser
            if current is not None and current is not known:
                self.browser.set()
            known = current

    def terminate(self) -> None:
        """Arrête le viewer."""
        self.stopped.set()
        self.server.shutdown()
        if self.state.browser is not None:
            self.state.browser.close()


def start_viewer(port: int = VIEWER_PORT, host: str = VIEWER_HOST) -> Viewer | None:
    """
    Lance OCP Viewer dans ce processus, ou retourne `None` si un viewer écoute déjà.

    Il écoute sur `host` : `0.0.0.0` l'ouvre à toutes les interfaces, par exemple pour s'y
    connecter depuis l'hôte d'un conteneur. Lève OSError si le port ne peut pas être pris.
    """
    if port_open(port, host):
        return None
    from ocp_viewer.server import create_server  # noqa: PLC0415

    state, server = create_server({"host": host, "port": port})
    return Viewer(state, server)


def show(
    port: int = VIEWER_PORT,
    host: str = VIEWER_HOST,
    *,
    open_browser: bool = False,
) -> None:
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

    viewer = start_viewer(port, host)
    url = f"http://{'localhost' if host in ANY_HOST else host}:{port}/viewer"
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


def build_parser() -> argparse.ArgumentParser:
    """Retourne le parser de la ligne de commande : `show`, `export` et `config`."""
    parser = argparse.ArgumentParser(prog="kijuma", description=__doc__)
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
        "--host",
        default=VIEWER_HOST,
        help=f"adresse d'écoute du viewer (défaut : {VIEWER_HOST}) ; 0.0.0.0 l'ouvre à "
        "toutes les interfaces, pour s'y connecter depuis l'hôte d'un conteneur",
    )
    show_parser.add_argument(
        "--open",
        action="store_true",
        help="ouvrir le viewer dans le navigateur (sinon, s'y connecter soi-même)",
    )
    export_parser = commands.add_parser(
        "export",
        help="exporter les patrons en SVG, et en PDF",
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
    return parser


def command_export(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Exécute `kijuma export` : la config est vérifiée par l'export, avant d'écrire."""
    from .export import export  # noqa: PLC0415

    try:
        export(Path(args.folder))
    except ValueError as error:
        parser.error(f"config : {error}")


def command_config(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Exécute `kijuma config` : écrit le fichier de config par défaut."""
    try:
        write_config(Path(args.file))
    except OSError as error:
        parser.error(f"{error.strerror} : {args.file}")
    print(f"Config écrite dans {args.file}")


def command_show(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Exécute `kijuma show` : vérifie la config comme l'export, puis lance le viewer."""
    from .export import check_config  # noqa: PLC0415

    try:
        check_config()
    except ValueError as error:
        parser.error(f"config : {error}")
    show(args.port, args.host, open_browser=args.open)


def main(argv: Sequence[str] | None = None) -> None:
    """Point d'entrée : `show`, `export [dossier]` ou `config [fichier]`."""
    parser = build_parser()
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
    commands = {"export": command_export, "config": command_config, "show": command_show}
    commands[args.command](parser, args)


if __name__ == "__main__":
    main()
