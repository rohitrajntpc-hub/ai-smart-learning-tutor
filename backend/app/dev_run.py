import os
import shutil
import subprocess
import sys
from contextlib import ExitStack
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit

from app.core.config import ROOT, settings


def stop_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def wait_for_api(process: subprocess.Popen, log_path: Path, log_start: int) -> bool:
    # Uvicorn logs this only after the server binds the port.
    ready = f"Uvicorn running on http://127.0.0.1:{settings.api_port} ".encode()
    deadline = monotonic() + 30
    with log_path.open("rb") as log:
        log.seek(log_start)
        while process.poll() is None and monotonic() < deadline:
            offset = log.tell()
            line = log.readline()
            if ready in line:
                return True
            if not line.endswith(b"\n"):
                log.seek(offset)
                sleep(0.25)
    return False


def api_database_ready() -> bool:
    connection = HTTPConnection("127.0.0.1", settings.api_port, timeout=8)
    try:
        connection.request("GET", "/health")
        return connection.getresponse().status == 200
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


def main() -> int:
    node = shutil.which("node")
    if not node:
        print("Node.js is required.", file=sys.stderr)
        return 1

    frontend = ROOT / "frontend"
    log_dir = ROOT / settings.log_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    app_host = urlsplit(settings.app_url).hostname or "localhost"
    commands = [
        ("index-worker", [sys.executable, "-m", "app.workers.index_documents"], ROOT / "backend"),
        ("pdf-worker", [sys.executable, "-m", "app.workers.documents"], ROOT / "backend"),
        ("api", [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                 "--port", str(settings.api_port), "--ws-max-size", "524288"], ROOT / "backend"),
        ("frontend", [node, str(frontend / "node_modules" / "vite" / "bin" / "vite.js"),
                      "--host", app_host, "--port", str(settings.frontend_port), "--strictPort", "--bypass-lock"], frontend),
    ]
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}

    with ExitStack() as stack:
        processes = {}
        try:
            for name, command, cwd in commands:
                log_path = log_dir / f"{name}.log"
                logfile = stack.enter_context(log_path.open("ab"))
                log_start = logfile.tell()
                process = subprocess.Popen(command, cwd=cwd, env=env, creationflags=flags,
                                           stdout=logfile, stderr=subprocess.STDOUT)
                stack.callback(stop_process, process)
                processes[name] = process
                if name == "api":
                    if not wait_for_api(process, log_path, log_start):
                        print(f"The API did not finish opening port {settings.api_port}. See {log_path}.",
                              file=sys.stderr)
                        return 1
                    if not api_database_ready():
                        print("The API started, but the database health check failed. "
                              f"Check the database service and DATABASE_URL in .env. See {log_path}.", file=sys.stderr)
                        return 1
            print(f"Starting the app at {settings.app_url}", flush=True)
            print(f"API docs: http://localhost:{settings.api_port}/docs", flush=True)
            print(f"Logs: {log_dir}", flush=True)
            while True:
                for name, process in processes.items():
                    status = process.poll()
                    if status is not None:
                        print(f"{name} stopped. See {log_dir / f'{name}.log'}.", file=sys.stderr)
                        return status or 1
                sleep(0.25)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
