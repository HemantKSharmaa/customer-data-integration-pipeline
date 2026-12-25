"""Field-level validation, date normalisation, and plain-language error messages."""

from __future__ import annotations


from dataclasses import dataclass
from datetime import date, datetime
import re
from typing import Any

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
VALID_STATUSES = {"active", "inactive", "pending"}

# Supported incoming date formats found across messy exports
DATE_FORMATS = (
    "%Y-%m-%d",      # 2025-03-14
    "%d/%m/%Y",      # 14/03/2025
    "%d-%m-%Y",      # 14-03-2025
    "%Y/%m/%d",      # 2025/03/14
    "%m/%d/%Y",      # 03/14/2025
    "%d %b %Y",      # 14 Mar 2025
    "%d %B %Y",      # 14 March 2025
    "%b %d, %Y",     # Mar 14, 2025
    "%B %d, %Y",     # March 14, 2025
    "%Y.%m.%d",      # 2025.03.14
)


@dataclass
class CleanCustomer:
    external_id: str
    full_name: str
    email: str
    phone: str | None
    signup_date: str  # ISO YYYY-MM-DD
    status: str
    city: str
    postal_code: str | None
    country: str


def _as_clean_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def normalize_date(raw_value: Any) -> tuple[date | None, str | None]:
    """Parse inconsistent date strings into a Python date object."""
    text = _as_clean_str(raw_value)
    if not text:
        return None, "Signup date is missing."

    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt).date()
            if parsed.year < 1990 or parsed > date.today():
                return None, f"Signup date '{text}' is out of valid range (1990 to today)."
            return parsed, None
        except ValueError:
            continue

    return None, (
        f"Signup date '{text}' could not be parsed "
        "(expected formats like YYYY-MM-DD, DD/MM/YYYY, or DD Mon YYYY)."
    )


def normalize_phone(raw_value: Any) -> tuple[str | None, str | None]:
    """Optional phone cleanup: keep leading '+' and digits, validate 7-15 digits."""
    text = _as_clean_str(raw_value)
    if not text:
        return None, None

    has_plus = text.startswith("+")
    digits = re.sub(r"\D", "", text)
    if len(digits) < 7 or len(digits) > 15:
        return None, f"Phone number '{text}' must contain between 7 and 15 digits."
    return (f"+{digits}" if has_plus else digits), None


def validate_record(raw: dict[str, Any]) -> tuple[CleanCustomer | None, list[str]]:
    """Validate and normalize a single customer record.

    Returns:
        (CleanCustomer | None, list_of_plain_language_errors)
    """
    errors: list[str] = []

    if "_invalid_entry" in raw:
        return None, ["Record is not a valid JSON object."]

    external_id = _as_clean_str(raw.get("external_id") or raw.get("customer_id"))
    if not external_id:
        errors.append("Customer ID ('external_id') is missing.")
    elif len(external_id) > 64:
        errors.append(f"Customer ID '{external_id}' exceeds 64 characters.")

    full_name = _as_clean_str(raw.get("full_name") or raw.get("name"))
    if not full_name:
        errors.append("Full name is missing.")
    elif len(full_name) < 2:
        errors.append(f"Full name '{full_name}' is too short.")

    email = _as_clean_str(raw.get("email")).lower()
    if not email:
        errors.append("Email address is missing.")
    elif not EMAIL_RE.match(email):
        errors.append(f"Email address '{email}' is not in a valid format (example: user@domain.com).")

    phone, phone_err = normalize_phone(raw.get("phone"))
    if phone_err:
        errors.append(phone_err)

    parsed_date, date_err = normalize_date(raw.get("signup_date"))
    if date_err:
        errors.append(date_err)

    raw_status = _as_clean_str(raw.get("status")).lower() or "active"
    if raw_status not in VALID_STATUSES:
        errors.append(
            f"Status '{raw_status}' is invalid (allowed: active, inactive, pending)."
        )

    city = _as_clean_str(raw.get("city"))
    if not city:
        errors.append("City is missing.")

    postal_code = _as_clean_str(raw.get("postal_code")) or None

    country = _as_clean_str(raw.get("country"))
    if not country:
        errors.append("Country is missing.")

    if errors or parsed_date is None:
        return None, errors

    return (
        CleanCustomer(
            external_id=external_id,
            full_name=full_name.title(),
            email=email,
            phone=phone,
            signup_date=parsed_date.isoformat(),
            status=raw_status,
            city=city.title(),
            postal_code=postal_code,
            country=country.title(),
        ),
        [],
    )
