# Copyright (c) 2026

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from education.education.doctype.student_id_card.student_id_card import verify_card


class TestStudentIDCard(FrappeTestCase):
    def test_verification_rejects_missing_or_oversized_token(self):
        self.assertEqual(verify_card(None), {"valid": False, "status": "Invalid"})
        self.assertEqual(verify_card("x" * 257), {"valid": False, "status": "Invalid"})

    def test_public_verification_returns_minimal_identity_data(self):
        card = frappe._dict(
            name="EDU-CARD-2026-00001",
            student="EDU-STU-2026-00001",
            status="Issued",
            issue_date="2026-12-06",
            expiry_date=None,
        )
        with patch(
            "education.education.doctype.student_id_card.student_id_card.frappe.db.get_value",
            side_effect=[card, "Learner One"],
        ):
            result = verify_card("a-secure-random-token")

        self.assertTrue(result["valid"])
        self.assertEqual(result["student_name"], "Learner One")
        self.assertNotIn("national_id", result)
        self.assertNotIn("emergency_contact_phone", result)
