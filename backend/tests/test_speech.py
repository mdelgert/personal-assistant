import pytest

from personal_assistant.aloud import CODE, TABLE, Script, aloud, spoken
from personal_assistant.speech import Pronunciation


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


RICH = """Here is an **example**:

```python
from fastapi import FastAPI

app = FastAPI()  # Run it. Then stop.
```

Run it with `uvicorn main:app`. See [the guide](https://a.test/x).

| Path | Answer |
| --- | --- |
| / | Hello. You are here. |

1. ~~~sh
   echo ```hi```
   ~~~
- first, *slowly*
- second
"""
RICH_SPOKEN = [
    "Here is an example:",
    CODE,
    "Run it with uvicorn main:app.",
    "See the guide.",
    TABLE,
    CODE,
    "first, slowly",
    "second",
]


def test_code_and_tables_are_not_read_aloud() -> None:
    assert list(aloud(RICH)) == RICH_SPOKEN


@pytest.mark.parametrize("size", [1, 2, 3, 7, 40])
def test_a_reply_says_the_same_while_it_is_written(size: int) -> None:
    script, said = Script(), list[str]()
    for start in range(0, len(RICH) + size, size):
        script.text += RICH[start : start + size]
        while sentence := script.next(done=start + size >= len(RICH) + size):
            said += [sentence.words] if sentence.words else []
    assert said == RICH_SPOKEN
    assert script.at == len(RICH)


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("```\nnever closed. Not at all.", [CODE]),
        ("```` md\n```\ninside\n```\n````\nAfter.", [CODE, "After."]),
        ("```one line``` is code.", ["one line is code."]),
        ("| a |\n| b |\n\n| c |\nAfter.", [TABLE, TABLE, "After."]),
        ("Either | or.", ["Either or."]),
    ],
)
def test_where_code_and_tables_end(written: str, said: list[str]) -> None:
    assert list(aloud(written)) == said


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
