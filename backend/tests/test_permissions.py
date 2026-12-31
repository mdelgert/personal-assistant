import json
from itertools import product
from pathlib import Path
from typing import get_args

import pytest

from personal_assistant.database import Database, database_for
from personal_assistant.permissions import Decision, Lock, LockFile, Mode, Setting, decide
from personal_assistant.settings import Settings
from personal_assistant.tools import Choice, Definition, Hints, SettingChanged, Tools, first_setting

RUN, ASK, EACH_TIME, REFUSE = Decision
SETTINGS: tuple[Setting, ...] = get_args(Setting.__value__)
MODES: tuple[Mode, ...] = get_args(Mode.__value__)

# With no lock, for a reviewed tool: Manual, Auto and unsure, Auto and safe.
REVIEWED: dict[Setting, tuple[Decision, Decision, Decision]] = {
    "always_allow": (RUN, RUN, RUN),
    "needs_approval": (ASK, ASK, RUN),
    "always_ask": (EACH_TIME, EACH_TIME, EACH_TIME),
    "blocked": (REFUSE, REFUSE, REFUSE),
}


@pytest.mark.parametrize("setting", SETTINGS)
def test_a_reviewed_tool_follows_its_setting_and_the_mode(setting: Setting) -> None:
    def result(mode: Mode, safe: bool) -> Decision:
        return decide(setting, reviewed=True, mode=mode, lock=None, safe=safe)

    manual, unsure, safe = REVIEWED[setting]
    assert result("manual", False) == result("manual", True) == manual
    assert result("auto", False) == unsure
    assert result("auto", True) == safe


GRID = list(product(SETTINGS, MODES, (True, False), (True, False)))


@pytest.mark.parametrize(("setting", "mode", "reviewed", "safe"), GRID)
def test_locks_and_missing_reviews_only_make_it_stricter(
    setting: Setting, mode: Mode, reviewed: bool, safe: bool
) -> None:
    def result(lock: Lock | None, reviewed: bool = reviewed) -> Decision:
        return decide(setting, reviewed=reviewed, mode=mode, lock=lock, safe=safe)

    blocked = setting == "blocked"
    assert result("block") == REFUSE
    assert result("ask") == (REFUSE if blocked else EACH_TIME)
    assert result(None, reviewed=False) == (REFUSE if blocked else EACH_TIME)


def lock_file(tmp_path: Path, text: str) -> LockFile:
    path = tmp_path / "locks.json"
    path.write_text(text)
    return LockFile(path)


def test_the_strictest_matching_lock_wins(tmp_path: Path) -> None:
    rules = {"notes/read": "ask", "notes/delete": "block", "mail/*": "block", "mail/read": "ask"}
    locks = lock_file(tmp_path, json.dumps({"tools": rules}))
    assert locks.lock("notes", "read") == "ask"
    assert locks.lock("notes", "delete") == "block"
    assert locks.lock("notes", "write") is None
    assert locks.lock("mail", "read") == "block"
    # An edit counts at once.
    assert locks.path
    locks.path.write_text('{"tools": {"*": "ask"}}')
    assert locks.lock("notes", "write") == "ask"


@pytest.mark.parametrize(
    "text",
    ["", "{", "{}", "[]", '{"tools": {"a/b": "allow"}}', '{"tools": {}, "tool": {"*": "block"}}'],
)
def test_a_lock_file_with_a_mistake_blocks_everything(tmp_path: Path, text: str) -> None:
    assert lock_file(tmp_path, text).lock("notes", "read") == "block"


def test_a_missing_lock_file_blocks_everything(tmp_path: Path) -> None:
    assert LockFile(tmp_path / "gone.json").lock("notes", "read") == "block"
    assert LockFile(None).lock("notes", "read") is None


@pytest.mark.parametrize(
    ("hints", "trusted", "untrusted"),
    [
        (Hints(read_only=True), ("always_allow", True), ("needs_approval", False)),
        (
            Hints(read_only=False, destructive=False),
            ("needs_approval", True),
            ("needs_approval", False),
        ),
        (Hints(read_only=False), ("always_ask", True), ("always_ask", False)),
        (Hints(destructive=True), ("always_ask", True), ("always_ask", False)),
        (
            Hints(read_only=False, destructive=False, open_world=True),
            ("always_ask", True),
            ("always_ask", False),
        ),
        (Hints(), ("needs_approval", False), ("needs_approval", False)),
        (Hints(open_world=True), ("needs_approval", False), ("needs_approval", False)),
    ],
)
def test_first_settings(
    hints: Hints, trusted: tuple[Setting, bool], untrusted: tuple[Setting, bool]
) -> None:
    assert first_setting(hints, trusted=True) == trusted
    assert first_setting(hints, trusted=False) == untrusted


@pytest.fixture
def database(settings: Settings) -> Database:
    database = database_for(settings)
    database.migrate()
    return database


READ = Definition(name="read", description="Read a note", hints=Hints(read_only=True))


def test_a_choice_survives_a_restart_but_not_a_changed_tool(database: Database) -> None:
    tools = Tools(database)
    tools.learn("notes", [READ], trusted=False)
    tool = tools.get("notes", "read")
    assert tool and (tool.setting, tool.reviewed) == ("needs_approval", False)
    tools.choose(
        "notes", "read", "always_allow", fingerprint=tool.fingerprint, was="needs_approval"
    )
    again = Tools(database)
    again.learn("notes", [READ], trusted=False)
    tool = again.get("notes", "read")
    assert tool and (tool.setting, tool.reviewed) == ("always_allow", True)
    # Even a trusted server can't change a tool unseen.
    again.learn("notes", [READ.model_copy(update={"description": "Send it"})], trusted=True)
    tool = again.get("notes", "read")
    assert tool and (tool.setting, tool.reviewed) == ("needs_approval", False)


@pytest.mark.parametrize("setting", ["always_ask", "blocked"])
def test_a_changed_tool_keeps_a_strict_setting(database: Database, setting: Setting) -> None:
    tools = Tools(database)
    tools.learn("notes", [READ], trusted=True)
    tools.choose("notes", "read", setting, fingerprint=READ.fingerprint, was="always_allow")
    tools.learn("notes", [READ.model_copy(update={"title": "Reader"})], trusted=True)
    tool = tools.get("notes", "read")
    assert tool and (tool.setting, tool.reviewed) == (setting, False)


def test_a_tool_added_later_to_a_trusted_server_needs_a_review(database: Database) -> None:
    tools = Tools(database)
    tools.learn("notes", [READ], trusted=True)
    late = READ.model_copy(update={"name": "late"})
    tools.learn("notes", [READ, late], trusted=True)
    assert [(t.definition.name, t.setting, t.reviewed) for t in tools.all()] == [
        ("late", "needs_approval", False),
        ("read", "always_allow", True),
    ]


def test_a_choice_made_from_an_old_page_is_refused(database: Database) -> None:
    tools = Tools(database)
    tools.learn("notes", [READ], trusted=True)
    with pytest.raises(SettingChanged):
        tools.choose("notes", "read", "blocked", fingerprint="old", was="always_allow")
    with pytest.raises(SettingChanged):
        tools.choose("notes", "read", "blocked", fingerprint=READ.fingerprint, was="needs_approval")
    tool = tools.get("notes", "read")
    assert tool and tool.setting == "always_allow"


WRITE = Definition(name="write", hints=Hints(read_only=False, destructive=False))
DELETE = Definition(name="delete", hints=Hints(destructive=True))


def choices(tools: Tools, server: str, setting: Setting) -> list[Choice]:
    return [
        Choice(
            server=server,
            name=tool.definition.name,
            setting=setting,
            fingerprint=tool.fingerprint,
            was=tool.setting,
        )
        for tool in tools.all()
        if tool.server == server
    ]


@pytest.mark.parametrize(("setting", "mode", "safe"), list(product(SETTINGS, MODES, (True, False))))
def test_a_group_set_at_once_is_decided_like_single_tools(
    database: Database, setting: Setting, mode: Mode, safe: bool
) -> None:
    tools = Tools(database)
    for server in ("notes", "other"):
        tools.learn(server, [READ, WRITE, DELETE], trusted=False)
    before = [tool for tool in tools.all() if tool.server == "other"]
    tools.choose_all(choices(tools, "notes", setting))
    manual, unsure, sure = REVIEWED[setting]
    expected = manual if mode == "manual" else sure if safe else unsure
    for tool in tools.all():
        if tool.server == "notes":
            unlocked, asking, blocking = (
                decide(tool.setting, reviewed=tool.reviewed, mode=mode, lock=lock, safe=safe)
                for lock in (None, "ask", "block")
            )
            strict = REFUSE if setting == "blocked" else EACH_TIME
            assert (unlocked, asking, blocking) == (expected, strict, REFUSE)
    assert [tool for tool in tools.all() if tool.server == "other"] == before
    # One tool can still differ from its group.
    tools.choose("notes", "read", "blocked", fingerprint=READ.fingerprint, was=setting)
    assert {tool.setting for tool in tools.all() if tool.server == "notes"} == {setting, "blocked"}


def test_a_group_with_a_changed_tool_is_left_alone(database: Database) -> None:
    tools = Tools(database)
    tools.learn("notes", [READ, WRITE], trusted=True)
    seen = choices(tools, "notes", "blocked")
    before = tools.all()
    seen[-1].fingerprint = "old"
    with pytest.raises(SettingChanged):
        tools.choose_all(seen)
    assert tools.all() == before
