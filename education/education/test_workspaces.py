import frappe
from frappe.tests.utils import FrappeTestCase

from education.api.permissions import get_visible_workspaces


class TestEducationWorkspaces(FrappeTestCase):
    def test_executive_can_see_all_four_workspaces(self):
        result = get_visible_workspaces(["Education Executive Manager"])
        self.assertTrue(result["can_switch_workspace"])
        self.assertEqual(
            {item["key"] for item in result["workspaces"]},
            {"executive", "training", "learners", "faculty"},
        )

    def test_specialist_sees_only_own_workspace(self):
        cases = {
            "Education Training Manager": "training",
            "Education Learner Manager": "learners",
            "Education Faculty Manager": "faculty",
        }
        for role, expected_key in cases.items():
            with self.subTest(role=role):
                result = get_visible_workspaces([role])
                self.assertFalse(result["can_switch_workspace"])
                self.assertEqual(
                    [item["key"] for item in result["workspaces"]],
                    [expected_key],
                )

    def test_legacy_education_manager_is_not_executive(self):
        result = get_visible_workspaces(["Education Manager"])
        self.assertFalse(result["can_switch_workspace"])
        self.assertEqual(
            [item["key"] for item in result["workspaces"]],
            ["training"],
        )

    def test_unassigned_user_has_no_workspace(self):
        result = get_visible_workspaces(["Student"])
        self.assertEqual(result["workspaces"], [])


    def test_student_doctype_has_scoped_management_permissions(self):
        meta = frappe.get_meta("Student")
        permissions = {row.role: row for row in meta.permissions}
        self.assertTrue(permissions["Education Executive Manager"].read)
        self.assertTrue(permissions["Education Executive Manager"].write)
        self.assertTrue(permissions["Education Executive Manager"].create)
        self.assertTrue(permissions["Education Executive Manager"].delete)
        self.assertTrue(permissions["Education Learner Manager"].read)
        self.assertTrue(permissions["Education Learner Manager"].write)
        self.assertTrue(permissions["Education Learner Manager"].create)
        self.assertFalse(permissions["Education Learner Manager"].delete)
        self.assertTrue(permissions["Education Training Manager"].read)
        self.assertFalse(permissions["Education Training Manager"].write)
        self.assertTrue(permissions["Education Faculty Manager"].read)
        self.assertFalse(permissions["Education Faculty Manager"].write)

    def test_applicant_doctype_is_managed_by_learners_and_executive(self):
        meta = frappe.get_meta("Student Applicant")
        permissions = {row.role: row for row in meta.permissions}
        self.assertTrue(permissions["Education Executive Manager"].read)
        self.assertTrue(permissions["Education Executive Manager"].write)
        self.assertTrue(permissions["Education Executive Manager"].delete)
        self.assertTrue(permissions["Education Learner Manager"].read)
        self.assertTrue(permissions["Education Learner Manager"].write)
        self.assertTrue(permissions["Education Learner Manager"].create)
        self.assertFalse(permissions["Education Learner Manager"].delete)


    def test_course_faculty_enrollment_and_attendance_permissions_are_scoped(self):
        faculty = {row.role: row for row in frappe.get_meta("Faculty").permissions}
        self.assertTrue(faculty["Education Faculty Manager"].create)
        self.assertTrue(faculty["Education Faculty Manager"].write)
        self.assertFalse(faculty["Education Faculty Manager"].delete)
        self.assertTrue(faculty["Education Executive Manager"].delete)
        self.assertTrue(faculty["Education Training Manager"].read)
        self.assertFalse(faculty["Education Training Manager"].write)

        course = {row.role: row for row in frappe.get_meta("Course").permissions}
        self.assertTrue(course["Education Training Manager"].create)
        self.assertTrue(course["Education Training Manager"].write)
        self.assertTrue(course["Education Executive Manager"].delete)
        self.assertFalse(course["Education Faculty Manager"].write)

        enrollment = {
            row.role: row
            for row in frappe.get_meta("Course Enrollment").permissions
        }
        self.assertTrue(enrollment["Education Learner Manager"].create)
        self.assertTrue(enrollment["Education Learner Manager"].write)
        self.assertTrue(enrollment["Education Learner Manager"].submit)
        self.assertFalse(enrollment["Education Learner Manager"].delete)
        self.assertTrue(enrollment["Education Executive Manager"].submit)

        attendance = {
            row.role: row
            for row in frappe.get_meta("Student Attendance").permissions
        }
        self.assertTrue(attendance["Education Training Manager"].create)
        self.assertTrue(attendance["Education Training Manager"].write)
        self.assertTrue(attendance["Education Training Manager"].submit)
        self.assertFalse(attendance["Education Learner Manager"].write)
        self.assertTrue(attendance["Education Executive Manager"].delete)


    def test_core_doctypes_remove_legacy_broad_management_grants(self):
        forbidden_roles = {
            "Student": {"Academics User"},
            "Student Applicant": {"Academics User"},
            "Faculty": {"Education Manager", "Academics User"},
            "Course": {"Education Manager", "Academics User", "Faculty"},
            "Course Enrollment": {"Academics User"},
            "Student Attendance": {"Academics User"},
            "Student Admission": {"Academics User"},
            "Student Batch Name": {"Academics User"},
            "Program": {"Academics User", "Faculty"},
            "Subject Schedule": {"Academics User"},
            "Assessment Plan": {"Academics User"},
            "Assessment Result": {"Academics User"},
            "Grade Book": {"Academics User", "Education Manager"},
            "Student Leave Application": {"Academics User"},
        }
        for doctype, forbidden in forbidden_roles.items():
            with self.subTest(doctype=doctype):
                assigned_roles = {
                    row.role for row in frappe.get_meta(doctype).permissions
                }
                self.assertTrue(
                    forbidden.isdisjoint(assigned_roles),
                    f"{doctype} still grants broad access to {forbidden & assigned_roles}",
                )

    def test_admission_and_academic_records_have_management_permissions(self):
        expectations = {
            "Student Admission": {
                "Education Executive Manager": ("read", "write", "create", "delete"),
                "Education Learner Manager": ("read", "write", "create"),
                "Education Training Manager": ("read",),
            },
            "Admission Register": {
                "Education Executive Manager": ("read", "write", "create", "delete"),
                "Education Learner Manager": ("read", "write", "create", "submit"),
                "Education Training Manager": ("read",),
            },
            "Student Batch Name": {
                "Education Executive Manager": ("read", "write", "create", "delete"),
                "Education Training Manager": ("read", "write", "create"),
                "Education Faculty Manager": ("read",),
            },
            "Program": {
                "Education Executive Manager": ("read", "write", "create", "delete"),
                "Education Training Manager": ("read", "write", "create"),
                "Education Learner Manager": ("read",),
            },
            "Subject Schedule": {
                "Education Executive Manager": ("read", "write", "create", "delete"),
                "Education Training Manager": ("read", "write", "create"),
                "Education Faculty Manager": ("read", "write", "create"),
            },
            "Assessment Plan": {
                "Education Executive Manager": ("read", "write", "create", "delete"),
                "Education Training Manager": ("read", "write", "create", "submit"),
                "Education Faculty Manager": ("read",),
            },
            "Assessment Result": {
                "Education Executive Manager": ("read", "write", "create", "delete"),
                "Education Training Manager": ("read", "write", "create", "submit"),
                "Education Faculty Manager": ("read",),
                "Education Learner Manager": ("read",),
            },
            "Grade Book": {
                "Education Executive Manager": ("read", "write", "create", "delete"),
                "Education Training Manager": ("read", "write", "create"),
                "Education Faculty Manager": ("read",),
                "Education Learner Manager": ("read",),
            },
        }
        for doctype, role_expectations in expectations.items():
            permissions = {
                row.role: row for row in frappe.get_meta(doctype).permissions
            }
            for role, properties in role_expectations.items():
                with self.subTest(doctype=doctype, role=role):
                    self.assertIn(role, permissions)
                    for property_name in properties:
                        self.assertTrue(
                            getattr(permissions[role], property_name),
                            f"{role} lacks {property_name} on {doctype}",
                        )
                    if role != "Education Executive Manager":
                        self.assertFalse(
                            permissions[role].delete,
                            f"{role} must not physically delete {doctype} records",
                        )


    def test_executive_has_full_access_to_all_education_doctypes(self):
        doctypes = frappe.get_all(
            "DocType",
            filters={"module": "Education", "istable": 0},
            pluck="name",
        )
        required_permissions = ("read", "write", "create", "delete")
        for doctype in doctypes:
            permissions = {
                row.role: row for row in frappe.get_meta(doctype).permissions
            }
            with self.subTest(doctype=doctype):
                self.assertIn("Education Executive Manager", permissions)
                for permission_name in required_permissions:
                    self.assertTrue(
                        getattr(permissions["Education Executive Manager"], permission_name),
                        f"Executive role lacks {permission_name} on {doctype}",
                    )


    def test_system_manager_can_see_all_management_workspaces(self):
        result = get_visible_workspaces(["System Manager"])
        self.assertTrue(result["can_switch_workspace"])
        self.assertEqual(
            {item["key"] for item in result["workspaces"]},
            {"executive", "training", "learners", "faculty"},
        )


    def test_workspace_api_routes_match_shipped_workspaces(self):
        cases = {
            "Education Executive Manager": "/app/education-executive",
            "Education Training Manager": "/app/education-training",
            "Education Learner Manager": "/app/education-learners",
            "Education Faculty Manager": "/app/education-faculty",
        }
        for role, expected_route in cases.items():
            with self.subTest(role=role):
                result = get_visible_workspaces([role])
                self.assertEqual(result["workspaces"][0]["route"], expected_route)
