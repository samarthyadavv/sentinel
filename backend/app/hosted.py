"""Run Sentinel's API and ingest worker on a single small Render instance."""
import os
import signal
import subprocess
import sys
import threading


def main():
    stopping = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stopping.set())

    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    children = []
    commands = [
        ["rq", "worker", "--with-scheduler", "--url", os.environ["REDIS_URL"], "ingest"],
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0",
         "--port", os.environ.get("PORT", "8000"), "--no-access-log"],
    ]
    try:
        for command in commands:
            if stopping.is_set():
                return 0
            children.append(subprocess.Popen(command))
        while not stopping.wait(1):
            for child in children:
                if child.poll() is not None:
                    print("Service process exited:", child.returncode, flush=True)
                    return 1
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    sys.exit(main())
