"""Start backend and frontend together:  python run.py  (Ctrl+C stops both)."""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
WINDOWS = os.name == "nt"


def start(command, cwd):
    # On Linux/Mac each server gets its own process group, so we can stop its children too.
    return subprocess.Popen(command, cwd=cwd, start_new_session=not WINDOWS)


def stop(process):
    if WINDOWS:  # npm starts node as a child: /T stops the whole tree
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass  # already stopped


def main():
    npm = shutil.which("npm")
    if npm is None:
        sys.exit("npm nahi mila. Pehle Node.js install karo.")
    if not (FRONTEND / "node_modules").exists():
        subprocess.run([npm, "install"], cwd=FRONTEND, check=True)

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    servers = []
    try:
        servers.append(start([sys.executable, "-m", "uvicorn", "app.main:app", "--reload"], ROOT))
        servers.append(start([npm, "run", "dev"], FRONTEND))
        print("\nApp: http://localhost:5173   API: http://localhost:8000   (Ctrl+C se band)\n")
        while all(s.poll() is None for s in servers):
            time.sleep(1)
        print("Ek server band ho gaya (upar error dekho), doosra bhi band kar raha hoon.")
    except KeyboardInterrupt:
        pass
    finally:
        for server in servers:
            stop(server)


if __name__ == "__main__":
    main()