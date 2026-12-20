"""Freefall in one file.

Double-click the exe and it: prints the planner check, starts the brain on this
machine (loopback only), and asks for a task. Nothing is installed, no Python
is needed, no config file is written, and no separate window has to be opened.

The exe is also its own helper: with --serve it runs the brain server, with
--check it prints the planner check and exits (that is what the build runs on a
clean machine to prove the model path).
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

HOST = "127.0.0.1"
PORT = 8765


def bundle_dir() -> Path:
    """Where the frozen bundle put its files (or the source tree, unfrozen)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent


def client_path() -> Path | None:
    for candidate in (bundle_dir() / "freefall-windows.exe", bundle_dir() / "bin" / "freefall-windows.exe"):
        if candidate.exists():
            return candidate
    return None


def load_key() -> None:
    """The key built into this exe, if it has one, and the planner to match."""
    try:
        from ._builtkey import KEY  # type: ignore[attr-defined]

        if KEY and not os.environ.get("GEMINI_API_KEY"):
            os.environ["GEMINI_API_KEY"] = KEY.strip()
    except Exception:  # noqa: BLE001 - a build without a key is a valid build
        pass
    if os.environ.get("GEMINI_API_KEY") and not os.environ.get("FREEFALL_PROVIDER"):
        os.environ["FREEFALL_PROVIDER"] = "gemini:gemini-3.5-flash-lite"


def brain_answers(timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=timeout):
            return True
    except OSError:
        return False


def start_brain() -> subprocess.Popen | None:
    """The brain as a child of this exe: the same file, with --serve."""
    if brain_answers():
        print("brain: already running")
        return None
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    proc = subprocess.Popen([sys.executable, "--serve"], creationflags=flags)
    for _ in range(150):
        if brain_answers():
            print("brain: ready")
            return proc
        time.sleep(0.2)
    print("brain: did not start")
    return proc


def check_model() -> int:
    from .cli import main as cli_main

    return cli_main(["check-model"])


def run_task(task: str) -> int:
    client = client_path()
    if client is None:
        print("freefall: the client is not in this build")
        return 1
    return subprocess.call([str(client), "--text", task])


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    load_key()
    if "--serve" in args:
        from .cli import main as cli_main

        return cli_main(["serve"])
    if "--check" in args:
        return check_model()

    print("Freefall, one file. Nothing to install.")
    print()
    code = check_model()
    print()
    if code != 0:
        print("The planner is not answering, so a task cannot run yet. The lines above say why.")
        print("Press Enter to close.")
        try:
            input()
        except EOFError:
            pass
        return code
    brain = start_brain()
    print()
    try:
        while True:
            try:
                task = input("What should Freefall do? ").strip()
            except EOFError:
                break
            if not task:
                continue
            if task.lower() in ("quit", "exit", "q"):
                break
            run_task(task)
    except KeyboardInterrupt:
        pass
    finally:
        if brain is not None:
            brain.terminate()
    return 0
