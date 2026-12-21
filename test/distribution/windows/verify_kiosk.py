"""Exercise both URI handoffs with an actual installed kiosk in the disposable Windows runner."""

import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path


def wait_for(owner: subprocess.Popen[bytes], path: Path) -> None:
    deadline = time.monotonic() + 60
    while not path.exists():
        if owner.poll() is not None and not path.exists():
            raise RuntimeError(f"Kiosk exited with code {owner.returncode} before writing {path.name}")
        if time.monotonic() > deadline:
            raise TimeoutError(f"Kiosk did not produce {path.name}")
        time.sleep(0.1)


def verify(install: Path) -> None:
    if (os.name != "nt" or os.getenv("RANDOPOLIS_RUNNER_ENVIRONMENT") != "github-hosted"
            or os.getenv("GITHUB_ACTIONS") != "true" or not install.is_relative_to(Path(os.environ["RUNNER_TEMP"]))
            or install.name != "clean-install"
            or not install.parent.name.startswith("Randopolis Windows Installer Test-")):
        raise RuntimeError("Run as part of the isolated Windows installer test")
    executable = install / "Randopolis.exe"
    plugin = install / "custom_worlds" / "randopolis_ci.apworld"
    plugin.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(plugin, "x") as archive:
        archive.write(Path(__file__).with_name("kiosk_plugin.py"), "randopolis_ci/__init__.py")
        archive.writestr("randopolis_ci/archipelago.json", json.dumps({
            "game": "CI Custom Game", "version": 7, "compatible_version": 7,
        }))

    try:
        with tempfile.TemporaryDirectory(dir=install.parent) as temp:
            report = Path(temp)
            # ANGLE provides graphics on a runner without a GPU. Its DLLs stay outside the package.
            from kivy_deps.angle import dep_bins
            env = dict(os.environ, RANDOPOLIS_KIOSK_REPORT=temp, SDL_AUDIODRIVER="dummy",
                       KIVY_GL_BACKEND="angle_sdl2", PATH=os.pathsep.join([*dep_bins, os.environ["PATH"]]))
            with subprocess.Popen([executable], cwd=install, env=env) as owner:
                try:
                    wait_for(owner, report / "ready")
                    for i, scheme in enumerate(("randopolis", "archipelago"), 1):
                        payload = f"Player{i}:None@127.0.0.1:38281?game=CI%20Custom%20Game&room=local"
                        subprocess.run([executable, "--open-uri", f"{scheme}://{payload}"], cwd=report,
                                       env=env, timeout=20, check=True)
                        path = report / f"dialog-{i}.json"
                        wait_for(owner, path)
                        result = json.loads(path.read_text(encoding="utf-8"))
                        if result != {"pid": owner.pid, "uri": f"archipelago://{payload}",
                                      "choices": ["CI Custom Client", "Client texte"]}:
                            raise AssertionError(f"Unexpected {scheme} chooser: {result}")
                    if owner.wait(timeout=30) != 0:
                        raise RuntimeError(f"Kiosk shutdown failed with code {owner.returncode}")
                    print("Both URI schemes reached the same installed kiosk and the APWorld client.")
                finally:
                    if owner.poll() is None:
                        owner.kill()
    except Exception:
        # These logs are from the disposable clean install with synthetic room links.
        for log in sorted((install / "logs").glob("Launcher_*.txt"))[-3:]:
            print(log.name, log.read_text(encoding="utf-8-sig", errors="replace")[-2000:])
        raise
    finally:
        plugin.unlink()


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True))
