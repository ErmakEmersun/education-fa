# Copyright (c) 2015, Frappe Technologies and Contributors
# See license.txt


from unittest.mock import Mock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from education.api.permissions import require_management_role
from education.education.doctype.student_applicant.student_applicant import StudentApplicant
from education.api.iranian import normalize_iranian_national_id

# test_records = frappe.get_test_records('Student Applicant')


class TestStudentApplicant(FrappeTestCase):
    def test_student_role_cannot_call_learner_management_api(self):
        with (
            patch("frappe.session.user", "student@example.com"),
            patch("frappe.get_roles", return_value=["Student"]),
        ):
            with self.assertRaises(frappe.PermissionError):
                require_management_role(
                    {"Education Executive Manager", "Education Learner Manager"}
                )

    def test_learner_manager_api_checks_document_permission(self):
        document = Mock()
        with (
            patch("frappe.session.user", "learner-manager@example.com"),
            patch("frappe.get_roles", return_value=["Education Learner Manager"]),
        ):
            require_management_role(
                {"Education Executive Manager", "Education Learner Manager"},
                doc=document,
                permission_type="write",
            )
        document.check_permission.assert_called_once_with("write")


    def test_approved_application_cannot_be_rejected(self):
        applicant = StudentApplicant()
        applicant.application_status = "Approved"
        with patch.object(applicant, "_check_learner_management_access"):
            with self.assertRaises(frappe.ValidationError):
                applicant.reject()

    def test_iranian_national_id_normalizes_persian_digits(self):
        self.assertEqual(normalize_iranian_national_id("۱۲۳۴۵۶۷۸۹۱"), "1234567891")

    def test_iranian_national_id_rejects_invalid_checksum(self):
        with self.assertRaises(frappe.ValidationError):
            normalize_iranian_national_id("1234567890")
