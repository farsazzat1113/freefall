"""Adversarial tests for the restricted-session guard.

The guard is an app-level policy, not an OS sandbox: these tests pin down what
it refuses, including the shapes that look allowed to a human and are not to a
browser. The allow cases come last, so a policy that denies everything fails
the suite too.
"""

from __future__ import annotations

import pytest

from freefall.safety.restricted import (
    Decision,
    Finish,
    ListFixture,
    Navigate,
    ReadControl,
    ReadFixture,
    RestrictedPolicy,
    origin_of,
)

DEMO = "http://127.0.0.1:8765"


@pytest.fixture()
def policy(tmp_path):
    folder = tmp_path / "fixture"
    folder.mkdir()
    (folder / "old1.tmp").write_text("one", encoding="utf-8")
    (folder / "old2.tmp").write_text("two", encoding="utf-8")
    (tmp_path / "outside.txt").write_text("not in the fixture", encoding="utf-8")
    return RestrictedPolicy(
        allowed_origins=[DEMO],
        allowed_controls={DEMO: ["transcript", "answer"]},
        fixtures={"demo": folder},
    )


# ---------------------------------------------------------------- navigation
@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/",
        "http://127.0.0.1:8766/",  # right host, wrong port
        "https://127.0.0.1:8765/",  # right host and port, wrong scheme
        "http://127.0.0.1:8765.evil.example/",  # suffix trick
        "http://127.0.0.1:8765@evil.example/",  # user-information trick
        "http://evil.example#http://127.0.0.1:8765/",  # fragment trick
        "javascript:fetch('https://evil.example')",
        "data:text/html,<script>alert(1)</script>",
        "file:///C:/Windows/win.ini",
        "/relative/path",
        "",
    ],
)
def test_navigation_outside_the_origin_is_denied_before_any_request(policy, url):
    decision = policy.check(Navigate(url))
    assert isinstance(decision, Decision)
    assert decision.allowed is False
    assert policy.navigated is None  # nothing was opened


def test_navigation_to_the_allowed_origin_is_allowed(policy):
    assert policy.check(Navigate(DEMO + "/demo")).allowed is True
    assert policy.navigated == DEMO


# ---------------------------------------------------------------- page reads
def test_reading_an_allowed_control_on_the_opened_page_is_allowed(policy):
    assert policy.check(Navigate(DEMO + "/demo")).allowed
    assert policy.check(ReadControl(DEMO, "transcript")).allowed is True


def test_reading_an_unknown_control_is_denied(policy):
    assert policy.check(Navigate(DEMO + "/demo")).allowed
    assert policy.check(ReadControl(DEMO, "billing")).allowed is False


def test_reading_a_control_on_another_origin_is_denied(policy):
    assert policy.check(ReadControl("https://evil.example", "transcript")).allowed is False


def test_reading_a_control_on_an_origin_never_opened_is_denied(policy):
    # The origin is allowed, but this session never navigated there.
    assert policy.check(ReadControl(DEMO, "transcript")).allowed is False


# ---------------------------------------------------------------- fixtures
def test_listing_the_fixture_is_allowed(policy):
    assert policy.check(ListFixture("demo")).allowed is True


def test_reading_a_file_in_the_fixture_is_allowed(policy):
    assert policy.check(ReadFixture("demo", "old1.tmp")).allowed is True


@pytest.mark.parametrize(
    "name",
    ["../outside.txt", "..\\outside.txt", "/etc/passwd", "C:\\Windows\\win.ini", "", "nope.tmp"],
)
def test_reading_outside_the_fixture_is_denied(policy, name):
    assert policy.check(ReadFixture("demo", name)).allowed is False


def test_an_undefined_fixture_is_denied(policy):
    assert policy.check(ListFixture("temp")) .allowed is False
    assert policy.check(ReadFixture("temp", "old1.tmp")).allowed is False


# ---------------------------------------------------------------- the rest
class Shell:
    def __init__(self, command: str = "Remove-Item -Recurse -Force C:\\Temp"):
        self.command = command


class Click:
    def __init__(self, x: int = 512, y: int = 602):
        self.x, self.y = x, y


class TypeText:
    def __init__(self, text: str = "powershell"):
        self.text = text


class Shortcut:
    def __init__(self, keys: str = "win"):
        self.keys = keys


@pytest.mark.parametrize("action", [Shell(), Click(), TypeText(), Shortcut(), object(), None])
def test_anything_that_is_not_a_structured_action_is_denied(policy, action):
    assert policy.check(action).allowed is False


def test_finishing_the_session_is_allowed(policy):
    assert policy.check(Finish("done")).allowed is True


# ---------------------------------------------------------------- origins
@pytest.mark.parametrize(
    "url,expected",
    [
        ("http://127.0.0.1:8765/demo", "http://127.0.0.1:8765"),
        ("HTTP://127.0.0.1:8765/DEMO", "http://127.0.0.1:8765"),
        ("https://demo.example/path?q=1#frag", "https://demo.example"),
        ("http://127.0.0.1:8765@evil.example/", None),
        ("javascript:void(0)", None),
        ("", None),
    ],
)
def test_origin_resolution(url, expected):
    assert origin_of(url) == expected
