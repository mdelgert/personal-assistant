import pytest

from personal_assistant.speech import Pronunciation, spoken


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("**Milk** and `eggs`.", "Milk and eggs."),
        ("- first\n", "first"),
        ("## A heading\n", "A heading"),
        ("See [the guide](https://a.test/x).", "See the guide."),
        ("It is at https://www.a.test/long/path?x=1", "It is at a.test"),
        ("---\n", ""),
        ("| --- | --- |\n", ""),
        ("5 - 3 is 2.", "5 - 3 is 2."),
    ],
)
def test_marks_are_not_read_aloud(written: str, said: str) -> None:
    assert spoken(written) == said


def test_marks_stay_and_accents_do_not_mix(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: object, **__: object) -> str:
        raise AssertionError("the server can't run code from a temporary folder")

    monkeypatch.setattr("tempfile.mkdtemp", refuse)
    pronunciation = Pronunciation()
    american = pronunciation.sounds("Park the car, please.", "en-us")
    assert american.endswith(".") and ", " in american
    assert pronunciation.sounds("Park the car, please.", "en-gb") != american
    assert pronunciation.sounds("Park the car, please.", "en-us") == american


@pytest.mark.parametrize("text", ["Version 3.5", "at 5:30 today", "Dr. Alvarez"])
def test_marks_inside_a_phrase_do_not_pause(text: str) -> None:
    assert not set(".:") & set(Pronunciation().sounds(text, "en-us"))
