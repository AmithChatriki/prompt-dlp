import pytest

from prompt_dlp.engine.checksums import (
    isbn13_valid,
    gstin_check_char,
    gstin_valid,
    luhn_valid,
    verhoeff_check_digit,
    verhoeff_valid,
)


def test_verhoeff_published_vector():
    assert verhoeff_check_digit("236") == "3"
    assert verhoeff_valid("2363")


def test_verhoeff_catches_adjacent_transposition():
    # The reason Aadhaar uses Verhoeff instead of Luhn.
    assert verhoeff_valid("2363")
    assert not verhoeff_valid("3263")


@pytest.mark.parametrize("number", ["79927398713", "4111111111111111", "378282246310005"])
def test_luhn_valid_numbers(number):
    assert luhn_valid(number)


def test_luhn_rejects_single_digit_error():
    assert not luhn_valid("79927398710")


def test_gstin_published_example():
    assert gstin_valid("27AAPFU0939F1ZV")
    assert gstin_check_char("27AAPFU0939F1Z") == "V"


def test_gstin_rejects_wrong_check_char():
    assert not gstin_valid("27AAPFU0939F1ZW")


def test_isbn13_published_example():
    assert isbn13_valid("9780306406157")
    assert not isbn13_valid("9780306406158")
