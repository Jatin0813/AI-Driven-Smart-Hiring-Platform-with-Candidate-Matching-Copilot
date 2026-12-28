"""Local service lifecycle shared by the original project and the isolated demo."""
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
_local_http = build_opener(ProxyHandler({}))


def check_ports(*ports: int) -> None:
    for port in ports:
        try:
            with socket.socket() as sock:
                sock.bind((HOST, port))
        except OSError as exc:
            raise SystemExit(
                f"Port {port} is busy. Close the server using that port, then start again."
            ) from exc


def wait_for(url: str, children: Sequence[subprocess.Popen] = (), *,
             ready_file: Path | None = None, timeout: int = 90) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ensure_running(children)
        try:
            if ready_file is None or ready_file.is_file():
                with _local_http.open(url, timeout=2) as response:
                    if response.status == 200:
                        return
        except OSError:
            pass
        time.sleep(0.4)
    raise SystemExit(f"Timed out waiting for the project to start at {url}.")


def ensure_running(children: Sequence[subprocess.Popen]) -> None:
    for child in children:
        if child.poll() is not None:
            service = (str(child.args[2]) if isinstance(child.args, list) and child.args[1] == "-m"
                       else "Local interview AI")
            raise SystemExit(f"{service} stopped unexpectedly. See the message above.")


def start_local_ai(children: list[subprocess.Popen], env: dict[str, str]) -> dict[str, str]:
    """Bind only to loopback and give this launch a fresh, private server token."""
    from interview.config import LOCAL_MODEL
    from scripts.setup_free_ai import MODEL
    folder = ROOT / ".local-ai"
    server = folder / "runtime" / "llama-server.exe"
    model = folder / MODEL[0]
    if not server.is_file() or not model.is_file() or model.stat().st_size != MODEL[3]:
        raise SystemExit("Local AI files are missing or incomplete. Run Setup-Free-AI.cmd and try again.")
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    token = secrets.token_urlsafe(32)
    server_env = {key: value for key, value in os.environ.items()
                  if key.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA"}}
    server_env["LLAMA_API_KEY"] = token
    print("Loading local interview AI on this PC...", flush=True)
    children.append(subprocess.Popen([
        str(server), "--model", str(model), "--alias", LOCAL_MODEL,
        "--host", HOST, "--port", str(port), "--offline", "--no-webui", "--no-slots",
        "--no-cache-prompt", "--cache-ram", "0", "--no-context-shift", "--parallel", "1",
        "--ctx-size", "12288", "--threads", str(min(6, os.cpu_count() or 2)), "--verbosity", "1",
    ], cwd=server.parent, env=server_env))
    wait_for(f"http://{HOST}:{port}/health", children)
    print("Local AI ready. Interview text stays on this computer. ATS delivery is simulated.", flush=True)
    return dict(env, STUDIO_LOCAL_AI_PORT=str(port), STUDIO_LOCAL_AI_TOKEN=token,
                STUDIO_MODE="demo", STUDIO_MODEL_TIMEOUT_SECONDS="100")


@contextmanager
def local_services(env: dict[str, str], api_port: int, ui_port: int, *,
                   local_ai: bool = False, next_ui: bool = False) -> Iterator[list[subprocess.Popen]]:
    children: list[subprocess.Popen] = []

    def start(*args: str, child_env: dict[str, str] = env) -> None:
        children.append(subprocess.Popen([sys.executable, "-m", *args], cwd=ROOT, env=child_env))

    try:
        api_env = start_local_ai(children, env) if local_ai else env
        # Only the API should initialize an older database on first start.
        start("uvicorn", "app.main:app", "--host", HOST, "--port", str(api_port), "--no-access-log",
              child_env=api_env)
        wait_for(env["API_BASE_URL"] + "/health", children)
        with TemporaryDirectory() as temp:
            ready = Path(temp) / "worker-ready"
            start("scripts.studio_worker", "--ready-file", str(ready))
            if next_ui:
                start("uvicorn", "scripts.serve_web:app", "--host", HOST, "--port", str(ui_port),
                      "--no-access-log")
            else:
                start("streamlit", "run", "frontend/app.py", "--server.address", HOST,
                      "--server.port", str(ui_port), "--server.headless", "true",
                      "--browser.gatherUsageStats", "false")
            wait_for(env["FRONTEND_BASE_URL"] + "/_stcore/health", children, ready_file=ready)
        ensure_running(children)
        yield children
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def monitor(children: Sequence[subprocess.Popen]) -> None:
    while True:
        time.sleep(1)
        ensure_running(children)
