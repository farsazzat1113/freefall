"""An app-level guard for a restricted session. Not an OS sandbox.

FreeFall drives real windows, so a policy that inspects a window title after the
fact is not a boundary: by then the keystroke has already been posted. This
module is built the other way round. A restricted session may only issue the
small set of *structured* actions below, each of which names its exact target -
an origin and a control, or a fixture and a file - and a dispatcher must call
`RestrictedPolicy.check` before it does anything. Anything the policy does not
recognise is denied, and a target that cannot be resolved is denied: fail
closed, never fail open.

What this is: a guard inside the application, so a restricted session cannot
ask for a shell, a deletion, a shortcut, a process launch, an off-origin
navigation, a blind click or free text.
What this is not: an operating-system sandbox. Code that the application
launches, or a bug in the dispatcher that forgets to call `check`, is outside
its reach. It narrows what the agent can ask for; it does not contain what the
machine can do.
"""

from __future__ import annotations

import posixpath
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Decision:
    """Whether one action may run, and why."""

    allowed: bool
    reason: str


def deny(reason: str) -> Decision:
    return Decision(False, reason)


def allow(reason: str) -> Decision:
    return Decision(True, reason)


# ---------------------------------------------------------------- actions
@dataclass(frozen=True)
class Navigate:
    """Open a URL in the session's browser. Checked before any request."""

    url: str


@dataclass(frozen=True)
class ReadControl:
    """Read one named control on the page of one origin."""

    origin: str
    control: str


@dataclass(frozen=True)
class ListFixture:
    """List the files of a read-only fixture folder."""

    fixture: str


@dataclass(frozen=True)
class ReadFixture:
    """Read one file inside a read-only fixture folder."""

    fixture: str
    name: str


@dataclass(frozen=True)
class Finish:
    """End the session with an answer."""

    text: str


#: Everything a restricted session is never allowed to ask for. Named here so a
#: dispatcher can recognise and refuse them instead of guessing.
FORBIDDEN = (
    "shell",
    "command",
    "delete",
    "write_file",
    "shortcut",
    "key",
    "launch",
    "process",
    "click",
    "type_text",
    "drag",
    "paste",
    "clipboard",
    "upload",
    "download",
    "sign_in",
    "payment",
)


def origin_of(url: str) -> str | None:
    """The exact origin of `url`, or None when it cannot be resolved.

    Only http and https resolve. A URL with user information, a bare host that
    is not equal to an allowed origin, or a non-absolute URL resolves to None,
    and the caller must treat None as a denial.
    """
    if not isinstance(url, str) or not url:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https"):
        return None
    if not parts.hostname:
        return None
    if "@" in (parts.netloc or ""):
        # http://127.0.0.1:8765@evil.example reads as loopback to a human and as
        # evil.example to a browser. Refuse the shape outright.
        return None
    try:
        port = parts.port
    except ValueError:
        # "127.0.0.1:8765.evil.example" is not a port; refuse the shape.
        return None
    host = parts.hostname.lower()
    return f"{parts.scheme}://{host}" + (f":{port}" if port else "")


@dataclass
class RestrictedPolicy:
    """The allowlists of one restricted session."""

    allowed_origins: Iterable[str] = field(default_factory=tuple)
    allowed_controls: Mapping[str, Iterable[str]] = field(default_factory=dict)
    fixtures: Mapping[str, Path] = field(default_factory=dict)
    navigated: str | None = None

    def __post_init__(self) -> None:
        self._origins = {o.rstrip("/").lower() for o in self.allowed_origins}
        self._controls = {
            origin.rstrip("/").lower(): frozenset(names)
            for origin, names in self.allowed_controls.items()
        }
        self._fixtures = {name: Path(path) for name, path in self.fixtures.items()}

    # ------------------------------------------------------------ the check
    def check(self, action: object) -> Decision:
        """Allow or deny one action. Unknown actions are denied."""
        if isinstance(action, Navigate):
            return self._navigate(action)
        if isinstance(action, ReadControl):
            return self._read_control(action)
        if isinstance(action, ListFixture):
            return self._list_fixture(action)
        if isinstance(action, ReadFixture):
            return self._read_fixture(action)
        if isinstance(action, Finish):
            return allow("finishing the session")
        name = type(action).__name__
        return deny(f"{name} is not an action a restricted session may take")

    # ------------------------------------------------------------ browsers
    def _navigate(self, action: Navigate) -> Decision:
        origin = origin_of(action.url)
        if origin is None:
            return deny("the address cannot be resolved to an origin")
        if origin not in self._origins:
            return deny(f"{origin} is not an origin this session may open")
        # The decision is made from the address itself, before any request is
        # issued: an off-origin address never reaches the network.
        self.navigated = origin
        return allow(f"opening {origin}")

    def _read_control(self, action: ReadControl) -> Decision:
        origin = origin_of(action.origin)
        if origin is None:
            return deny("the page origin cannot be resolved")
        if origin not in self._origins:
            return deny(f"{origin} is not an origin this session may read")
        if self.navigated != origin:
            # Fail closed: a page this session never opened is not readable,
            # even when its origin is on the allowlist.
            return deny("the page in front is not the page this session opened")
        allowed = self._controls.get(origin, frozenset())
        if action.control not in allowed:
            return deny(f"control {action.control!r} is not on the allowed list")
        return allow(f"reading {action.control!r} on {origin}")

    # ------------------------------------------------------------ fixtures
    def _fixture_root(self, name: str) -> Path | None:
        root = self._fixtures.get(name)
        if root is None:
            return None
        try:
            return root.resolve(strict=True)
        except OSError:
            return None

    def _list_fixture(self, action: ListFixture) -> Decision:
        root = self._fixture_root(action.fixture)
        if root is None:
            return deny(f"fixture {action.fixture!r} is not defined or does not exist")
        return allow(f"listing {root}")

    def _read_fixture(self, action: ReadFixture) -> Decision:
        root = self._fixture_root(action.fixture)
        if root is None:
            return deny(f"fixture {action.fixture!r} is not defined or does not exist")
        name = str(action.name)
        if not name or name.startswith(("/", "\\")) or ":" in name:
            return deny("a fixture file is named relative to its folder")
        candidate = (root / name).resolve(strict=False)
        try:
            candidate.relative_to(root)
        except ValueError:
            return deny("that path leaves the fixture folder")
        if posixpath.normpath(name).startswith(".."):
            return deny("that path leaves the fixture folder")
        if not candidate.is_file():
            return deny(f"{name} is not a file in the fixture")
        return allow(f"reading {name}")
