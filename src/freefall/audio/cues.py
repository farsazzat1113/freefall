"""Explicit-cue repair for names the on-device speech model mishears.

whisper:small, asked for Arabic, does not know product names. "افتح GitHub"
came back as "افتح كتب" (books) and "جيت هاب عن freefall" as "جيتها بعمل 3 فول"
(beans); the planner then acted on a sentence about books or beans. The planner
was right, the sentence was wrong.

Two rules, both narrow:

1. A name is repaired only when a cue word (موقع, مستودع, صفحة, site, repo)
   sits immediately before it, and only for forms that are not ordinary Arabic
   words. "كتب" is left alone even after a cue, because it means books; a cue
   followed by a word this module does not know produces a question instead of
   an action (see `clarify`). Nothing here guesses.
2. Nothing else in the sentence is touched.
"""

from __future__ import annotations

import re

# Words that mean "a name follows", in Arabic and in English.
CUES = (
    "موقع",
    "الموقع",
    "مواقع",
    "مستودع",
    "المستودع",
    "صفحة",
    "الصفحة",
    "سايت",
    "site",
    "repo",
    "repository",
    "website",
)

# Forms the speech model produces for names the app is used with. Only forms
# that are not ordinary Arabic words belong here: a real word keeps its
# meaning, and a cue before it asks instead (see `clarify`).
NAMES: dict[str, tuple[str, ...]] = {
    "GitHub": ("جيت هاب", "جيتهاب", "جيتهب", "جيت هب", "جيتها ب", "github"),
    "freefall": ("فري فول", "فريفول", "فريڤول", "فري فايل", "فريڤال", "فريفال", "freefall"),
}

# Words that may follow a cue without being a name: "ابحث في الموقع عن كتب"
# must not turn into a question.
STOPWORDS = frozenset(
    {
        "عن",
        "في",
        "من",
        "على",
        "الى",
        "إلى",
        "مع",
        "ثم",
        "او",
        "أو",
        "كل",
        "هذا",
        "هذه",
        "ذلك",
        "اللي",
        "ال",
        "the",
        "a",
        "an",
        "and",
        "or",
        "of",
        "for",
        "to",
        "in",
        "on",
    }
)

_DIACRITICS = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670\u0640]")
_WS = re.compile(r"\s+")
_TRIM = ".,!?،؛:()[]\"'«»"
_TOKEN = re.compile(r"\S+")


def _plain(text: str) -> str:
    """Lowercase, drop Arabic diacritics and collapse whitespace."""
    return _WS.sub(" ", _DIACRITICS.sub("", text or "")).strip().lower()


def _word(text: str) -> str:
    return _plain(text).strip(_TRIM)


_CUE_WORDS = frozenset(_word(c) for c in CUES)
_VARIANTS = sorted(
    (
        (tuple(_word(part) for part in _WS.split(_word(form))), canonical)
        for canonical, forms in NAMES.items()
        for form in forms
    ),
    key=lambda pair: -len(pair[0]),
)


def _tokens(text: str) -> list[re.Match[str]]:
    return list(_TOKEN.finditer(text or ""))


def _matches_at(tokens: list[re.Match[str]], index: int, words: tuple[str, ...]) -> bool:
    if index + len(words) > len(tokens):
        return False
    return all(_word(tokens[index + offset].group(0)) == words[offset] for offset in range(len(words)))


def resolve(text: str) -> str:
    """Repair a misheard name that follows an explicit cue word."""
    if not text:
        return text or ""
    tokens = _tokens(text)
    out: list[str] = []
    position = 0
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if _word(token.group(0)) in _CUE_WORDS:
            for words, canonical in _VARIANTS:
                if _matches_at(tokens, index + 1, words):
                    out.append(text[position : token.end()])
                    out.append(" " + canonical)
                    position = tokens[index + len(words)].end()
                    index += len(words) + 1
                    break
            else:
                index += 1
            continue
        index += 1
    out.append(text[position:])
    return "".join(out)


def clarify(text: str) -> str | None:
    """A question to ask when a cue is followed by a name we do not know.

    None means the sentence needs no clarification: no cue, or the word after
    the cue is a known name, an ordinary connecting word, or a number.
    """
    tokens = _tokens(text or "")
    for index, token in enumerate(tokens):
        if _word(token.group(0)) not in _CUE_WORDS:
            continue
        if index + 1 >= len(tokens):
            continue
        following = tokens[index + 1].group(0)
        word = _word(following)
        if not word or word in STOPWORDS:
            continue
        if any(_matches_at(tokens, index + 1, words) for words, _ in _VARIANTS):
            continue
        if any(ch.isdigit() for ch in word):
            continue
        return f"أي موقع تقصد بـ «{following}»؟"
    return None
