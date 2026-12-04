"""Vérifie la ligne de commande `kijuma`."""

import socket
import subprocess
import sys
import threading
from collections.abc import Generator
from contextlib import closing, contextmanager
from importlib.metadata import version
from pathlib import Path

import pytest

from kijuma import cli, options


@contextmanager
def listening() -> Generator[int]:
    """Ouvre un port local, et retourne son numéro."""
    with closing(socket.socket()) as server:
        server.bind((cli.VIEWER_HOST, 0))
        server.listen()
        yield server.getsockname()[1]


def free_port() -> int:
    """Retourne un port local où rien n'écoute."""
    with closing(socket.socket()) as server:
        server.bind((cli.VIEWER_HOST, 0))
        return server.getsockname()[1]


def test_port_open_tells_if_something_listens() -> None:
    """Un port ouvert est détecté, un port libre aussi."""
    with listening() as port:
        assert cli.port_open(port)
    assert not cli.port_open(free_port())


def test_start_viewer_reuses_a_running_viewer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Si quelque chose écoute déjà sur le port, aucun viewer n'est lancé."""

    def fail(*_: object, **__: object) -> None:
        pytest.fail("un viewer a été lancé")

    monkeypatch.setattr(subprocess, "Popen", fail)
    with listening() as port:
        assert cli.start_viewer(port) is None


def test_start_viewer_fails_when_the_viewer_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un viewer qui s'arrête au démarrage est signalé."""
    monkeypatch.setattr(cli, "VIEWER_TIMEOUT", 5)
    real_popen = subprocess.Popen
    monkeypatch.setattr(
        subprocess,
        "Popen",
        lambda *_, **__: real_popen(["python", "-c", "raise SystemExit(3)"]),
    )
    with pytest.raises(RuntimeError, match="arrêté"):
        cli.start_viewer(free_port())


def test_start_viewer_fails_on_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un viewer qui n'écoute jamais est arrêté, avec une erreur."""
    monkeypatch.setattr(cli, "VIEWER_TIMEOUT", 0.5)
    real_popen = subprocess.Popen
    started: list[subprocess.Popen[bytes]] = []

    def sleeping(*_: object, **__: object) -> subprocess.Popen[bytes]:
        process = real_popen(["python", "-c", "import time; time.sleep(30)"])
        started.append(process)
        return process

    monkeypatch.setattr(subprocess, "Popen", sleeping)
    with pytest.raises(TimeoutError):
        cli.start_viewer(free_port())
    assert started[0].wait(timeout=5) is not None


def test_export_forwards_its_folder_and_the_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`kijuma export` passe son dossier à l'export, avec les options données avant."""
    calls: list[tuple[list[str], str | None, dict[str, object] | None]] = []
    monkeypatch.setattr(
        "kijuma.export.main",
        lambda argv, prog=None, overrides=None: calls.append((list(argv), prog, overrides)),
    )
    cli.main(["--export-sheets=paper", "--card-participants=5", "export", "sortie"])
    assert calls == [
        (
            ["sortie"],
            "kijuma export",
            {"export_sheets": ("paper",), "card_participants": (5,)},
        ),
    ]
    calls.clear()
    cli.main(["export"])
    assert calls[0][0] == ["export"]


def test_commands_have_no_config_options(capsys: pytest.CaptureFixture[str]) -> None:
    """Les options de la config ne vont qu'avant la commande, pas après."""
    for command in ("show", "export"):
        with pytest.raises(SystemExit):
            cli.main([command, "--base-size=90"])
        assert "unrecognized arguments: --base-size=90" in capsys.readouterr().err


def test_top_level_help_lists_the_config_options(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`kijuma --help` liste les options de la config."""
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "--export-sheets" in capsys.readouterr().out


class FakeViewer:
    """Un viewer dont le navigateur est déjà connecté."""

    def __init__(self, events: list[str]) -> None:
        """Garde la liste où noter ce qui arrive au viewer."""
        self.events = events
        self.browser = threading.Event()
        self.browser.set()

    def terminate(self) -> None:
        """Note que le viewer est arrêté."""
        self.events.append("terminate")


def test_show_waits_for_the_browser_before_the_first_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`kijuma show` lance le viewer et le navigateur, puis le module, sans enregistrer."""
    events: list[str] = []
    viewer = FakeViewer(events)

    def watch(module: str, refresh: threading.Event | None) -> None:
        # Le navigateur est connecté, et la connexion déjà prise en compte
        assert refresh is viewer.browser
        assert not viewer.browser.is_set()
        events.append(module)

    def start(port: int) -> FakeViewer:
        events.append(f"viewer {port}")
        return viewer

    monkeypatch.setattr(cli, "start_viewer", start)
    monkeypatch.setattr(cli.webbrowser, "open", events.append)
    monkeypatch.setattr("kijuma.watcher.watch_module", watch)
    cli.main(["show", "--port", "4000", "--open"])
    assert events == [
        "viewer 4000",
        "http://127.0.0.1:4000/viewer",
        cli.MODULE,
        "terminate",
    ]


def test_show_does_not_open_the_browser_without_the_open_option(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans `--open`, le viewer est lancé et attendu, mais le navigateur reste fermé."""
    events: list[str] = []
    monkeypatch.setattr(cli, "start_viewer", lambda _: FakeViewer(events))
    monkeypatch.setattr(cli.webbrowser, "open", events.append)
    monkeypatch.setattr("kijuma.watcher.watch_module", lambda *_: events.append("watch"))
    cli.main(["show"])
    assert events == ["watch", "terminate"]


def test_show_reuses_a_running_viewer_without_waiting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un viewer déjà lancé n'est ni rouvert ni arrêté, et son navigateur est déjà là."""
    events: list[str] = []
    monkeypatch.setattr(cli, "start_viewer", lambda _: None)
    monkeypatch.setattr(cli.webbrowser, "open", events.append)
    monkeypatch.setattr(
        "kijuma.watcher.watch_module",
        lambda module, refresh: events.append(f"{module} {refresh}"),
    )
    cli.main(["show"])
    assert events == [f"{cli.MODULE} None"]


def test_show_stops_the_viewer_on_ctrl_c(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un Ctrl+C pendant la surveillance arrête le viewer proprement."""
    events: list[str] = []

    def interrupt(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "start_viewer", lambda _: FakeViewer(events))
    monkeypatch.setattr(cli.webbrowser, "open", lambda _: True)
    monkeypatch.setattr("kijuma.watcher.watch_module", interrupt)
    cli.main(["show"])
    assert events == ["terminate"]


def test_viewer_relays_its_output_and_notes_the_browser(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """La sortie du viewer est reprise, et la connexion d'un navigateur est signalée."""
    script = f"print('bonjour'); print({cli.BROWSER_REGISTERED!r})"
    process = subprocess.Popen(  # noqa: S603
        [sys.executable, "-c", script],
        stdout=subprocess.PIPE,
        text=True,
    )
    viewer = cli.Viewer(process)
    assert viewer.browser.wait(timeout=10)
    assert "bonjour" in capsys.readouterr().out


def test_show_rejects_unknown_arguments() -> None:
    """Des arguments en trop pour `show` sont refusés."""
    with pytest.raises(SystemExit):
        cli.main(["show", "--inconnu"])


def test_version_option_prints_the_package_version(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`kijuma --version` affiche la version du paquet, puis s'arrête sans erreur."""
    with pytest.raises(SystemExit) as stop:
        cli.main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"kijuma {version('kijuma')}"


def test_config_options_before_show(monkeypatch: pytest.MonkeyPatch) -> None:
    """`kijuma --rivet-diam=5 show` applique l'option."""
    monkeypatch.setattr(cli, "show", lambda *_, **__: None)
    cli.main(["--rivet-diam=5", "show"])
    assert options.OVERRIDES == {"rivet_diam": 5}


def test_config_prints_the_default_config_file(capsys: pytest.CaptureFixture[str]) -> None:
    """`kijuma config` écrit le contenu de `config.yml`, tel quel, pour le rediriger."""
    cli.main(["config"])
    assert capsys.readouterr().out == options.CONFIG.read_text(encoding="utf-8")


def test_config_file_gives_values_and_the_options_win(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`--config` donne les valeurs à changer, que les options de la ligne remplacent."""
    monkeypatch.setattr(cli, "show", lambda *_, **__: None)
    file = tmp_path / "kijuma.yml"
    file.write_text("rivet:\n  diam: 7\n  head: [9, 2]\nbase:\n  size: 150\n")
    cli.main(["--config", str(file), "--rivet-diam=5", "show"])
    assert options.OVERRIDES == {"rivet_diam": 5, "rivet_head": (9, 2), "base_size": 150}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("rivet:\n  inconnue: 1\n", "valeur inconnue 'rivet_inconnue'"),
        ("rivet:\n  diam: grand\n", "rivet_diam doit être de type nombre"),
        ("rivet:\n  head: [1, 2, 3]\n", "rivet_head doit avoir 2 valeurs"),
        ("rivet:\n  diam: [1\n", "ligne 2"),
    ],
)
def test_config_file_is_checked(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    text: str,
    message: str,
) -> None:
    """Un fichier de config invalide fait échouer la commande, avec un message."""
    file = tmp_path / "kijuma.yml"
    file.write_text(text)
    with pytest.raises(SystemExit):
        cli.main(["--config", str(file), "show"])
    assert message in capsys.readouterr().err


def test_missing_config_file_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Un fichier de config absent fait échouer la commande."""
    with pytest.raises(SystemExit):
        cli.main(["--config", str(tmp_path / "absent.yml"), "show"])
    assert "illisible" in capsys.readouterr().err


def test_config_file_can_be_the_printed_default(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """La sortie de `kijuma config`, enregistrée, est un fichier de config valide."""
    monkeypatch.setattr(cli, "show", lambda *_, **__: None)
    file = tmp_path / "kijuma.yml"
    file.write_text(options.CONFIG.read_text(encoding="utf-8"))
    cli.main(["--config", str(file), "show"])
    assert {o.name: o.default for o in options.options()} == options.OVERRIDES
