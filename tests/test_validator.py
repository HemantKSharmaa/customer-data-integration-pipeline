"""Unit tests for field validation and date normalization."""

import unittest

from src.validator import normalize_date, normalize_phone, validate_record


class TestValidator(unittest.TestCase):
    def test_normalize_date_multiple_formats(self):
        expected = "2025-03-14"
        for sample in ["2025-03-14", "14/03/2025", "14-03-2025", "14 Mar 2025", "2025.03.14"]:
            parsed, err = normalize_date(sample)
            self.assertIsNone(err, f"Unexpected error for {sample}: {err}")
            self.assertEqual(parsed.isoformat(), expected)

    def test_normalize_date_rejects_invalid_and_future(self):
        parsed, err = normalize_date("99/99/2025")
        self.assertIsNone(parsed)
        self.assertIsNotNone(err)

        parsed, err = normalize_date("2099-01-01")
        self.assertIsNone(parsed)
        self.assertIn("out of valid range", err)

    def test_normalize_phone_optional_and_validation(self):
        self.assertEqual(normalize_phone(""), (None, None))
        self.assertEqual(normalize_phone("+91 98765-43210"), ("+919876543210", None))
        phone, err = normalize_phone("123")
        self.assertIsNone(phone)
        self.assertIsNotNone(err)

    def test_validate_record_cleans_valid_row(self):
        clean, errors = validate_record(
            {
                "external_id": "CUST-01",
                "full_name": "  priya nair  ",
                "email": "PRIYA@EXAMPLE.COM",
                "phone": "+91 98450 12345",
                "signup_date": "14/02/2025",
                "status": "ACTIVE",
                "city": "kochi",
                "postal_code": "682001",
                "country": "india",
            }
        )
        self.assertEqual(errors, [])
        self.assertIsNotNone(clean)
        self.assertEqual(clean.full_name, "Priya Nair")
        self.assertEqual(clean.email, "priya@example.com")
        self.assertEqual(clean.signup_date, "2025-02-14")
        self.assertEqual(clean.status, "active")

    def test_validate_record_collects_multiple_errors(self):
        clean, errors = validate_record(
            {
                "external_id": "",
                "full_name": "",
                "email": "bad-email",
                "phone": "12",
                "signup_date": "not-a-date",
                "status": "unknown",
                "city": "",
                "country": "",
            }
        )
        self.assertIsNone(clean)
        self.assertGreaterEqual(len(errors), 7)


if __name__ == "__main__":
    unittest.main()
