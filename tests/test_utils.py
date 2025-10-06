from event_driven_message_platform.app.utils import normalize_phone_number, validate_e164
import pytest

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("+12025550123", "+12025550123"),
        ("202-555-0123", "+12025550123"),
        ("(202) 555-0123", "+12025550123"),
        ("2025550123", "+12025550123"),
    ],
)
def test_normalize_phone_number_valid(raw, expected):
    assert normalize_phone_number(raw) == expected
    assert validate_e164(expected)

@pytest.mark.parametrize("raw", ["", "abc", "+", "+1abc", None])
def test_normalize_phone_number_invalid(raw):
    with pytest.raises(ValueError):
        normalize_phone_number(raw)
