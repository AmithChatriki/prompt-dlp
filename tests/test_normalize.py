from prompt_dlp.engine.normalize import fold


def test_full_width_digits_fold_to_ascii():
    assert fold("１２３").text == "123"


def test_invisible_characters_are_dropped_but_spans_map_back():
    text = "id 12​34 end"
    folded = fold(text)
    assert folded.text == "id 1234 end"
    start = folded.text.index("1234")
    assert folded.original_span(start, start + 4) == (3, 8)
    assert text[3:8] == "12​34"


def test_plain_text_is_unchanged():
    folded = fold("nothing to see")
    assert folded.text == "nothing to see"
    assert folded.origin == tuple(range(14))
