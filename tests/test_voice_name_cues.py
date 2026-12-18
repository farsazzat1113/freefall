"""A misheard name is repaired only after an explicit cue, and never guessed.

The false-trigger cases come first: ordinary Arabic sentences, and sentences
that use a cue word without naming anything, must come back untouched and must
not raise a question.
"""

from freefall.audio.cues import clarify, resolve


def test_an_ordinary_sentence_about_books_is_never_touched():
    for text in ("افتح كتب", "اقرأ لي كتاب", "شغّل الكتب", "افتح الموقع"):
        assert resolve(text) == text
        assert clarify(text) is None


def test_a_cue_without_a_name_is_not_a_question():
    # "search the site for books": the word after the cue is a connecting word.
    text = "ابحث في الموقع عن كتب"
    assert resolve(text) == text
    assert clarify(text) is None


def test_a_cue_before_a_garbled_name_repairs_it():
    assert resolve("افتح موقع جيت هاب") == "افتح موقع GitHub"
    assert resolve("ابحث في مستودع فري فول") == "ابحث في مستودع freefall"
    assert resolve("open the site github") == "open the site GitHub"


def test_the_word_for_books_is_not_rewritten_even_after_a_cue():
    text = "افتح موقع كتب"
    assert resolve(text) == text
    question = clarify(text)
    assert question is not None
    assert "كتب" in question


def test_a_cue_before_an_unknown_name_asks_instead_of_guessing():
    text = "افتح موقع سلاكد"
    assert resolve(text) == text
    question = clarify(text)
    assert question is not None
    assert "سلاكد" in question


def test_a_sentence_without_a_cue_is_left_alone():
    text = "اكتب برنامج بايثون يطبع مرحبا بالعالم"
    assert resolve(text) == text
    assert clarify(text) is None


def test_the_repair_keeps_the_rest_of_the_sentence():
    assert resolve("من فضلك افتح موقع جيت هاب وابحث عن freefall") == (
        "من فضلك افتح موقع GitHub وابحث عن freefall"
    )
