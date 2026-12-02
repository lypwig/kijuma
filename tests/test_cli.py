"""Vérifie la ligne de commande `kijuma`."""

import socket
import subprocess
from collections.abc import Generator
from contextlib import closing, contextmanager

import pytest

from kijuma import cli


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
        lambda argv, prog=None: calls.append((list(argv), prog)),
    )
    cli.main(["export", "sortie", "--pdf", "--cards", "5"])
    assert calls == [(["sortie", "--pdf", "--cards", "5"], "kijuma export")]


def test_export_help_is_the_one_of_the_export(capsys: pytest.CaptureFixture[str]) -> None:
    """`kijuma export --help` décrit les options de l'export, sous le nom de la commande."""
    with pytest.raises(SystemExit):
        cli.main(["export", "--help"])
    out = capsys.readouterr().out
    assert "usage: kijuma export" in out
    assert "--pdf" in out


def test_show_starts_the_viewer_then_the_watcher(monkeypatch: pytest.MonkeyPatch) -> None:
    """`kijuma show` lance le viewer, surveille le module, puis arrête le viewer."""
    events: list[str] = []

    class Viewer:
        def terminate(self) -> None:
            events.append("terminate")

    monkeypatch.setattr(
        cli,
        "start_viewer",
        lambda port: events.append(f"viewer {port}") or Viewer(),
    )
    monkeypatch.setattr("kijuma.watcher.watch_module", events.append)
    cli.main(["show", "--port", "4000"])
    assert events == ["viewer 4000", cli.MODULE, "terminate"]


def test_show_stops_the_viewer_on_ctrl_c(monkeypatch: pytest.MonkeyPatch) -> None:
    """Un Ctrl+C pendant la surveillance arrête le viewer proprement."""
    stopped: list[bool] = []

    class Viewer:
        def terminate(self) -> None:
            stopped.append(True)

    def interrupt(_: str) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "start_viewer", lambda _: Viewer())
    monkeypatch.setattr("kijuma.watcher.watch_module", interrupt)
    cli.main(["show"])
    assert stopped == [True]


def test_show_rejects_unknown_arguments() -> None:
    """Des arguments en trop pour `show` sont refusés."""
    with pytest.raises(SystemExit):
        cli.main(["show", "--inconnu"])
