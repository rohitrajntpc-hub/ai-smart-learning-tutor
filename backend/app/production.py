import os
import signal
import subprocess
import sys
from contextlib import ExitStack
from threading import Event

from app.core.config import settings


def stop_process(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    stopping = Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    port = os.environ.get("PORT", str(settings.api_port))
    commands = [
        [sys.executable, "-m", "app.workers.documents"],
        [sys.executable, "-m", "app.workers.index_documents"],
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", port, "--ws-max-size", "524288"],
    ]
    with ExitStack() as stack:
        processes = []
        for command in commands:
            process = subprocess.Popen(command)
            processes.append(process)
            stack.callback(stop_process, process)
        while not stopping.wait(0.5):
            for process in processes:
                status = process.poll()
                if status is not None:
                    return status or 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
