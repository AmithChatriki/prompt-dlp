from hypothesis import given
from hypothesis import strategies as st

from prompt_dlp.engine import PlaceholderMap, scan


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_same_value_gets_the_same_placeholder():
    pm = PlaceholderMap()
    text = "PAN ABCPD1234E and again ABCPD1234E, other XYZPE5678F"
    assert pm.redact(text, scan(text)) == "PAN <PAN_1> and again <PAN_1>, other <PAN_2>"


def test_secrets_stay_redacted_on_restore_by_default():
    pm = PlaceholderMap()
    text = "key AKIAQ3EGXPLM7RTZ5W4B for ABCPD1234E"
    redacted = pm.redact(text, scan(text))
    assert pm.restore(redacted) == "key <AWS_KEY_1> for ABCPD1234E"
    assert pm.restore(redacted, include_secrets=True) == text


def test_unknown_placeholders_are_left_alone():
    pm = PlaceholderMap()
    assert pm.restore("see <PAN_7> and <NOT A TAG>") == "see <PAN_7> and <NOT A TAG>"


def test_entries_expire_and_labels_are_not_reused():
    clock = FakeClock()
    pm = PlaceholderMap(ttl_seconds=60, clock=clock)
    first = "ABCPD1234E"
    assert pm.redact(first, scan(first)) == "<PAN_1>"
    clock.now = 61
    assert pm.restore("<PAN_1>") == "<PAN_1>"
    assert len(pm) == 0
    second = "XYZPE5678F"
    assert pm.redact(second, scan(second)) == "<PAN_2>"


def test_reuse_extends_lifetime():
    clock = FakeClock()
    pm = PlaceholderMap(ttl_seconds=60, clock=clock)
    text = "ABCPD1234E"
    pm.redact(text, scan(text))
    clock.now = 50
    pm.redact(text, scan(text))
    clock.now = 100
    assert pm.restore("<PAN_1>") == text


values = st.sampled_from(
    ["ABCPD1234E", "2345 6789 0124", "AKIAQ3EGXPLM7RTZ5W4B", "ravi@example.com", "+91 98765 43210"]
)
# "<" is excluded so the surrounding text cannot itself look like a placeholder.
filler = st.text(alphabet=st.characters(blacklist_characters="<", blacklist_categories=("Cs",)), max_size=30)


@given(st.lists(st.tuples(filler, values), max_size=6), filler)
def test_redact_then_restore_round_trips(pieces, tail):
    # Separators keep a generated value from fusing with filler into a different token.
    text = "".join(f"{f} {v} " for f, v in pieces) + tail
    pm = PlaceholderMap()
    redacted = pm.redact(text, scan(text))
    assert pm.restore(redacted, include_secrets=True) == text
