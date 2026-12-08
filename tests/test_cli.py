"""Vérifie la ligne de commande `kijuma`."""

import socket
import threading
from collections.abc import Generator
from contextlib import closing, contextmanager
from importlib.metadata import version
from pathlib import Path

import pytest
from websockets.sync.client import connect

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

    monkeypatch.setattr("ocp_viewer.server.create_server", fail)
    with listening() as port:
        assert cli.start_viewer(port) is None


def test_start_viewer_serves_in_this_process_and_notes_the_browser() -> None:
    """Le viewer écoute dans un thread, signale un navigateur connecté, puis s'arrête."""
    port = free_port()
    viewer = cli.start_viewer(port)
    assert viewer is not None
    try:
        assert cli.port_open(port)
        assert not viewer.browser.is_set()
        with connect(f"ws://{cli.VIEWER_HOST}:{port}/") as socket_to_viewer:
            socket_to_viewer.send("L ")  # ce que dit la page en s'enregistrant
            assert viewer.browser.wait(timeout=10)
    finally:
        viewer.terminate()
    assert not cli.port_open(port)


def test_export_forwards_its_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    """`kijuma export` passe son dossier à l'export, `export` par défaut."""
    calls: list[Path] = []
    monkeypatch.setattr("kijuma.export.export", calls.append)
    cli.main(["export", "sortie"])
    cli.main(["export"])
    assert calls == [Path("sortie"), Path("export")]


def test_export_refuses_an_invalid_config(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Une config invalide fait échouer `kijuma export`, sans rien écrire."""
    file = tmp_path / "kijuma.yml"
    file.write_text(
        "export:\n  cardboard_sheet:\n    enable: false\n"
        "  paper_sheet:\n    enable: false\n",
    )
    with pytest.raises(SystemExit):
        cli.main(["--config", str(file), "export", str(tmp_path / "sortie")])
    assert "carton" in capsys.readouterr().err
    assert not (tmp_path / "sortie").exists()


def test_show_refuses_an_invalid_config(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`kijuma show` vérifie la config comme `kijuma export`, avant de lancer le viewer."""
    shown: list[int] = []
    monkeypatch.setattr(cli, "show", lambda *_, **__: shown.append(1))
    file = tmp_path / "kijuma.yml"
    file.write_text("materials:\n  colored_paper:\n    mentions: [{ label: A }]\n")
    with pytest.raises(SystemExit):
        cli.main(["--config", str(file), "show"])
    assert "colored_paper" in capsys.readouterr().err
    assert not shown


def test_commands_have_no_config_options(capsys: pytest.CaptureFixture[str]) -> None:
    """La config se change dans un fichier : il n'y a pas d'option par valeur."""
    for argv in (["--base-size=90", "show"], ["show", "--base-size=90"], ["export", "--x"]):
        with pytest.raises(SystemExit):
            cli.main(argv)
        assert "unrecognized arguments" in capsys.readouterr().err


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

    def start(port: int, _host: str) -> FakeViewer:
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
    monkeypatch.setattr(cli, "start_viewer", lambda *_: FakeViewer(events))
    monkeypatch.setattr(cli.webbrowser, "open", events.append)
    monkeypatch.setattr("kijuma.watcher.watch_module", lambda *_: events.append("watch"))
    cli.main(["show"])
    assert events == ["watch", "terminate"]


def test_show_reuses_a_running_viewer_without_waiting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un viewer déjà lancé n'est ni rouvert ni arrêté, et son navigateur est déjà là."""
    events: list[str] = []
    monkeypatch.setattr(cli, "start_viewer", lambda *_: None)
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

    monkeypatch.setattr(cli, "start_viewer", lambda *_: FakeViewer(events))
    monkeypatch.setattr(cli.webbrowser, "open", lambda *_: True)
    monkeypatch.setattr("kijuma.watcher.watch_module", interrupt)
    cli.main(["show"])
    assert events == ["terminate"]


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


def test_config_writes_the_default_config_file_in_kijuma_yml(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`kijuma config` écrit `config.yml`, tel quel, dans `./kijuma.yml`."""
    monkeypatch.chdir(tmp_path)
    cli.main(["config"])
    assert (tmp_path / "kijuma.yml").read_text(encoding="utf-8") == (
        options.CONFIG.read_text(encoding="utf-8")
    )
    assert "kijuma.yml" in capsys.readouterr().out


def test_config_writes_the_given_file(tmp_path: Path) -> None:
    """`kijuma config fichier` écrit dans ce fichier."""
    target = tmp_path / "perso.yml"
    cli.main(["config", str(target)])
    assert target.read_text(encoding="utf-8") == options.CONFIG.read_text(encoding="utf-8")


def test_config_refuses_an_existing_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Un fichier qui existe déjà fait échouer `kijuma config`, sans être modifié."""
    target = tmp_path / "kijuma.yml"
    target.write_text("à garder\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        cli.main(["config", str(target)])
    assert "exist" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == "à garder\n"


def test_kijuma_yml_of_the_current_folder_is_used_without_option(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Sans `--config`, `./kijuma.yml` est la config donnée, s'il existe."""
    monkeypatch.setattr(cli, "show", lambda *_, **__: None)
    monkeypatch.chdir(tmp_path)
    cli.main(["show"])
    assert options.USER_CONFIG is None
    (tmp_path / "kijuma.yml").write_text("materials:\n  rivets:\n    diam: 7\n")
    cli.main(["show"])
    assert Path("kijuma.yml") == options.USER_CONFIG
    assert options.OVERRIDES == {"materials_rivets_diam": 7}


def test_config_option_replaces_the_kijuma_yml_of_the_current_folder(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Avec `--config`, `./kijuma.yml` est ignoré."""
    monkeypatch.setattr(cli, "show", lambda *_, **__: None)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "kijuma.yml").write_text("materials:\n  rivets:\n    diam: 7\n")
    other = tmp_path / "autre.yml"
    other.write_text("materials:\n  rivets:\n    diam: 8\n")
    cli.main(["--config", str(other), "show"])
    assert options.OVERRIDES == {"materials_rivets_diam": 8}


def test_config_command_does_not_read_kijuma_yml(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`kijuma config` ne lit pas `./kijuma.yml` : invalide, il est refusé car existant."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "kijuma.yml").write_text("invalide: 1\n")
    with pytest.raises(SystemExit):
        cli.main(["config"])


def test_config_file_gives_its_values(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`--config` donne les valeurs à changer, retenues pour le modèle."""
    monkeypatch.setattr(cli, "show", lambda *_, **__: None)
    file = tmp_path / "kijuma.yml"
    file.write_text(
        "materials:\n  rivets:\n    diam: 7\n    head_diam: 9\n"
        "merit_profile:\n  display_stand:\n    width: 150\n",
    )
    cli.main(["--config", str(file), "show"])
    assert options.OVERRIDES == {
        "materials_rivets_diam": 7,
        "materials_rivets_head_diam": 9,
        "merit_profile_display_stand_width": 150,
    }


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "materials:\n  rivets:\n    inconnue: 1\n",
            "valeur inconnue 'materials_rivets_inconnue'",
        ),
        (
            "materials:\n  rivets:\n    diam: grand\n",
            "materials_rivets_diam doit être de type nombre",
        ),
        ("materials:\n  rivets:\n    diam: [1\n", "ligne 3"),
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


def test_show_uses_the_config_file_and_watches_it(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`kijuma --config f show` retient `f`, que le watcher surveille avec `config.yml`."""
    from kijuma import watcher  # noqa: PLC0415

    file = tmp_path / "kijuma.conf"
    file.write_text("materials:\n  rivets:\n    diam: 7\n")
    seen: list[tuple[Path, ...]] = []
    monkeypatch.setattr(cli, "start_viewer", lambda *_: None)
    monkeypatch.setattr(
        "kijuma.watcher.watch_module",
        lambda *_: seen.append(watcher.config_files()),
    )
    cli.main(["--config", str(file), "show"])
    assert seen == [(options.CONFIG, file)]


def test_viewer_listens_on_all_interfaces_when_asked() -> None:
    """Avec `0.0.0.0`, le viewer écoute et reste joignable en local."""
    port = free_port()
    viewer = cli.start_viewer(port, "0.0.0.0")  # noqa: S104
    assert viewer is not None
    try:
        assert cli.port_open(port, "0.0.0.0")  # noqa: S104
        assert cli.port_open(port)
    finally:
        viewer.terminate()


def test_show_forwards_its_host_and_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """`kijuma show --host 0.0.0.0 --port N` passe l'adresse et le port au viewer."""
    calls: list[tuple[int, str, bool]] = []
    monkeypatch.setattr(
        cli,
        "show",
        lambda port, host, *, open_browser: calls.append((port, host, open_browser)),
    )
    cli.main(["show", "--host", "0.0.0.0", "--port", "4040"])  # noqa: S104
    cli.main(["show"])
    assert calls == [(4040, "0.0.0.0", False), (cli.VIEWER_PORT, cli.VIEWER_HOST, False)]  # noqa: S104
