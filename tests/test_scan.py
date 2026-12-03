import pytest

from prompt_dlp.engine import scan


def entities(text):
    return [(text[f.start : f.end], f.entity) for f in scan(text)]


@pytest.mark.parametrize(
    "value, entity",
    [
        ("2345 6789 0124", "AADHAAR"),
        ("ABCPD1234E", "PAN"),
        ("27AAPFU0939F1ZV", "GSTIN"),
        ("HDFC0001234", "IFSC"),
        ("ravi.k@okaxis", "UPI_ID"),
        ("+91 98765 43210", "PHONE_IN"),
        ("4539 1488 0343 6467", "CARD"),
        ("ravi@example.co.in", "EMAIL"),
        ("AKIAQ3EGXPLM7RTZ5W4B", "AWS_KEY"),
        ("ghp_" + "a" * 36, "GITHUB_TOKEN"),
        ("sk-ant-api03-" + "x" * 40, "ANTHROPIC_KEY"),
        ("sk-proj-" + "y" * 40, "OPENAI_KEY"),
    ],
)
def test_detects_value_in_a_sentence(value, entity):
    assert entities(f"please check {value} today") == [(value, entity)]


def test_aadhaar_with_bad_checksum_is_ignored():
    assert entities("order 2345 6789 0123 shipped") == []


def test_gstin_wins_over_the_pan_inside_it():
    assert entities("GSTIN 27AAPFU0939F1ZV") == [("27AAPFU0939F1ZV", "GSTIN")]


def test_upi_handle_is_not_an_email_and_vice_versa():
    assert entities("ravi@okaxis ravi@mail.com") == [("ravi@okaxis", "UPI_ID"), ("ravi@mail.com", "EMAIL")]


def test_phone_inside_longer_number_is_ignored():
    assert entities("ref 999876543210 ok") == []


def test_full_width_pan_maps_back_to_original_span():
    text = "pan ＡＢＣＰＤ１２３４Ｅ here"
    assert entities(text) == [("ＡＢＣＰＤ１２３４Ｅ", "PAN")]


def test_zero_width_space_inside_key_does_not_hide_it():
    key = "AKIA\u200bQ3EGXPLM7RTZ5W4B"
    assert entities(f"key={key}") == [(key, "AWS_KEY")]


def test_private_key_block_spans_lines():
    block = "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\nAAAA\n-----END RSA PRIVATE KEY-----"
    assert entities(f"cert:\n{block}\n") == [(block, "PRIVATE_KEY")]


@pytest.mark.parametrize("wrapped", ["2345 6789\n0124", "2345 67\r\n89 0124", "2345\n    6789 0124"])
def test_value_wrapped_across_lines_is_caught_whole(wrapped):
    assert entities(f"id: {wrapped} done") == [(wrapped, "AADHAAR")]


def test_values_on_adjacent_lines_stay_separate():
    text = "ABCPD1234E\nXYZPE5678F"
    assert entities(text) == [("ABCPD1234E", "PAN"), ("XYZPE5678F", "PAN")]


def test_key_split_mid_token_beats_its_own_fragment():
    key = "sk-ant-api03-" + "a" * 30 + "\n" + "b" * 30
    assert entities(f"key = {key}") == [(key, "ANTHROPIC_KEY")]


def test_wrapped_value_at_end_of_log_line_is_caught():
    text = "12:00 INFO pan=EJLGA\n  0471Y\n2026-11-28T12:01 INFO next"
    assert entities(text) == [("EJLGA\n  0471Y", "PAN")]


@pytest.mark.parametrize("card", ["4539148803436467", "4539 1488 0343 6467", "3742 454554 00126"])
def test_card_layouts_as_printed(card):
    assert entities(f"card {card} ok") == [(card, "CARD")]


def test_dates_on_consecutive_lines_are_not_a_card():
    assert entities("date=2026-12-11\n2026-11-28T03:21 next") == []


@pytest.mark.parametrize(
    "text",
    [
        "aws example AKIAIOSFODNN7EXAMPLE",
        "test with 4242 4242 4242 4242",
        "clone git@github.com:org/repo.git",
        "psql postgres@localhost",
        "invoice 9876543210 paid",
        "PNR 8123456789 confirmed",
        '"invoice_no": "6237888289"',
    ],
)
def test_published_and_look_alike_values_are_left_alone(text):
    assert entities(text) == []


def test_bare_ten_digits_count_as_phone_with_context():
    assert entities("mobile: 9876543210") == [("9876543210", "PHONE_IN")]


def test_unknown_upi_handle_counts_when_called_a_upi_id():
    assert entities("UPI ID ravi@newbank") == [("ravi@newbank", "UPI_ID")]


def test_email_does_not_run_into_the_next_line():
    assert entities("remote: git@github.com\nThey sent it") == []
    assert entities("mail RAVI@EXAMPLE.COM now") == [("RAVI@EXAMPLE.COM", "EMAIL")]


def test_number_at_end_of_log_line_does_not_join_the_next_timestamp():
    # 7906178547 followed by 2026 passes Luhn as a 14-digit card.
    assert entities("lookup failed for 7906178547\n2026-11-28T10:00Z INFO ok") == [("7906178547", "PHONE_IN")]


def test_digits_inside_a_hex_hash_are_not_an_aadhaar():
    assert entities("commit 99fc73fc261978801644b72d2a") == []


@pytest.mark.parametrize(
    "value, entity",
    [
        ("23-45-67-89-01-24", "AADHAAR"),
        ("UT.IB.06.71.73.6", "IFSC"),
        ("AB CPD 123 4E", "PAN"),
        ("4539 - 148 - 803 - 436 - 467", "CARD"),
        ("078 699 367 53", "PHONE_IN"),
        ("abcpd1234e", "PAN"),
    ],
)
def test_regrouped_and_lower_case_ids(value, entity):
    assert entities(f"value {value} end") == [(value, entity)]


def test_date_then_amount_is_not_regrouped_into_an_id():
    # 2026 11 28 4500 + check digit would be 12 digits; mixed separators stop it.
    assert entities("paid on 2026-11-28 4500 total") == []


def test_regrouped_value_after_words_is_not_cut_short():
    assert entities("lookup failed for 02N-WRB-H03-74X-9ZY") == [("02N-WRB-H03-74X-9ZY", "GSTIN")]


def test_pieces_of_a_dashed_number_are_not_read_as_an_id():
    assert entities('"isbn": "978-6-925-79150-4"') == []


def test_valid_isbn_is_not_a_card():
    # 9783064061064 passes both the ISBN-13 check and Luhn.
    assert entities("isbn: 978-3-064-06106-4") == []


def test_forge_remote_at_line_end_is_not_joined_into_an_email():
    assert entities("ssh_remote: git@github.com\nversion: 2.2.0") == []


@pytest.mark.parametrize(
    "text, value",
    [
        ('DATABASE_URL="postgresql://app:Cjq#dNk4*tt7@db.example.com:5432/orders"', "postgresql://app:Cjq#dNk4*tt7@db.example.com:5432/orders"),
        ("redis://cache:pa55Word!@10.0.0.4:6379", "redis://cache:pa55Word!@10.0.0.4:6379"),
    ],
)
def test_url_with_credentials_is_a_connection_string(text, value):
    assert entities(text) == [(value, "CONN_STRING")]


def test_url_without_credentials_is_left_alone():
    assert entities("see https://docs.example.com/a@b") == []


def test_random_forty_char_secret_is_caught_without_context():
    secret = "msO1Ta+VJywe+5V9E1mnFaSrmJa8lgLks73qr+JT"
    assert entities(f"lookup failed for {secret}") == [(secret, "AWS_SECRET")]


def test_long_identifier_of_the_same_shape_is_left_alone():
    assert entities("call ThisIsAVeryLongCamelCaseIdentifierName12 now") == []


@pytest.mark.parametrize(
    "text, value",
    [
        ("DB_PASSWORD=Xy7#mPq2Lw9", "Xy7#mPq2Lw9"),
        ("The password we have on file is 9Lw$2o3x140@.", "9Lw$2o3x140@"),
        ("| password | JHl$9qO#H4AwE8 |", "JHl$9qO#H4AwE8"),
    ],
)
def test_secret_after_a_keyword(text, value):
    assert entities(text) == [(value, "GENERIC_SECRET")]


def test_ordinary_words_after_password_are_not_a_secret():
    assert entities("Please reset your password before tomorrow morning.") == []


def test_bare_ten_digits_are_a_phone_without_a_reference_word():
    assert entities("Use 9876543210 for now") == [("9876543210", "PHONE_IN")]


@pytest.mark.parametrize(
    "text, value",
    [
        ("  address: 54, Deo Ganj\nThoothukudi 557604\n  status: ok", "54, Deo Ganj\nThoothukudi 557604"),
        ("address=43/03, Lal Nagar\nJamshedpur-357207\n2026-11-28T10:00Z next", "43/03, Lal Nagar\nJamshedpur-357207"),
        ("I tried with H.No. 04\nPau Circle\nTadipatri 444480 and it fails", "H.No. 04\nPau Circle\nTadipatri 444480"),
        ("The address we have on file is 12, MG Road, Pune 411001.", "12, MG Road, Pune 411001"),
    ],
)
def test_indian_address_ending_in_a_pin(text, value):
    assert entities(text) == [(value, "ADDRESS_IN")]


def test_six_digits_without_an_address_start_are_left_alone():
    assert entities("2026-11-28T10:00Z INFO batch 4500\nworker Pune 411001 idle") == []


@pytest.mark.parametrize(
    "text, value",
    [
        ("Customer name: Jagvi Chaudhary\nCity: Dibrugarh", "Jagvi Chaudhary"),
        ('"customer_name": "Saksham Mukhopadhyay",', "Saksham Mukhopadhyay"),
        ("Dear Ravi Kumar, your order", "Ravi Kumar"),
        ("Mr. A. Srinivasan called", "A. Srinivasan"),
        ("account holder name is Priya R. Nair today", "Priya R. Nair"),
    ],
)
def test_name_after_a_cue(text, value):
    assert entities(text) == ([(value, "PERSON")] if value else [])


def test_name_without_a_cue_is_a_known_miss():
    assert entities("I tried with Vivaan Doshi and it still fails.") == []


@pytest.mark.parametrize(
    "text, value",
    [
        ("AWS_ACCESS_KEY_ID=ASIAEFR6EDT4SYWB5WKH\nANTHROPIC_API_KEY=x", "ASIAEFR6EDT4SYWB5WKH"),
        ("  email: girik83@gmail.com\n  amount: 120", "girik83@gmail.com"),
        ("pay ravi_22@ibl\nThey sent it", "ravi_22@ibl"),
        ("dsn,mysql://app:Cl7taKnmDcJ@db.example.com:3306/sales\nphone,98450", "mysql://app:Cl7taKnmDcJ@db.example.com:3306/sales"),
    ],
)
def test_value_at_line_end_does_not_absorb_the_next_field(text, value):
    assert [v for v, _ in entities(text)][0] == value


def test_secret_keyword_inside_a_longer_key_name():
    assert entities("db_password_v2=Xy7#mPq2Lw9z") == [("Xy7#mPq2Lw9z", "GENERIC_SECRET")]


def test_address_walk_stops_at_an_explicit_house_marker():
    text = "Paid Rs 36,350.00.\nI tried with H.No. 72, Bhatt Circle\nShimla-524193"
    assert entities(text) == [("H.No. 72, Bhatt Circle\nShimla-524193", "ADDRESS_IN")]


def test_aws_secret_after_an_equals_sign():
    secret = "/hBKqFYY/kv5ZJr3J1TWDtkwtDDb+xHKas1VOqg6"
    assert entities(f"AWS_SECRET_ACCESS_KEY={secret}") == [(secret, "AWS_SECRET")]


def test_comment_line_is_not_joined_onto_a_token():
    token = "ghs_vfZ8UzDzV8fUkkibjL5DZPjN0MEQ7wjJJiba"
    assert entities(f"GITHUB_TOKEN={token}\n# from the docs") == [(token, "GITHUB_TOKEN")]
