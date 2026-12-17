
import os
import shutil
import sys
from pathlib import Path


ROOT = Path("/opt/itassist")
DATA = ROOT / "data"
LOGS = ROOT / "logs"
SEED = ROOT / "seed_data"

APP_UID = 10001
APP_GID = 10001


def prepare_storage():
    DATA.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)

    # Initialize seed files without overwriting existing data.
    for filename in (
        "employees.json",
        "knowledge_base.json",
        "sample_tickets.json",
    ):
        source = SEED / filename
        target = DATA / filename

        if not target.exists():
            shutil.copyfile(source, target)
            print(f"Initialized: {filename}", flush=True)

    # Prepare storage permissions and drop root privileges.
    if os.geteuid() == 0:
        for directory in (DATA, LOGS):
            os.chown(directory, APP_UID, APP_GID)

            for path in directory.iterdir():
                if path.is_file() and not path.is_symlink():
                    os.chown(path, APP_UID, APP_GID)

        os.environ["HOME"] = "/home/itassist"
        os.environ["USER"] = "itassist"
        os.environ["LOGNAME"] = "itassist"

        os.setgroups([])
        os.setgid(APP_GID)
        os.setuid(APP_UID)

    print("Railway storage initialized.", flush=True)
    print(f"Runtime user ID: {os.getuid()}", flush=True)


def main():
    prepare_storage()

    os.chdir(ROOT)

    from app.database.db import initialize_database

    initialize_database()

    port = os.getenv("PORT", "8000").strip()
    host = os.getenv(
        "ITASSIST_BIND_HOST", "0.0.0.0"
    ).strip()

    if host not in ("0.0.0.0", "::", "127.0.0.1"):
        raise ValueError(f"Invalid bind host: {host!r}")

    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise ValueError(f"Invalid port: {port!r}")

    print(
        f"Starting FastAPI: host={host!r}, port={port!r}",
        flush=True,
    )

    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.api.main:app",
            "--host",
            host,
            "--port",
            port,
        ],
    )


if __name__ == "__main__":
    main()
