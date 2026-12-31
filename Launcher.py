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
from functools import partial
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from LauncherActivation import Activation
    from LauncherUI import RandopolisLauncher
    from worlds.LauncherComponents import Component


_ROOM_URI_SCHEMES = ("archipelago", "randopolis")
_activation: "Activation | None" = None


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


def room_client_choices(components: Sequence["Component"]) -> list["Component"]:
    """Offer the installed Universal Tracker alongside the native room clients."""
    from inspect import signature

    from worlds import AutoWorldRegister
    from worlds.LauncherComponents import Type, components as registered_components

    choices = list(components)
    tracker = AutoWorldRegister.world_types.get("Universal Tracker")
    if tracker is None:
        return choices

    # The world and client may live in different submodules of the same APWorld.
    # Resolve the package from the registered game on each opening of the dialog.
    package = ".".join(tracker.__module__.split(".", 2)[:2])
    if sys.modules.get(package) is None:
        return choices

    def is_tracker(component: "Component") -> bool:
        if component.type != Type.CLIENT or not callable(component.func):
            return False
        # A room URI may include credentials. Never offer an unrelated tool
        # merely because it was shipped in the same package as the tracker.
        if tracker.game not in (component.display_name, component.game_name):
            return False
        callback = component.func.func if isinstance(component.func, partial) else component.func
        owner = getattr(callback, "__module__", None)
        if not isinstance(owner, str) or (owner != package and not owner.startswith(package + ".")):
            return False
        # A stale registration can survive a failed import or module replacement.
        module = sys.modules.get(owner)
        if module is None or getattr(callback, "__globals__", module.__dict__) is not module.__dict__:
            return False
        try:
            # Check that the entry point still accepts one positional room URI.
            signature(component.func).bind("archipelago://localhost")
        except (TypeError, ValueError):
            return False
        return True

    if not any(is_tracker(component) for component in choices):
        candidate = next((component for component in registered_components if is_tracker(component)), None)
        if candidate is not None:
            choices.append(candidate)
    return choices


def launch(exe: Sequence[str], in_terminal: bool = False) -> bool:
    """Runs the given command/args in `exe` in a new process.

    If `in_terminal` is True, it will attempt to run in a terminal window,
    and the return value will indicate whether one was found."""
    import Utils
    if in_terminal and Utils.run_in_terminal(exe):
        return True
    subprocess.Popen(exe)
    return False


def create_shortcut(component: "Component") -> None:
    from pyshortcuts import make_shortcut

    import Utils

    env = os.environ
    if "APPIMAGE" in env:
        script = env["ARGV0"]
        wkdir = None  # defaults to ~ on Linux
    else:
        script = sys.argv[0]
        wkdir = Utils.local_path()

    script = f'{script} "{component.display_name}"'
    make_shortcut(script, name=f"Randopolis {component.display_name}",
                  icon=Utils.local_path("data", "randopolis", "mark.ico"), startmenu=False,
                  terminal=False, working_dir=wkdir, noexe=Utils.is_frozen())


refresh_components: Callable[[], None] | None = None


def _bind_activation(activation: "Activation", app: "RandopolisLauncher") -> None:
    """Wake a minimized SDL window even when Kivy pauses its clock on minimize."""
    import ctypes
    from ctypes import wintypes

    from kivy.clock import Clock
    from kivy.core.window import Window

    user32 = ctypes.WinDLL("user32")
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
    hwnd = getattr(Window.get_window_info(), "window", None)

    def show(uri: str | None) -> None:
        # This callback can run on the pipe thread. Never call Kivy widgets there.
        if hwnd and user32.IsIconic(hwnd):
            user32.ShowWindowAsync(hwnd, 9)  # SW_RESTORE

        def deliver(dt):
            if not app._stopped:
                Window.raise_window()
                app.receive_room_link(_normalize_room_uri(uri) if uri else None)

        Clock.schedule_once(deliver)

    activation.bind(show)


def run_gui(launch_components: list["Component"] | None, args: Sequence[str]) -> None:
    # Keep Kivy out of the generator, CLI, webhost and spawned client processes.
    from LauncherUI import RandopolisLauncher

    global refresh_components  # noqa: PLW0603 - live refresh hook for APWorld callbacks
    app = RandopolisLauncher(launch_components, args)
    if _activation is not None:
        app.bind(on_start=partial(_bind_activation, _activation))
    refresh_components = app.refresh_components
    try:
        app.run()
    finally:
        refresh_components = None
        try:
            # A user can reopen Randopolis as soon as the window disappears.
            # Stop accepting activations before tearing down the native window.
            _release_activation()
        finally:
            # SDL2 can otherwise leave a frozen window on screen while the
            # launcher process waits for independent APWorld clients to exit.
            from kivy.core.window import Window

            if Window.initialized:
                Window.close()

    # Release the single-instance receiver before starting a new kiosk, but
    # don't wait for independent clients to exit. Never replay a room URL.
    if app.restart_requested:
        command = [sys.executable]
        if not getattr(sys, "frozen", False):
            command.append(os.path.abspath(__file__))
        try:
            subprocess.Popen(command, cwd=os.path.dirname(command[-1]))
        except OSError:
            from Utils import messagebox

            logging.exception("Could not restart Randopolis")
            messagebox("Randopolis", "Les fichiers ont été copiés. Relancez Randopolis manuellement.", error=True)


def _release_activation() -> None:
    global _activation  # noqa: PLW0603 - one activation receiver per kiosk
    if _activation is not None:
        _activation.close()
        _activation = None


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


def _run_cli(open_uri: str | None) -> None:
    import ModuleUpdate

    ModuleUpdate.update()
    from Utils import init_logging

    init_logging("Launcher")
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


if __name__ == "__main__":
    try:
        open_uri = _parse_open_uri_argument(sys.argv[1:])
    except ValueError as error:
        # Do not echo the URI: it can contain player names and passwords.
        if sys.stderr:
            sys.stderr.write(f"{error}\n")
        raise SystemExit(2) from None

    if open_uri is not None:
        # Resolve the installation before settings, worlds or plugins see the browser's CWD.
        _set_launcher_working_directory()
        sys.argv[1:] = []  # Keep the URI out of libraries that inspect or log the command line.

    # Only the kiosk and Windows protocol handler share a window. In particular,
    # clients, patches, command-line tools and multiprocessing children run independently.
    if sys.platform == "win32" and (open_uri is not None or len(sys.argv) == 1):
        from LauncherActivation import claim_or_forward

        try:
            _activation = claim_or_forward(open_uri, _is_room_uri)
        except OSError:
            message = "Impossible de joindre le lanceur Randopolis. Réessayez dans quelques instants."
            if sys.stderr:
                sys.stderr.write(message + "\n")
            else:
                import ctypes
                ctypes.windll.user32.MessageBoxW(None, message, "Randopolis", 0)
            raise SystemExit(1) from None
        if _activation is None:
            raise SystemExit(0)

    try:
        _run_cli(open_uri)
    finally:
        # Also release the receiver if startup failed before entering the GUI.
        _release_activation()

    # Closing the kiosk early or showing a startup error must not import worlds a second time.
    registry = sys.modules.get("worlds.LauncherComponents")
    for process in list(getattr(registry, "processes", ())):
        # we await all child processes to close before we tear down the process host
        # this makes it feel like each one is its own program, as the Launcher is closed now
        process.join()
