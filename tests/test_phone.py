import pytest

from app.services.phone import normalize_phone


@pytest.mark.parametrize(
    "raw",
    ["03001234567", "0300 1234567", "0300-1234567", "+92 300 1234567",
     "923001234567", "0092-300-1234567", "3001234567"],
)
def test_pakistan_formats(raw):
    assert normalize_phone(raw, "PK") == "+923001234567"


def test_other_countries_work_with_their_own_default_country():
    assert normalize_phone("07400 123456", "GB") == "+447400123456"
    assert normalize_phone("+447400123456", "PK") == "+447400123456"


@pytest.mark.parametrize("raw", ["", "abc", "12345", "02112345678"])
def test_invalid_or_landline_numbers_are_rejected(raw):
    with pytest.raises(ValueError):
        normalize_phone(raw, "PK")