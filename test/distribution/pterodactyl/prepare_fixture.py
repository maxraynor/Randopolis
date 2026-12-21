#!/usr/bin/env python3
"""Create an isolated egg-style launcher and config in a temporary volume."""

import secrets
import sys
from pathlib import Path

http_port, room_port = (int(value) for value in sys.argv[1:3])
root = Path("/home/container")
root.mkdir(parents=True, exist_ok=True)
(root / "ptero_launcher.py").write_text(
    'import os, sys\nos.execv(sys.executable, [sys.executable, "/home/container/WebHost.py"])\n',
    encoding="utf-8",
)
(root / "config.yaml").write_text(
    f'''PORT: {http_port}
HOST_ADDRESS: 127.0.0.1
SECRET_KEY: "{secrets.token_urlsafe(32)}"
PTERODACTYL_UPGRADE_SENTINEL: "keep-this-config"
UPLOAD_FOLDER: /home/container/uploads
GAME_PORTS: [{room_port}]
GENERATORS: 1
HOSTERS: 1
JOB_THRESHOLD: 1
PONY:
  provider: sqlite
  filename: /home/container/ap.db3
  create_db: true
''',
    encoding="utf-8",
)
(root / "uploads").mkdir(exist_ok=True)
(root / "uploads" / "pterodactyl-user-file.txt").write_text("persist-user-content\n", encoding="utf-8")
(root / "custom_worlds").mkdir(exist_ok=True)
(root / "custom_worlds" / "pterodactyl-user-file.txt").write_text("persist-custom-world\n", encoding="utf-8")
