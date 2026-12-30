import pytest

from personal_assistant.speech import spoken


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
