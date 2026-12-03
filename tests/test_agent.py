import logging

from prompt_dlp.agent import PASTE_ORIGINAL_SECONDS, REPASTE_WITHIN_SECONDS, UNDO_WITHIN_SECONDS, Agent
from prompt_dlp.platform.base import Window
from prompt_dlp.targets import TargetList

CLAUDE = Window("claude.exe", "Claude")
NOTEPAD = Window("notepad.exe", "notes - Notepad")
SECRET_PASTE = "PAN AKMPR4821K and key AKIAQ3EGXPLM7RTZ5W4B"


class FakePlatform:
    def __init__(self, clipboard=None, address=None):
        self.clipboard = clipboard
        self.address = address
        self.pasted: list[str] = []
        self.written: list[str] = []
        self.notices: list[str] = []

    def read_text(self):
        return self.clipboard

    def paste_unchanged(self):
        self.pasted.append(self.clipboard)

    def paste_redacted(self, text):
        self.pasted.append(text)
        return True

    def write_text(self, text):
        self.written.append(text)

    def notify(self, message):
        self.notices.append(message)

    def active_address(self, window):
        return self.address

    def missing_permissions(self):
        return []


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def make(clipboard=None, clock=None):
    platform = FakePlatform(clipboard)
    return Agent(platform, TargetList.load(), clock=clock or Clock()), platform


def test_target_paste_with_findings_is_redacted_and_noticed():
    agent, platform = make(SECRET_PASTE)
    result = agent.on_paste(CLAUDE)
    assert result.action == "redacted"
    assert platform.pasted == ["PAN <PAN_1> and key <AWS_KEY_1>"]
    assert platform.notices[0].startswith("Redacted 2: ")


def test_clean_paste_goes_through_untouched():
    agent, platform = make("just a question about SQL joins")
    assert agent.on_paste(CLAUDE).action == "unchanged"
    assert platform.pasted == ["just a question about SQL joins"]
    assert platform.notices == []


def test_hook_check_ignores_non_targets_and_respects_pause():
    agent, _ = make()
    assert agent.target_for(NOTEPAD) is None
    assert agent.target_for(CLAUDE) == "Claude Desktop"
    agent.set_paused(True)
    assert agent.target_for(CLAUDE) is None


def test_paste_original_once_applies_to_one_paste_within_the_window():
    clock = Clock()
    agent, platform = make(SECRET_PASTE, clock)
    agent.paste_original_once()
    assert agent.on_paste(CLAUDE).action == "original"
    assert platform.pasted == [SECRET_PASTE]
    assert agent.on_paste(CLAUDE).action == "redacted"


def test_paste_original_expires():
    clock = Clock()
    agent, _ = make(SECRET_PASTE, clock)
    agent.paste_original_once()
    clock.now = PASTE_ORIGINAL_SECONDS + 1
    assert agent.on_paste(CLAUDE).action == "redacted"


def test_copy_out_restores_personal_data_and_keeps_secrets():
    agent, platform = make(SECRET_PASTE)
    agent.on_paste(CLAUDE)
    assert agent.on_copy(CLAUDE, "Your PAN <PAN_1>; rotate <AWS_KEY_1>.") == 1
    assert platform.written == ["Your PAN AKMPR4821K; rotate <AWS_KEY_1>."]
    assert "1 secret placeholder kept" in platform.notices[-1]


def test_copy_from_a_non_target_is_ignored():
    agent, platform = make(SECRET_PASTE)
    agent.on_paste(CLAUDE)
    assert agent.on_copy(NOTEPAD, "<PAN_1>") == 0
    assert platform.written == []


def test_log_never_contains_pasted_values(caplog):
    agent, _ = make(SECRET_PASTE)
    with caplog.at_level(logging.INFO, logger="prompt_dlp"):
        agent.on_paste(CLAUDE)
        agent.on_copy(CLAUDE, "<PAN_1>")
    assert caplog.records
    assert "AKMPR4821K" not in caplog.text and "AKIAQ3EGXPLM7RTZ5W4B" not in caplog.text


def test_a_paste_the_app_never_read_is_reported_not_claimed():
    agent, platform = make(SECRET_PASTE)
    platform.paste_redacted = lambda text: False
    agent.on_paste(CLAUDE)
    assert platform.notices == ["The paste did not go through to Claude Desktop. Press Ctrl+V again."]


COMET = Window("comet.exe", "Google Keep", handle=42)


def test_address_browser_on_an_ai_tab_is_redacted():
    agent, platform = make(SECRET_PASTE)
    platform.address = "chatgpt.com"
    assert agent.target_for(COMET) is not None
    result = agent.on_paste(COMET)
    assert (result.action, result.target) == ("redacted", "ChatGPT in a browser")


def test_address_browser_on_another_tab_pastes_unchanged():
    agent, platform = make(SECRET_PASTE)
    platform.address = "keep.google.com"
    assert agent.on_paste(COMET).action == "not a target"
    assert platform.pasted == [SECRET_PASTE]
    assert platform.notices == []


def test_unreadable_address_falls_back_to_the_title():
    agent, platform = make(SECRET_PASTE)
    platform.address = None
    assert agent.on_paste(Window("comet.exe", "ChatGPT")).action == "redacted"
    assert agent.on_paste(COMET).action == "not a target"


def test_copy_out_of_an_address_browser_uses_the_address():
    agent, platform = make(SECRET_PASTE)
    platform.address = "chatgpt.com"
    agent.on_paste(COMET)
    assert agent.on_copy(COMET, "PAN <PAN_1>") == 1
    platform.address = "keep.google.com"
    assert agent.on_copy(COMET, "PAN <PAN_1>") == 0


def test_undo_then_paste_same_text_gives_the_original_once():
    clock = Clock()
    agent, platform = make(SECRET_PASTE, clock)
    agent.on_paste(CLAUDE)
    assert "press Ctrl+Z, then Ctrl+V" in platform.notices[0]
    clock.now = 5
    agent.on_undo(CLAUDE)
    clock.now = 8
    assert agent.on_paste(CLAUDE).action == "original"
    assert platform.pasted[-1] == SECRET_PASTE
    assert agent.on_paste(CLAUDE).action == "redacted"  # once only


def test_undo_then_paste_of_different_text_is_still_redacted():
    agent, platform = make(SECRET_PASTE)
    agent.on_paste(CLAUDE)
    agent.on_undo(CLAUDE)
    platform.clipboard = "new: AKMPR4821K is someone else's PAN"
    assert agent.on_paste(CLAUDE).action == "redacted"


def test_undo_in_another_app_does_not_arm_the_original():
    agent, _ = make(SECRET_PASTE)
    agent.on_paste(CLAUDE)
    agent.on_undo(Window("chatgpt.exe", "ChatGPT"))
    assert agent.on_paste(CLAUDE).action == "redacted"


def test_undo_or_repaste_too_late_is_redacted():
    clock = Clock()
    agent, _ = make(SECRET_PASTE, clock)
    agent.on_paste(CLAUDE)
    clock.now = UNDO_WITHIN_SECONDS + 1
    agent.on_undo(CLAUDE)
    assert agent.on_paste(CLAUDE).action == "redacted"
    agent.on_undo(CLAUDE)
    clock.now += REPASTE_WITHIN_SECONDS + 1
    assert agent.on_paste(CLAUDE).action == "redacted"


def test_notices_name_the_platform_keys():
    agent, platform = make(SECRET_PASTE)
    platform.shortcuts = ("Cmd+Z", "Cmd+V")
    agent = type(agent)(platform, agent.targets)
    agent.on_paste(CLAUDE)
    assert "press Cmd+Z, then Cmd+V" in platform.notices[0]
