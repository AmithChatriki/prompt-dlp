import pytest

from prompt_dlp.platform.base import Window
from prompt_dlp.targets import TargetList

TARGETS = TargetList.load()


@pytest.mark.parametrize(
    "process, title, expected",
    [
        ("Claude.exe", "Claude", "Claude Desktop"),
        ("ChatGPT.exe", "ChatGPT", "ChatGPT Desktop"),
        ("chrome.exe", "Fix my parser - Claude - Google Chrome", "Claude in a browser"),
        ("msedge.exe", "ChatGPT - Microsoft Edge", "ChatGPT in a browser"),
        ("firefox.exe", "Gemini — Mozilla Firefox", "Gemini in a browser"),
        ("comet.exe", "Google Gemini - Comet", "Gemini in a browser"),
    ],
)
def test_ai_apps_are_targets(process, title, expected):
    assert TARGETS.match(Window(process, title)) == expected


@pytest.mark.parametrize(
    "process, title",
    [
        ("notepad.exe", "Claude notes.txt - Notepad"),
        ("code.exe", "settings.py - Visual Studio Code"),
        ("windowsterminal.exe", "ChatGPT"),
        ("chrome.exe", "Inbox (3) - Gmail - Google Chrome"),
        ("chrome.exe", "Claudette's bakery - Google Chrome"),
        ("comet.exe", "Google Keep"),
    ],
)
def test_other_windows_are_not(process, title):
    assert TARGETS.match(Window(process, title)) is None


def test_address_browser_is_matched_on_the_tab_address_not_the_title():
    comet = Window("comet.exe", "Google Keep")
    assert TARGETS.candidate(comet) is not None  # the hook holds the paste back to check
    assert TARGETS.match(comet, "chatgpt.com") == "ChatGPT in a browser"
    assert TARGETS.match(comet, "https://gemini.google.com/app/1f2e") == "Gemini in a browser"
    assert TARGETS.match(comet, "claude.ai/new") == "Claude in a browser"
    assert TARGETS.match(comet, "mail.google.com") is None
    assert TARGETS.match(comet, "notchatgpt.com.example.org") is None


def test_title_browsers_are_unaffected_by_address_matching():
    edge = Window("msedge.exe", "ChatGPT - Microsoft Edge")
    assert TARGETS.candidate(edge) == "ChatGPT in a browser"
    assert TARGETS.match(edge) == "ChatGPT in a browser"


@pytest.mark.parametrize(
    "bundle, title, expected",
    [
        ("com.anthropic.claudefordesktop", "Claude", "Claude Desktop"),
        ("com.openai.codex", "ChatGPT", "ChatGPT Desktop"),
        ("com.apple.safari", "Claude", "Claude in a browser"),
        ("com.google.chrome", "Fix my parser - Claude", "Claude in a browser"),
        ("com.apple.safari", "Google Gemini", "Gemini in a browser"),
        ("ai.perplexity.comet", "Google Gemini - Comet - Life", "Gemini in a browser"),
        ("ai.perplexity.comet", "AmithChatriki/prompt-dlp - Comet - Life", None),
        ("com.apple.safari", "Inbox (3) - Gmail", None),
        ("com.apple.textedit", "Claude notes", None),
    ],
)
def test_macos_apps_are_matched_by_bundle_id(bundle, title, expected):
    assert TARGETS.match(Window(bundle, title)) == expected


def test_safari_is_matched_on_the_address():
    safari = Window("com.apple.safari", "Sign in or create an account | Claude.ai")
    assert TARGETS.needs_address(safari)
    assert TARGETS.match(safari, "https://claude.ai/login") == "Claude in a browser"
    assert TARGETS.match(safari, "https://www.apple.com/in/") is None


def test_covers_is_by_app_alone():
    assert TARGETS.covers("com.apple.Safari")
    assert TARGETS.covers("com.anthropic.claudefordesktop")
    assert not TARGETS.covers("com.apple.textedit")
