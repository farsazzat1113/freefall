"""Freefall in one file.

Double-click the exe and it: prints the planner check, asks the one question
the Windows client needs before it may look at the screen, puts the floating
icon on screen, opens the microphone, and asks for a task. Nothing is
installed, no Python is needed, no config file has to be written, and no
separate window has to be opened.

The exe is also its own helper. `--serve` runs the brain, `--check` prints the
planner check and exits, `--cli <part>` runs any part of Freefall as its own
process (a frozen build has no `python -m freefall`), and `--no-voice` starts
everything except the microphone session.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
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
    # Hearing him needs a speech-to-text service, and the built-in default is
    # OpenAI's, which would ask for a second key he does not have. The key in
    # this exe can transcribe too, so the voice session uses the same one.
    if os.environ.get("GEMINI_API_KEY") and not os.environ.get("FREEFALL_STT"):
        os.environ["FREEFALL_STT"] = "gemini:gemini-3.5-flash-lite"
    # It answers out loud with the voice Windows already has, so a reply is
    # heard and not only drawn on the screen.
    os.environ.setdefault("FREEFALL_SPEAK", "1")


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


def consent_file() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "Freefall" / "consent.txt"


def allowed() -> bool:
    """The one yes the Windows client needs before its first screen frame.

    The client refuses to send a frame until someone accepts the services it
    names, and with no console it has nobody to ask, so it stops silently.
    That is the whole reason a task looked like nothing happening. The yes is
    asked once, here, where the person can see it, and remembered after that.
    """
    mark = consent_file()
    if mark.exists():
        return True
    print("Freefall sees your screen and hears you, and sends that to Google (the planner)")
    print("so it can answer. Nothing is sent anywhere else.")
    try:
        answer = input("Type yes to allow that, or press Enter to quit: ").strip().lower()
    except EOFError:
        answer = ""
    if answer not in ("yes", "y"):
        print("Not allowed, so nothing was sent.")
        return False
    try:
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.write_text("yes\n", encoding="utf-8")
    except OSError:
        pass
    return True


def agent_log() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_STATE_HOME") or str(Path.home())
    return Path(base) / "freefall" / "agent.log"


def follow_agent(path: Path) -> None:
    """Print the agent's own log here, so the console is where failures show.

    The always-on agent runs without a window and writes to a file. Without
    this, a red icon would be the only sign of a problem, which is exactly the
    silence this build exists to end.
    """
    pos = 0
    while True:
        try:
            if path.exists():
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    f.seek(pos)
                    chunk = f.read()
                    pos = f.tell()
                if chunk:
                    for line in chunk.splitlines():
                        print(f"agent: {line}")
                    sys.stdout.flush()
        except OSError:
            pass
        time.sleep(1.0)


def start_agent() -> subprocess.Popen | None:
    """The icon and the voice session, as a child of this exe."""
    try:
        proc = subprocess.Popen([sys.executable, "--cli", "agent"])
    except OSError as exc:
        print(f"agent: did not start ({exc})")
        return None
    threading.Thread(target=follow_agent, args=(agent_log(),), daemon=True).start()
    return proc


def run_log() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "freefall" / "run.log"


def say(line: str) -> None:
    """Print a line, and keep it in a file in case the console goes away.

    The Windows client can take the console with it when it stops; when that
    happens a print raises and the words are lost. The file keeps them.
    """
    try:
        print(line)
    except Exception:  # noqa: BLE001 - a dead console must not stop the run
        pass
    try:
        path = run_log()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")
    except OSError:
        pass


def run_task(task: str) -> int:
    client = client_path()
    if client is None:
        say("freefall: the client is not in this build")
        return 1
    say(f"task: {task}")
    try:
        code = subprocess.call([str(client), "--yes", "--text", task])
    except BaseException as exc:  # noqa: BLE001 - say what happened, never go quiet
        say(f"client could not run: {exc!r}")
        return 1
    say(f"client exit: {code}")
    if code != 0:
        say("The lines above are what the client said. Nothing else ran.")
    return code


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - an older stream is fine
        pass
    load_key()
    if args[:1] == ["--cli"]:
        from .cli import main as cli_main

        return cli_main(args[1:])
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
    if not allowed():
        print("Press Enter to close.")
        try:
            input()
        except EOFError:
            pass
        return 1
    brain = start_brain()
    agent = None
    if "--no-voice" not in args:
        agent = start_agent()
        print("icon: the floating icon is on screen; talk to it, or type a task below.")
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
    except BaseException as exc:  # noqa: BLE001 - a crash must say so, not vanish
        import traceback

        say("Freefall stopped: " + repr(exc))
        for line in traceback.format_exc().splitlines():
            say("  " + line)
    finally:
        for child in (agent, brain):
            if child is not None:
                try:
                    child.terminate()
                except OSError:
                    pass
    return 0
