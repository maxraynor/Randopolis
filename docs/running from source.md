# Running From Source

**Just joining a room?** The Randopolis V1 launcher is for Windows x64. Download `Randopolis-Setup-win-x64.exe`
from [Randopolis Releases](https://github.com/maxraynor/Randopolis/releases) and follow the
[installation guide](../deploy/windows/README.md). On [Linux](#linux) and [macOS](#macos), use the Archipelago
client for your game. Keep the same Randopolis room, select **Jouer avec Archipelago** if a protocol handler
is available, or enter the host, port and player name manually.

The rest of this guide is for contributors and server operators. Get the [Randopolis source](https://github.com/maxraynor/Randopolis/tree/DEV)
or [clone the development branch](#optional-git). Run all commands from the repository root.
Randopolis uses Archipelago’s game modules, generator, server and network protocol.

## General

- Use Python 3.12.10 through 3.13.x on Windows and macOS. Linux accepts 3.12.0 through 3.13.x.
  See [ModuleUpdate.py](../ModuleUpdate.py) for the version checks.
- Use pip inside a virtual environment. Some dependencies need a matching C/C++ compiler if a wheel is unavailable.
- Run `python ModuleUpdate.py` to check the project and bundled world dependencies. It prompts before installing
  packages. Use `-y` to accept those prompts automatically.

| Task | From an activated environment |
| --- | --- |
| Open the Windows launcher | Run `python Launcher.py`. Use **Options Creator** for an individual YAML or **Créer les modèles d'options** for templates. |
| Generate locally | Put the player YAMLs in `Players` and run `python Generate.py`. The output directory defaults to `output`. |
| Host a generated seed | Run `python MultiServer.py "output/AP_12345.zip"` with the actual archive path. |
| Run the WebHost | Install its additional dependencies with `python ModuleUpdate.py -a WebHostLib/requirements.txt`. Prepare a local configuration as described below, then run `python WebHost.py`. |

For a local WebHost, create `config.yaml` in the repository root. Start with a web port you can bind
and a room address reachable from the test client. For example, when both run on the same machine, use

```yaml
PORT: 8080
HOST_ADDRESS: 127.0.0.1
GAME_PORTS: ["38281-38290"]
```

Open [the local WebHost](http://127.0.0.1:8080/) and check the room port separately.
Keep test instances isolated from live databases and use a private, persistent `SECRET_KEY` for deployments.
See the [configuration reference](webhost%20configuration%20sample.yaml), [WebHost guide](../WebHostLib/README.md)
and [container setup](deploy%20using%20containers.md).

## Windows

Install 64-bit [Python](https://www.python.org/downloads/) from python.org with the Python launcher.
If pip needs a compiler, install the **Desktop development with C++** workload in
[Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/).

In PowerShell, use the following commands. Substitute `-3.12` if you installed a supported Python 3.12 build.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python ModuleUpdate.py
python Launcher.py
```

The [Windows packaging guide](../deploy/windows/README.md) covers executable names, installer creation
and the registration of `randopolis://` and `archipelago://`. Running from source alone does not register them.

## macOS

Follow the [Archipelago macOS guide](https://archipelago.gg/tutorial/Archipelago/mac_en) using the upstream
Archipelago sources. Use the settings shown on your Randopolis room page when connecting to the server.

## Linux

For play, use the [Archipelago AppImage](https://github.com/ArchipelagoMW/Archipelago/releases)
and the [game’s setup guide](https://randopolis.fr/tutorial/).

For development or hosting on Linux, install Python and pip. Native builds may need a compiler toolchain such
as `build-essential` on Debian or Ubuntu. Activate the environment before running the relevant command in
[General](#general).

```sh
python3 -m venv .venv
. .venv/bin/activate
python ModuleUpdate.py
```

### Building

The [packaging script](../setup.py) retains Archipelago’s build targets for contributors.
`python setup.py build_exe` builds into `build/`. The Linux `bdist_appimage` target also requires an executable
`appimagetool` in the working directory. Randopolis V1 distributes the Windows installer.

## Optional: SNI

[SNI](https://github.com/alttpo/sni/blob/main/README.md) connects supported SNES games to the client.
Download a compatible [SNI release](https://github.com/alttpo/sni/releases) and place the extracted `SNI` folder
in the repository root, configure the `sni` setting in `host.yaml`, or start SNI separately.

## Optional: Git

To clone the Randopolis development branch, run

```sh
git clone --branch DEV https://github.com/maxraynor/Randopolis.git
cd Randopolis
```

You can also download the [DEV source archive](https://github.com/maxraynor/Randopolis/archive/refs/heads/DEV.zip).
Some dependencies, including the Python 3.13 WebHost database package, require Git during installation.

## Running tests

See [Running tests](tests.md#running-tests) for the Python suite and the [C++ test guide](../test/cpp/README.md)
for native extensions.
