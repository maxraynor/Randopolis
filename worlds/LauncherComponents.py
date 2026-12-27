import bisect
import dataclasses
import filecmp
import logging
import os
import pathlib
import shutil
import sys
import tempfile
import weakref
import webbrowser
import zipfile
from collections.abc import Callable, Iterable, Iterator, Sequence
from enum import Enum
from typing import TYPE_CHECKING, Optional

from Launcher import launch as launch_exe
from Utils import is_frozen, is_windows, local_path, open_file, open_filename, open_filenames, read_apignore, user_path

if TYPE_CHECKING:
    from worlds import WorldSource
    from worlds.Files import APWorldContainer


# Windows names shipped by the base installation. Keep this explicit so components
# registered by APWorlds keep their own frozen executable names.
WINDOWS_EXECUTABLE_NAMES = {
    f"Archipelago{suffix}": f"Randopolis{suffix}" for suffix in (
        "Server", "Generate", "OptionsCreator", "TextClient", "LttPAdjuster", "OoTClient",
        "OoTAdjuster", "Zelda1Client", "ChecksFinderClient", "ZillionClient", "MMBN3Client",
        "AdventureClient", "AHITClient", "SNIClient", "BizHawkClient", "UndertaleClient",
    )
}


def frozen_name_for_platform(component: "Component", *, windows: bool | None = None) -> str | None:
    """Return the packaged executable basename for this component and platform."""
    if windows is None:
        windows = is_windows
    if windows and component.frozen_name:
        return WINDOWS_EXECUTABLE_NAMES.get(component.frozen_name, component.frozen_name)
    return component.frozen_name


def has_renamed_windows_executable(component: "Component") -> bool:
    """Whether this is one of the base components renamed in Windows builds."""
    return component.frozen_name in WINDOWS_EXECUTABLE_NAMES


class Type(str, Enum):
    TOOL = "TOOL"
    MISC = "MISC"
    CLIENT = "CLIENT"
    ADJUSTER = "ADJUSTER"
    HIDDEN = "HIDDEN"


class Component:
    """
    A Component represents a process launchable by Archipelago Launcher, either by a User action in the GUI,
    by resolving a randopolis:// or archipelago:// room link, by resolving a patch file's metadata,
    or by using a component name arg while running the launcher, e.g. `Randopolis.exe "Text Client"`

    Expected to be appended to LauncherComponents.component list to be used.
    """
    display_name: str
    """Used as the GUI button label and the component name in the CLI args"""
    description: str
    """Optional description displayed on the GUI underneath the display name"""
    type: Type
    """
    Enum "Type" classification of component intent, for filtering in the Launcher GUI
    If not set in the constructor, it will be inferred by display_name
    """
    script_name: Optional[str]
    """Recommended to use func instead; Name of file to run when the component is called"""
    frozen_name: Optional[str]
    """Recommended to use func instead; Name of the frozen executable file for this component"""
    icon: str  # just the name, no suffix
    """Lookup ID for the icon path in LauncherComponents.icon_paths"""
    cli: bool
    """Bool to control if the component gets launched in an appropriate Terminal for the OS"""
    func: Optional[Callable]
    """
    Function that gets called when the component gets launched
    Any arg besides the component name arg is passed into the func as well, so handling *args is suggested
    """
    file_identifier: Optional[Callable[[str], bool]]
    """
    Function that is run against patch file arg to identify which component is appropriate to launch
    If the function is an Instance of SuffixIdentifier the suffixes will also be valid for the Open Patch component
    """
    game_name: Optional[str]
    """Game name to identify component when handling launch links from WebHost"""
    supports_uri: Optional[bool]
    """Bool to identify if a component supports being launched by launch links from WebHost"""

    def __init__(self, display_name: str, script_name: Optional[str] = None, frozen_name: Optional[str] = None,
                 cli: bool = False, icon: str = 'icon', component_type: Optional[Type] = None,
                 func: Optional[Callable] = None, file_identifier: Optional[Callable[[str], bool]] = None,
                 game_name: Optional[str] = None, supports_uri: Optional[bool] = False, description: str = "") -> None:
        self.display_name = display_name
        self.description = description
        self.script_name = script_name
        self.frozen_name = frozen_name or f'Archipelago{script_name}' if script_name else None
        self.icon = icon
        self.cli = cli

        self.type = component_type or (
            Type.CLIENT if "Client" in display_name else
            Type.ADJUSTER if "Adjuster" in display_name else Type.MISC)
        self.func = func
        self.file_identifier = file_identifier
        self.game_name = game_name
        self.supports_uri = supports_uri

    def handles_file(self, path: str):
        return self.file_identifier(path) if self.file_identifier else False

    def __repr__(self):
        return f"{self.__class__.__name__}({self.display_name})"

    def run(self, *args) -> bool:
        if self.func:
            self.func(*args)
        elif self.script_name:
            import subprocess
            subprocess.run([*get_exe(self.script_name), *args])
        else:
            logging.warning(f"Component {self} does not appear to be executable.")


processes = weakref.WeakSet()


def launch_subprocess(func: Callable, name: str | None = None, args: tuple[str, ...] = ()) -> None:
    import multiprocessing
    process = multiprocessing.Process(target=func, name=name, args=args)
    process.start()
    processes.add(process)


def launch(func: Callable, name: str | None = None, args: tuple[str, ...] = ()) -> None:
    from Utils import is_kivy_running
    if is_kivy_running():
        launch_subprocess(func, name, args)
    else:
        func(*args)


class SuffixIdentifier:
    suffixes: Iterable[str]

    def __init__(self, *args: str):
        self.suffixes = args

    def __call__(self, path: str) -> bool:
        if isinstance(path, str):
            for suffix in self.suffixes:
                if path.endswith(suffix):
                    return True
        return False


def launch_textclient(*args):
    import CommonClient
    launch(CommonClient.run_as_textclient, name="TextClient", args=args)


@dataclasses.dataclass(frozen=True)
class APWorldInstallResult:
    """Result for one APWorld path; status is installed, restart_required, failed, or skipped."""

    path: str
    status: str
    message: str
    source: str | None = None
    target: str | None = None


@dataclasses.dataclass
class _PreparedAPWorld:
    path: str
    source: "WorldSource"
    container: "APWorldContainer"
    manifest: dict
    copied: os.stat_result


def choose_apworlds() -> tuple[str, ...]:
    """Show the native multi-file picker, returning an empty tuple on cancel."""
    return open_filenames("Sélectionner les fichiers APWorld à installer", (("APWorlds", (".apworld",)),))


def _read_apworld(path: pathlib.Path) -> tuple[str, "APWorldContainer", dict]:
    """Validate a package using the same metadata reader as startup."""
    from worlds import version_tuple
    from worlds.Files import APWorldContainer

    if path.suffix.lower() != ".apworld":
        raise ValueError("Le fichier doit avoir l'extension .apworld.")
    container = APWorldContainer(str(path))
    try:
        with zipfile.ZipFile(path) as archive:
            folders = [entry.name for entry in zipfile.Path(archive).iterdir() if entry.is_dir()]
            if len(folders) != 1:
                raise ValueError("L'archive doit contenir un seul dossier APWorld à sa racine.")
            name = folders[0]
            if (not name or name.startswith(".") or any(c in name for c in "/\\:")
                    or name not in path.stem or f"{name}/__init__.py" not in archive.namelist()):
                raise ValueError("Vérifiez le nom du fichier et le dossier contenant __init__.py.")
            try:
                manifest = container.read_contents(archive)
            except KeyError:
                # Archipelago 0.6 still accepts older packages without a full manifest.
                if version_tuple >= (0, 7, 0):
                    raise ValueError("Manifeste archipelago.json absent ou incomplet.") from None
                manifest = {}
            except Exception as exc:
                raise ValueError(f"Manifeste archipelago.json invalide ou incompatible. {exc}") from exc
    except zipfile.BadZipFile as exc:
        raise ValueError("L'archive APWorld est invalide ou endommagée.") from exc

    if container.game is not None and not isinstance(container.game, str):
        raise ValueError("Le nom du jeu dans le manifeste est invalide.")
    if container.minimum_ap_version and container.minimum_ap_version > version_tuple:
        raise ValueError(f"Cet APWorld nécessite Archipelago {container.minimum_ap_version} ou plus récent.")
    if container.maximum_ap_version and container.maximum_ap_version < version_tuple:
        raise ValueError(f"Cet APWorld accepte au maximum Archipelago {container.maximum_ap_version}.")
    return name, container, manifest


def _copy_apworld(path: pathlib.Path, target: pathlib.Path, *, update: bool) -> os.stat_result:
    """Publish a complete file without replacing an unknown target."""
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".installing", delete=False) as handle:
        temp = pathlib.Path(handle.name)
    try:
        shutil.copyfile(path, temp)
        if update:
            os.replace(temp, target)
        elif is_windows:
            os.rename(temp, target)  # On Windows rename fails if the destination exists.
        else:
            os.link(temp, target)
        return target.stat()
    finally:
        temp.unlink(missing_ok=True)


def _prepare_apworld(
    value: str, seen_modules: set[str], seen_games: set[str],
) -> APWorldInstallResult | _PreparedAPWorld:
    import worlds

    if not worlds.user_folder:
        raise OSError("Le dossier des mondes personnalisés est inaccessible en écriture.")
    path = pathlib.Path(value)
    name, container, manifest = _read_apworld(path)
    key = os.path.normcase(name)
    if key in seen_modules:
        return APWorldInstallResult(value, "skipped", f"Le module {name} figure déjà dans cette sélection.")
    seen_modules.add(key)
    target = pathlib.Path(worlds.user_folder) / f"{name}.apworld"
    sources = [s for s in worlds.world_sources if os.path.normcase(s.name) == key]
    if sources or f"worlds.{name}" in sys.modules:
        if not any(s.is_zip and pathlib.Path(s.resolved_path) == target for s in sources) or target.is_symlink():
            return APWorldInstallResult(value, "skipped", f"Le module {name} est déjà fourni par cette installation.")
        if target.is_file() and (path.samefile(target) or filecmp.cmp(path, target, shallow=False)):
            return APWorldInstallResult(value, "skipped", f"Cette version de {name} est déjà installée.")
        module = f"worlds.{name}"
        loaded = {game for game, world in worlds.AutoWorldRegister.world_types.items()
                  if world.__module__ == module or world.__module__.startswith(module + ".")}
        if loaded and container.game and container.game not in loaded:
            return APWorldInstallResult(value, "skipped", f"Le module {name} appartient à un autre jeu.")
        _copy_apworld(path, target, update=True)
        notice = f"Redémarrez Randopolis pour utiliser la mise à jour de {name}."
        return APWorldInstallResult(value, "restart_required", notice, value, str(target))
    if container.game:
        if container.game in worlds.AutoWorldRegister.world_types or container.game in seen_games:
            return APWorldInstallResult(value, "skipped", f"Le jeu {container.game} est déjà présent.")
        seen_games.add(container.game)

    copied = _copy_apworld(path, target, update=False)
    container.path = str(target)
    source = worlds.WorldSource(str(target), is_zip=True, relative=False)
    prepared = _PreparedAPWorld(value, source, container, manifest, copied)
    try:
        worlds.add_apworld_spec(source, container)
        bisect.insort(worlds.world_sources, source)
    except Exception:
        _discard_apworld(prepared)
        raise
    return prepared


def _discard_apworld(package: _PreparedAPWorld) -> None:
    """A failed new import must not break the next startup. Never discard an existing installation."""
    import worlds

    source = package.source
    if source in worlds.world_sources:
        worlds.world_sources.remove(source)
    spec = worlds.apworld_module_specs.pop(f"worlds.{source.name}", None)
    target = pathlib.Path(source.resolved_path)
    try:
        current = target.stat()
        if os.path.samestat(package.copied, current) and package.copied.st_mtime_ns == current.st_mtime_ns:
            target.unlink()
            if spec and hasattr(spec.loader, "invalidate_caches"):
                spec.loader.invalidate_caches()
    except OSError:
        logging.warning("Could not discard failed APWorld %s", source.name, exc_info=True)


def _load_apworld(package: _PreparedAPWorld) -> APWorldInstallResult:
    import worlds

    source = package.source
    try:
        if not source.load():
            raise ValueError("Consultez le diagnostic dans la liste des mondes non chargés.")
        world = worlds.AutoWorldRegister.world_types.get(package.container.game)
        if world is not None:
            if package.container.world_version:
                world.world_version = package.container.world_version
            package.manifest.pop("version", None)
            package.manifest.pop("compatible_version", None)
            world.manifest = package.manifest
    except (Exception, SystemExit) as exc:
        logging.exception("Could not load %s", source.name)
        _discard_apworld(package)
        return APWorldInstallResult(package.path, "failed", f"Échec du chargement de {source.name}. {exc}")
    worlds.failed_world_loads.pop(source.name, None)
    return APWorldInstallResult(package.path, "installed", f"{source.name} a été installé et chargé.",
                                package.path, source.resolved_path)


def iter_install_apworlds(
    paths: Iterable[str], *, on_progress: Callable[[int, str], None] | None = None,
) -> Iterator[APWorldInstallResult]:
    """Register every new archive before importing any of them.

    A module can then import another selected module, even with a dynamic
    import or in reverse selection order. Python imports each module once.
    Report the current file before loading it, even when an import takes a while.
    """
    seen_modules: set[str] = set()
    seen_games: set[str] = set()
    pending: list[APWorldInstallResult | _PreparedAPWorld] = []
    for path in paths:
        try:
            pending.append(_prepare_apworld(str(path), seen_modules, seen_games))
        except Exception as error:
            pending.append(APWorldInstallResult(str(path), "failed", str(error)))
    for index, package in enumerate(pending, 1):
        if on_progress:
            on_progress(index, os.path.basename(package.path))
        if isinstance(package, _PreparedAPWorld):
            logging.info("Loading APWorld %d/%d: %s", index, len(pending), package.source.name)
            yield _load_apworld(package)
        else:
            yield package


def install_apworlds(paths: Iterable[str]) -> tuple[APWorldInstallResult, ...]:
    """Install a batch synchronously and return one structured result per selected path."""
    return tuple(iter_install_apworlds(paths))


def install_apworld(apworld_path: str = "") -> None:
    if not apworld_path:
        apworld_path = open_filename("Sélectionnez un APWorld à installer", (("APWorld", (".apworld",)),)) or ""
        if not apworld_path:
            logging.info("Aborting APWorld installation.")
            return

    result = install_apworlds((apworld_path,))[0]
    import Utils
    if result.status == "installed":
        logging.info(f"Installed APWorld successfully, copied {result.source} to {result.target}.")
        Utils.messagebox("Randopolis", result.message)
    elif result.status == "restart_required":
        Utils.messagebox("Randopolis", result.message)
    else:
        logging.warning(result.message)
        Utils.messagebox("Randopolis", result.message, error=True)


def export_datapackage() -> None:
    import json

    from worlds import network_data_package

    path = user_path("datapackage_export.json")
    with open(path, "w") as f:
        json.dump(network_data_package, f, indent=4)

    open_file(path)


def _launch_wind_waker(patch: str | None = None) -> None:
    from LauncherWindWaker import launch_patcher
    from Utils import is_kivy_running, messagebox

    if is_kivy_running():
        from kivy.app import App
        App.get_running_app().open_wind_waker(patch)
        return
    try:
        launch_patcher(patch)
    except (OSError, RuntimeError) as exc:
        messagebox("Patcher The Wind Waker", str(exc), error=True)
        raise SystemExit(1) from exc


def open_patch():
    from os.path import isfile

    from Utils import messagebox
    suffixes = []
    for c in components:
        if c.type == Type.CLIENT and \
                isinstance(c.file_identifier, SuffixIdentifier) and \
                (c.script_name is None or isfile(get_exe(c)[-1])):
            suffixes += c.file_identifier.suffixes
    if is_windows and ".aptww" not in suffixes:
        suffixes.append(".aptww")
    try:
        filename = open_filename("Select patch", (("Patches", suffixes),))
    except Exception as e:
        messagebox("Error", str(e), error=True)
    else:
        file, component = identify(filename)
        if file and component:
            if component.func is _launch_wind_waker:
                # Keep the same process guard as the tile and drag-and-drop.
                component.run(file)
                return
            exe = get_exe(component)
            if exe is None or not isfile(exe[-1]):
                exe = get_exe("Launcher")

            launch_exe([*exe, file], component.cli)


def _find_executable(selector: str) -> Component | None:
    name = selector.casefold().removesuffix(".exe").removesuffix(".py")
    if not name:
        return None

    # An APWorld can supply its own script or program. Exact names take priority
    # over compatibility aliases, and the registry can change after startup.
    for c in components:
        if name in ((c.script_name or "").casefold(), (c.frozen_name or "").casefold()):
            return c

    short_name = "launcher" if name == "randopolislauncher" else name.removeprefix("archipelago")
    for c in components:
        if not c.script_name or not c.frozen_name:
            continue
        windows_name = WINDOWS_EXECUTABLE_NAMES.get(c.frozen_name)
        if ((windows_name and windows_name.casefold() == name)
                or c.script_name.casefold() == short_name
                or c.frozen_name.casefold() == f"archipelago{short_name}"):
            return c
    return next((c for c in components if c.display_name.casefold() == name), None)


def get_exe(component: str | Component) -> Sequence[str] | None:
    if isinstance(component, str):
        matched = _find_executable(component)
        if matched is None:
            return None
        component = matched
    if is_frozen():
        suffix = ".exe" if is_windows else ""
        frozen_name = frozen_name_for_platform(component)
        return [local_path(f"{frozen_name}{suffix}")] if frozen_name else None
    else:
        return [sys.executable, local_path(f"{component.script_name}.py")] if component.script_name else None

def identify(path: None | str) -> tuple[None | str, None | Component]:
    if path is None:
        return None, None
    for component in components:
        if component.handles_file(path):
            return path, component
        elif path == component.display_name or path == component.script_name:
            return None, component
    return None, None

def open_host_yaml():
    import subprocess
    from shutil import which

    import settings
    from Utils import env_cleared_lib_path, is_linux, is_macos
    s = settings.get_settings()
    file = s.filename
    s.save()
    assert file, "host.yaml missing"
    if is_linux:
        exe = which('sensible-editor') or which('gedit') or \
              which('xdg-open') or which('gnome-open') or which('kde-open')
    elif is_macos:
        exe = which("open")
    else:
        webbrowser.open(file)
        return

    env = env_cleared_lib_path()
    subprocess.Popen([exe, file], env=env)

def generate_yamls(*args):
    import argparse

    from Options import generate_yaml_templates

    parser = argparse.ArgumentParser(description="Generate Template Options", usage="[-h] [--skip_open_folder]")
    parser.add_argument("--skip_open_folder", action="store_true")
    args = parser.parse_args(args)

    target = user_path("Players", "Templates")
    generate_yaml_templates(target, False)
    if not args.skip_open_folder:
        open_folder(target)


def browse_files():
    open_folder(user_path())


def open_folder(folder_path):
    import subprocess
    from shutil import which

    from Utils import env_cleared_lib_path, is_linux, is_macos

    if is_linux:
        exe = which('xdg-open') or which('gnome-open') or which('kde-open')
    elif is_macos:
        exe = which("open")
    else:
        webbrowser.open(folder_path)
        return

    if exe:
        env = env_cleared_lib_path()
        subprocess.Popen([exe, folder_path], env=env)
    else:
        logging.warning(f"No file browser available to open {folder_path}")


components: list[Component] = [
    # Launcher
    Component("Launcher", "Launcher", frozen_name="Randopolis" if is_windows else None, component_type=Type.HIDDEN),
    # Core
    Component('Host', 'MultiServer', 'ArchipelagoServer', cli=True,
              file_identifier=SuffixIdentifier('.archipelago', '.zip'),
              description="Host a generated multiworld on your computer."),
    Component('Generate', 'Generate', cli=True,
              description="Generate a multiworld with the YAMLs in the players folder."),
    Component("Options Creator", "OptionsCreator", "ArchipelagoOptionsCreator", component_type=Type.TOOL,
              description="Visual creator for Archipelago option files."),
    Component("Install APWorld", func=install_apworld, file_identifier=SuffixIdentifier(".apworld"),
              description="Install an APWorld to play games not included with Archipelago by default."),
    Component('Text Client', 'CommonClient', 'ArchipelagoTextClient', func=launch_textclient,
              description="Connect to a multiworld using the text client."),
    # Functions
    Component("Open host.yaml", func=open_host_yaml,
              description="Open the host.yaml file to change settings for generation, games, and more."),
    Component("Open Patch", func=open_patch,
              description="Open a patch file, downloaded from the room page or provided by the host."),
    Component("Generate Template Options", func=generate_yamls,
              description="Generate template YAMLs for currently installed games."),
    Component("Randopolis Website", func=lambda: webbrowser.open("https://randopolis.fr/"),
              description="Open randopolis.fr in your browser."),
    Component("Randopolis Discord", icon="discord",
              func=lambda: webbrowser.open("https://discord.com/invite/SM95hX9v5z"),
              description="Join the Randopolis community on Discord."),
    Component("Browse Files", func=browse_files,
              description="Open the Archipelago installation folder in your file browser."),
    Component('LttP Adjuster', 'LttPAdjuster'),
    # Ocarina of Time
    Component('OoT Client', 'OoTClient',
              file_identifier=SuffixIdentifier('.apz5')),
    Component('OoT Adjuster', 'OoTAdjuster'),
    # TLoZ
    Component('Zelda 1 Client', 'Zelda1Client', file_identifier=SuffixIdentifier('.aptloz')),
    # ChecksFinder
    Component('ChecksFinder Client', 'ChecksFinderClient'),
    # Zillion
    Component('Zillion Client', 'ZillionClient',
              file_identifier=SuffixIdentifier('.apzl')),

    # MegaMan Battle Network 3
    Component('MMBN3 Client', 'MMBN3Client', file_identifier=SuffixIdentifier('.apbn3')),

    Component("Export Datapackage", func=export_datapackage, component_type=Type.TOOL,
              description="Write item/location data for installed worlds to a file and open it."),
]


if is_windows:
    # Register before the core world. Its client connects to Dolphin and does
    # not accept an APTWW path as a command-line argument.
    components.append(Component(
        "The Wind Waker Patcher", component_type=Type.TOOL, icon="The Wind Waker",
        func=_launch_wind_waker, file_identifier=lambda path: path.lower().endswith(".aptww"),
        description="Apply a .aptww patch to a North American GameCube ISO.",
    ))


# if registering an icon from within an apworld, the format "ap:module.name/path/to/file.png" can be used
icon_paths = {
    'icon': local_path('data', 'icon.png'),
    'discord': local_path('data', 'discord-mark-blue.png'),
}

if not is_frozen():
    def _build_apworlds(*launch_args: str):
        import argparse
        import json
        import os
        import zipfile

        from worlds import AutoWorldRegister
        from worlds.Files import APWorldContainer
        parser = argparse.ArgumentParser(prog="Build APWorlds", description="Build script for APWorlds")
        parser.add_argument("worlds", type=str, default=(), nargs="*", help="names of APWorlds to build")
        parser.add_argument("--skip_open_folder", action="store_true", help="don't open the output build folder")
        args = parser.parse_args(launch_args)

        if args.worlds:
            games = [(game, AutoWorldRegister.world_types.get(game, None)) for game in args.worlds]
        else:
            games = [(worldname, worldtype) for worldname, worldtype in AutoWorldRegister.world_types.items()
                     if not worldtype.zip_path]

        global_apignores = read_apignore(local_path("data", "GLOBAL.apignore"))
        if not global_apignores:
            raise RuntimeError("Could not read global apignore file for build component")

        apworlds_folder = os.path.join("build", "apworlds")
        os.makedirs(apworlds_folder, exist_ok=True)
        for worldname, worldtype in games:
            if not worldtype:
                logging.error(f"Requested APWorld \"{worldname}\" does not exist.")
                continue
            file_name = os.path.split(os.path.dirname(worldtype.__file__))[1]
            world_directory = os.path.join("worlds", file_name)
            if os.path.isfile(os.path.join(world_directory, "archipelago.json")):
                manifest_path = os.path.join(world_directory, "archipelago.json")
                with open(manifest_path, mode="r", encoding="utf-8") as manifest_file:
                    manifest = json.load(manifest_file)

                assert "game" in manifest, (
                    f"World directory {world_directory} has an archipelago.json manifest file, but it "
                    "does not define a \"game\"."
                )
                assert manifest["game"] == worldtype.game, (
                    f"World directory {world_directory} has an archipelago.json manifest file, but value of the "
                    f"\"game\" field ({manifest['game']} does not equal the World class's game ({worldtype.game})."
                )
            else:
                manifest = {}

            zip_path = os.path.join(apworlds_folder, file_name + ".apworld")
            apworld = APWorldContainer(str(zip_path))
            apworld.game = worldtype.game
            manifest.update(apworld.get_manifest())
            apworld.manifest_path = os.path.join(file_name, "archipelago.json")

            local_ignores = read_apignore(pathlib.Path(world_directory, ".apignore"))
            apignores = global_apignores + local_ignores if local_ignores else global_apignores

            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
                for file in apignores.match_tree_files(world_directory, negate=True):
                    zf.write(pathlib.Path(world_directory, file), pathlib.Path(file_name, file))

                zf.writestr(apworld.manifest_path, json.dumps(manifest))

        if not args.skip_open_folder:
            open_folder(apworlds_folder)

    components.append(Component("Build APWorlds", func=_build_apworlds, cli=True,
                                description="Build APWorlds from loose-file world folders."))
