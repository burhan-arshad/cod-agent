import phonenumbers
from phonenumbers import PhoneNumberType


def normalize_phone(raw: str, default_country: str = "PK") -> str:
    """Return the number in E.164 format (+923001234567). Raises ValueError if invalid."""
    try:
        number = phonenumbers.parse(raw, default_country.upper())
    except phonenumbers.NumberParseException as e:
        raise ValueError(f"Invalid phone number: {raw!r}") from e
    is_mobile = phonenumbers.number_type(number) in (
        PhoneNumberType.MOBILE,
        PhoneNumberType.FIXED_LINE_OR_MOBILE,
    )
    if not phonenumbers.is_valid_number(number) or not is_mobile:
        raise ValueError(f"Invalid mobile number: {raw!r}")
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)