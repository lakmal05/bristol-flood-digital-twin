"""Reliable local launcher for the Bristol AI Flood Digital Twin.

The launcher prevents the recurring Vite ECONNREFUSED error by:
1. creating/installing the lightweight FastAPI runtime environment if needed;
2. starting FastAPI first;
3. waiting until /api/health responds successfully;
4. installing frontend packages only when node_modules is absent;
5. starting Vite only after the backend is ready.

Use:
    python launch.py
"""
from __future__ import annotations

import hashlib
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = BACKEND / ".venv"
BACKEND_URL = "http://127.0.0.1:8000"
FRONTEND_URL = "http://127.0.0.1:5173"
HEALTH_URL = f"{BACKEND_URL}/api/health"
APP_VERSION = "3.3.2"

children: list[subprocess.Popen] = []


def venv_python() -> Path:
    if os.name == "nt":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def run_checked(command: list[str], cwd: Path) -> None:
    print("+", " ".join(command))
    subprocess.run(command, cwd=cwd, check=True)


def ensure_backend_environment() -> Path:
    python_exe = venv_python()
    marker = VENV / ".runtime_ready"
    requirements_path = BACKEND / "requirements.txt"
    requirements_hash = hashlib.sha256(
        requirements_path.read_bytes()
    ).hexdigest()

    if not python_exe.exists():
        print("Creating backend virtual environment...")
        run_checked([sys.executable, "-m", "venv", str(VENV)], ROOT)

    installed_hash = marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
    if installed_hash != requirements_hash:
        print("Installing lightweight FastAPI runtime dependencies...")
        run_checked(
            [str(python_exe), "-m", "pip", "install", "--upgrade", "pip"],
            BACKEND,
        )
        run_checked(
            [str(python_exe), "-m", "pip", "install", "-r", "requirements.txt"],
            BACKEND,
        )
        marker.write_text(requirements_hash + "\n", encoding="utf-8")

    return python_exe


def health_payload(timeout: float = 1.2) -> dict | None:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=timeout) as response:
            if response.status != 200:
                return None
            import json
            return json.loads(response.read().decode("utf-8"))
    except (
        urllib.error.URLError,
        TimeoutError,
        ConnectionError,
        ValueError,
    ):
        return None


def health_ready(timeout: float = 1.2) -> bool:
    payload = health_payload(timeout)
    return bool(
        payload
        and payload.get("status") == "ok"
        and payload.get("version") == APP_VERSION
    )


def start_backend(python_exe: Path) -> subprocess.Popen | None:
    existing = health_payload()
    if existing:
        existing_version = existing.get("version")
        if existing_version == APP_VERSION and existing.get("status") == "ok":
            print(f"FastAPI V{APP_VERSION} is already healthy at {BACKEND_URL}; reusing it.")
            return None

        raise RuntimeError(
            f"Port 8000 is already serving backend version {existing_version or 'unknown'}, "
            f"but this project requires V{APP_VERSION}. Stop the old backend terminal "
            "and run `python launch.py` again."
        )

    print("Starting FastAPI...")
    env = os.environ.copy()
    env.setdefault("LIVE_DATA", "true")
    env.setdefault("STRICT_REAL_DATA", "true")

    process = subprocess.Popen(
        [
            str(python_exe),
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd=BACKEND,
        env=env,
    )
    children.append(process)
    return process


def wait_for_backend(process: subprocess.Popen | None, seconds: int = 45) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if health_ready():
            print(f"FastAPI health check passed: {HEALTH_URL}")
            return

        if process is not None and process.poll() is not None:
            raise RuntimeError(
                "FastAPI stopped before becoming healthy. "
                "Read the backend error shown above."
            )
        time.sleep(0.5)

    raise RuntimeError(
        f"FastAPI did not become healthy within {seconds} seconds. "
        "Check whether port 8000 is blocked or already used by another program."
    )


def node_command() -> str:
    executable = shutil.which("node.exe" if os.name == "nt" else "node")
    if executable:
        return executable

    executable = shutil.which("node")
    if executable:
        return executable

    raise RuntimeError(
        "Node.js was not found. Install Node.js LTS, reopen the terminal, "
        "then run `python launch.py` again."
    )


def npm_install_command() -> list[str]:
    if os.name == "nt":
        return [
            "cmd.exe",
            "/d",
            "/s",
            "/c",
            "npm",
            "install",
            "--no-audit",
            "--no-fund",
        ]

    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError(
            "npm was not found. Install Node.js LTS, reopen the terminal, "
            "then run `python launch.py` again."
        )
    return [npm, "install", "--no-audit", "--no-fund"]


def ensure_frontend_environment() -> None:
    if not (FRONTEND / "node_modules").exists():
        print("Installing frontend dependencies (first run only)...")
        run_checked(npm_install_command(), FRONTEND)


def start_frontend(node: str) -> subprocess.Popen:
    print("Starting Vite after backend health passed...")
    env = os.environ.copy()
    env["VITE_API_TARGET"] = BACKEND_URL

    process = subprocess.Popen(
        [node, "scripts/start-dev.mjs"],
        cwd=FRONTEND,
        env=env,
    )
    children.append(process)
    return process



def cleanup(*_: object) -> None:
    for child in reversed(children):
        if child.poll() is None:
            child.terminate()

    deadline = time.time() + 3
    while time.time() < deadline:
        if all(child.poll() is not None for child in children):
            break
        time.sleep(0.1)

    for child in reversed(children):
        if child.poll() is None:
            child.kill()


def main() -> int:
    signal.signal(signal.SIGINT, cleanup)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, cleanup)

    try:
        python_exe = ensure_backend_environment()
        backend_process = start_backend(python_exe)
        wait_for_backend(backend_process)

        node = node_command()
        ensure_frontend_environment()
        frontend_process = start_frontend(node)

        print("")
        print("=" * 66)
        print(" BRISTOL AI FLOOD DIGITAL TWIN V3.3.2")
        print(f" Frontend : {FRONTEND_URL}")
        print(f" API docs : {BACKEND_URL}/docs")
        print(f" API health: {HEALTH_URL}")
        print(" Press Ctrl+C once to stop both servers.")
        print("=" * 66)
        print("")

        time.sleep(1.5)
        webbrowser.open(FRONTEND_URL)

        while frontend_process.poll() is None:
            if backend_process is not None and backend_process.poll() is not None:
                raise RuntimeError("FastAPI stopped while the frontend was running.")
            time.sleep(0.8)

        return frontend_process.returncode or 0
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        print(f"\nSTARTUP ERROR: {exc}\n", file=sys.stderr)
        return 1
    finally:
        cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
