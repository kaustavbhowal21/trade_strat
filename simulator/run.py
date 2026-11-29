"""Single-command launcher for the Quant Trading Simulator localhost server."""

from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

SIMULATOR_DIR = Path(__file__).resolve().parent


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for the simulator launcher."""
    parser = argparse.ArgumentParser(
        description="Launch the Quant Trading Simulator localhost web platform."
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host address to bind (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port to bind (default: 8000)",
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable Uvicorn auto-reload for backend development",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the web browser automatically",
    )
    parser.add_argument(
        "--build",
        action="store_true",
        help="Rebuild frontend/dist with npm before starting the server",
    )
    return parser


def _open_browser_when_ready(host: str, port: int, timeout_s: float = 10.0) -> None:
    connect_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{connect_host}:{port}/"
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((connect_host, port), timeout=0.4):
                webbrowser.open(url)
                return
        except OSError:
            time.sleep(0.15)


def _rebuild_frontend() -> None:
    frontend_dir = SIMULATOR_DIR / "frontend"
    npm_exe = "npm.cmd" if sys.platform == "win32" else "npm"
    subprocess.run([npm_exe, "run", "build"], cwd=frontend_dir, check=True)


def main(argv: list[str] | None = None) -> int:
    """Parse CLI options, optionally build frontend, and launch Uvicorn."""
    args = build_arg_parser().parse_args(argv)

    if str(SIMULATOR_DIR) not in sys.path:
        sys.path.insert(0, str(SIMULATOR_DIR))

    if args.build:
        _rebuild_frontend()

    import uvicorn

    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(f"Quant Trading Simulator -> http://{display_host}:{args.port}/")
    print(f"API Swagger Docs        -> http://{display_host}:{args.port}/docs")
    print(f"WebSocket Replay        -> ws://{display_host}:{args.port}/ws/simulate")

    if not args.no_browser:
        threading.Thread(
            target=_open_browser_when_ready,
            args=(args.host, args.port),
            daemon=True,
        ).start()

    uvicorn.run(
        "backend.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        app_dir=str(SIMULATOR_DIR),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
