import pytest

from app.services.phone import normalize_phone

EXPECTED = "+923001234567"


@pytest.mark.parametrize(
    "raw",
    [
        "03001234567",
        "0300 1234567",
        "0300-1234567",
        "+92 300 1234567",
        "923001234567",
        "0092-300-1234567",
        "3001234567",
    ],
)
def test_valid_numbers(raw):
    assert normalize_phone(raw) == EXPECTED


@pytest.mark.parametrize(
    "raw",
    ["", "abc", "12345", "02112345678", "+971501234567"],
)
def test_invalid_numbers(raw):
    with pytest.raises(ValueError):
        normalize_phone(raw)