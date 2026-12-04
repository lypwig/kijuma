"""Vérifie la ligne de commande `kijuma`."""

import socket
import subprocess
import sys
import threading
from collections.abc import Generator
from contextlib import closing, contextmanager
from importlib.metadata import version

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


def test_export_forwards_its_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    """`kijuma export` passe ses options, telles quelles, à l'export."""
    calls: list[tuple[list[str], str | None]] = []
    monkeypatch.setattr(
        "kijuma.export.main",
        lambda argv, prog=None, **_: calls.append((list(argv), prog)),
    )
    cli.main(["export", "sortie", "--export-sheets", "paper", "--card-participants", "5"])
    assert calls == [
        (
            ["sortie", "--export-sheets", "paper", "--card-participants", "5"],
            "kijuma export",
        ),
    ]


def test_export_help_is_the_one_of_the_export(capsys: pytest.CaptureFixture[str]) -> None:
    """`kijuma export --help` décrit les options de l'export, sous le nom de la commande."""
    with pytest.raises(SystemExit):
        cli.main(["export", "--help"])
    out = capsys.readouterr().out
    assert "usage: kijuma export" in out
    assert "--export-sheets" in out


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


def test_config_options_can_precede_the_command(monkeypatch: pytest.MonkeyPatch) -> None:
    """`kijuma --rivet-diam=5 export --base-size=90` retient les deux, avant et après."""
    seen: dict[str, object] = {}
    monkeypatch.setattr(
        "kijuma.export.main",
        lambda *_, overrides=None, **__: seen.update(overrides or {}),
    )
    cli.main(["--rivet-diam=5", "export", "sortie", "--base-size=90"])
    assert seen == {"rivet_diam": 5, "base_size": 90}


def test_config_options_before_show(monkeypatch: pytest.MonkeyPatch) -> None:
    """`kijuma --rivet-diam=5 show` applique l'option, comme après la commande."""
    monkeypatch.setattr(cli, "show", lambda *_, **__: None)
    cli.main(["--rivet-diam=5", "show", "--base-size=90"])
    assert options.OVERRIDES == {"rivet_diam": 5, "base_size": 90}


def test_config_prints_the_default_config_file(capsys: pytest.CaptureFixture[str]) -> None:
    """`kijuma config` écrit le contenu de `config.yml`, tel quel, pour le rediriger."""
    cli.main(["config"])
    assert capsys.readouterr().out == options.CONFIG.read_text(encoding="utf-8")
