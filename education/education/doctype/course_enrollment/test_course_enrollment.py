# Copyright (c) 2018, Frappe Technologies Pvt. Ltd. and Contributors
# See license.txt


from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from education.education.doctype.course_enrollment.course_enrollment import CourseEnrollment


class TestCourseEnrollment(FrappeTestCase):
    def test_student_cannot_manually_retry_billing(self):
        with (
            patch("frappe.session.user", "student@example.com"),
            patch("frappe.get_roles", return_value=["Student"]),
        ):
            enrollment = CourseEnrollment()
            with self.assertRaises(frappe.PermissionError):
                enrollment.create_or_retry_fee_plan()
