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
import subprocess
import sys
import urllib.parse
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from worlds.LauncherComponents import Component

if __name__ == "__main__":
    import ModuleUpdate

    ModuleUpdate.update()

import Utils
from Utils import init_logging, local_path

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
        if path.startswith("archipelago://"):
            args["args"] = (path, *args.get("args", ()))
            # add the url arg to the passthrough args
            components, text_client_component = handle_uri(path)
            if not components:
                args["component"] = text_client_component
            else:
                args["launch_components"] = [text_client_component, *components]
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
    parser = argparse.ArgumentParser(
        description="Randopolis - Archipelago Launcher",
        usage="[-h] [--update_settings] [Patch|Game|Component] [-- component args here]"
    )
    run_group = parser.add_argument_group("Run")
    run_group.add_argument("--update_settings", action="store_true",
                           help="Update host.yaml and exit.")
    run_group.add_argument("Patch|Game|Component|url", type=str, nargs="?",
                           help="Pass either a patch file, a generated game, the component name to run, or a url to "
                                "connect with.")
    run_group.add_argument("args", nargs="*",
                           help="Arguments to pass to component.")
    main(parser.parse_args())

    # Closing the kiosk early or showing a startup error must not import worlds a second time.
    registry = sys.modules.get("worlds.LauncherComponents")
    for process in list(getattr(registry, "processes", ())):
        # we await all child processes to close before we tear down the process host
        # this makes it feel like each one is its own program, as the Launcher is closed now
        process.join()
