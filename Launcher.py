"""
Archipelago Launcher

* If run with a patch file as argument, launch corresponding client with the patch file as an argument.
* If run with component name as argument, run it passing argv[2:] as arguments.
* If run without arguments or unknown arguments, open launcher GUI.

Additional components can be added to worlds.LauncherComponents.components.
"""

import argparse
import logging
import multiprocessing
import os
import re
import subprocess
import sys
import urllib.parse
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from worlds.LauncherComponents import Component


_ROOM_URI_SCHEMES = ("archipelago", "randopolis")


def _has_room_scheme(uri: str) -> bool:
    """Recognize a room link even when its address is malformed."""
    scheme, separator, _ = uri.partition(":")
    return bool(separator) and scheme.casefold() in _ROOM_URI_SCHEMES


def _is_room_uri(uri: str) -> bool:
    """Return whether `uri` is a syntactically usable room link."""
    if re.search(r'[\s\x00-\x1f\x7f"\\]|%(?![0-9a-fA-F]{2})', uri):
        return False
    try:
        url = urllib.parse.urlsplit(uri)
        # Reading .port validates numeric syntax and the allowed port range.
        return bool(url.scheme.casefold() in _ROOM_URI_SCHEMES and url.hostname
                    and not url.netloc.endswith(":") and url.port != 0)
    except ValueError:
        return False


def _normalize_room_uri(uri: str) -> str:
    """Map Randopolis links to the native scheme without touching their payload."""
    scheme, separator, remainder = uri.partition("://")
    if separator and scheme.casefold() == "randopolis":
        return f"archipelago://{remainder}"
    return uri


def _parse_open_uri_argument(argv: Sequence[str]) -> str | None:
    """Keep protocol activation separate from component arguments and patch paths."""
    if not argv or argv[0].partition("=")[0].casefold() != "--open-uri":
        return None
    if len(argv) != 2 or argv[0].casefold() != "--open-uri" or not _is_room_uri(argv[1]):
        raise ValueError("Le lanceur attend un seul lien archipelago:// ou randopolis:// valide.")
    return _normalize_room_uri(argv[1])


def _set_launcher_working_directory() -> None:
    """Use the installation directory when a protocol handler supplies an unrelated CWD."""
    launcher_path = sys.executable if getattr(sys, "frozen", False) else __file__
    os.chdir(os.path.dirname(os.path.abspath(launcher_path)))


if __name__ == "__main__":
    try:
        open_uri = _parse_open_uri_argument(sys.argv[1:])
    except ValueError as error:
        # Do not echo the URI: it can contain player names and passwords.
        if sys.stderr:
            sys.stderr.write(f"{error}\n")
        raise SystemExit(2) from None

    if open_uri is not None:
        # Set this before ModuleUpdate, settings, worlds, or plugins can inspect relative paths.
        _set_launcher_working_directory()

    import ModuleUpdate

    ModuleUpdate.update()

import Utils  # noqa: E402 - resolve the installation before reading settings
from Utils import init_logging, local_path  # noqa: E402

if __name__ == "__main__":
    init_logging("Launcher")


def update_settings():
    from settings import get_settings
    get_settings().save()


def handle_uri(path: str) -> tuple[list["Component"], "Component"]:
    from worlds.LauncherComponents import components
    url = urllib.parse.urlparse(path)
    queries = urllib.parse.parse_qs(url.query)
    client_components = []
    text_client_component = None
    game = queries.get("game", [""])[0]
    for component in components:
        if game and component.supports_uri and component.game_name == game:
            client_components.append(component)
        elif component.display_name == "Text Client":
            text_client_component = component
    return client_components, text_client_component


def launch(exe: Sequence[str], in_terminal: bool = False) -> bool:
    """Runs the given command/args in `exe` in a new process.

    If `in_terminal` is True, it will attempt to run in a terminal window,
    and the return value will indicate whether one was found."""
    if in_terminal and Utils.run_in_terminal(exe):
        return True
    subprocess.Popen(exe)
    return False


def create_shortcut(component: "Component") -> None:
    from pyshortcuts import make_shortcut
    env = os.environ
    if "APPIMAGE" in env:
        script = env["ARGV0"]
        wkdir = None  # defaults to ~ on Linux
    else:
        script = sys.argv[0]
        wkdir = Utils.local_path()

    script = f'{script} "{component.display_name}"'
    make_shortcut(script, name=f"Randopolis {component.display_name}",
                  icon=local_path("data", "randopolis", "mark.ico"), startmenu=False,
                  terminal=False, working_dir=wkdir, noexe=Utils.is_frozen())


refresh_components: Callable[[], None] | None = None


def run_gui(launch_components: list["Component"] | None, args: Sequence[str]) -> None:
    # Keep Kivy out of the generator, CLI, webhost and spawned client processes.
    from LauncherUI import RandopolisLauncher

    global refresh_components  # noqa: PLW0603 - live refresh hook for APWorld callbacks
    app = RandopolisLauncher(launch_components, args)
    refresh_components = app.refresh_components
    try:
        app.run()
    finally:
        refresh_components = None


def run_component(component: "Component", *args):
    component.run(*args)
    if refresh_components:
        refresh_components()


def main(args: argparse.Namespace | dict | None = None):
    if isinstance(args, argparse.Namespace):
        args = vars(args).copy()
    elif args is None:
        args = {}
    args.setdefault("update_settings", False)
    args.setdefault("args", ())

    path = args.get("Patch|Game|Component|url", None)
    if path is not None:
        if _has_room_scheme(path):
            if not _is_room_uri(path):
                raise ValueError("Le lanceur attend un lien archipelago:// ou randopolis:// valide.")
            path = _normalize_room_uri(path)
            args["args"] = (path, *args["args"])
            components, text_client_component = handle_uri(path)
            if not components and not args.get("open_uri"):
                args["component"] = text_client_component
            else:
                # A browser link always goes through the chooser, even for the Text Client alone.
                args["launch_components"] = [component for component in (text_client_component, *components)
                                             if component is not None]
        else:
            from worlds.LauncherComponents import identify
            file, component = identify(path)
            if file:
                args["file"] = file
            if component:
                args["component"] = component
            if not component:
                logging.warning(f"Could not identify Component responsible for {path}")

    if args["update_settings"]:
        update_settings()
    if "file" in args:
        run_component(args["component"], args["file"], *args["args"])
    elif "component" in args:
        run_component(args["component"], *args["args"])
    elif not args["update_settings"]:
        run_gui(args.get("launch_components", None), args.get("args", ()))


if __name__ == "__main__":
    multiprocessing.freeze_support()
    multiprocessing.set_start_method("spawn")  # if launched process uses kivy, fork won't work
    if open_uri is not None:
        launch_args = {"Patch|Game|Component|url": open_uri, "open_uri": True}
    else:
        parser = argparse.ArgumentParser(
            description="Randopolis",
            usage="%(prog)s [--update_settings] [Patch|Game|Component|url] [-- component args here]\n"
                  "       %(prog)s --open-uri URI",
            epilog="--open-uri URI opens a randopolis:// or archipelago:// link in the client chooser."
        )
        run_group = parser.add_argument_group("Run")
        run_group.add_argument("--update_settings", action="store_true",
                               help="Update host.yaml and exit.")
        run_group.add_argument("Patch|Game|Component|url", type=str, nargs="?",
                               help="Pass a patch file, a generated game, a component name or a room URL.")
        run_group.add_argument("args", nargs="*",
                               help="Arguments to pass to component.")
        launch_args = vars(parser.parse_args())
        positional_uri = launch_args.get("Patch|Game|Component|url")
        if _has_room_scheme(positional_uri or "") and not _is_room_uri(positional_uri):
            parser.error("Le lien de partie doit être une adresse archipelago:// ou randopolis:// valide.")

    # Spawned APWorld clients may call parse_args() themselves. Route names,
    # patch paths and room links through the callback, not the inherited argv.
    sys.argv[1:] = launch_args.get("args", ())
    main(launch_args)

    # Closing the kiosk early or showing a startup error must not import worlds a second time.
    registry = sys.modules.get("worlds.LauncherComponents")
    for process in list(getattr(registry, "processes", ())):
        # we await all child processes to close before we tear down the process host
        # this makes it feel like each one is its own program, as the Launcher is closed now
        process.join()
