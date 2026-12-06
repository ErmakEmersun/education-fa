# Copyright (c) 2026
# Iranian-specific validation helpers for Education Yarh.

import frappe
from frappe import _


_DIGIT_TRANSLATION = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)


def normalize_iranian_national_id(value):
    """Normalize and validate an Iranian ten-digit national ID.

    Empty values are allowed for legacy records and optional applications.
    """
    if value is None:
        return ""

    national_id = str(value).translate(_DIGIT_TRANSLATION).strip()
    if not national_id:
        return ""

    if len(national_id) != 10 or not national_id.isascii() or not national_id.isdigit():
        frappe.throw(_("Iranian National ID must contain exactly 10 digits."))

    if len(set(national_id)) == 1:
        frappe.throw(_("Iranian National ID is not valid."))

    checksum = sum(int(national_id[index]) * (10 - index) for index in range(9)) % 11
    expected = checksum if checksum < 2 else 11 - checksum
    if int(national_id[9]) != expected:
        frappe.throw(_("Iranian National ID checksum is not valid."))

    return national_id


def validate_unique_iranian_national_id(
    value, *, student_name=None, applicant_name=None, linked_student=None
):
    """Reject duplicate IDs across active applicants and student records."""
    national_id = normalize_iranian_national_id(value)
    if not national_id:
        return national_id

    duplicate_student = frappe.db.get_value(
        "Student",
        {"national_id": national_id, "name": ["!=", student_name or ""]},
        "name",
    )
    if duplicate_student and duplicate_student != linked_student:
        frappe.throw(
            _("National ID {0} is already assigned to Student {1}.").format(
                frappe.bold(national_id), frappe.bold(duplicate_student)
            )
        )

    applicants = frappe.get_all(
        "Student Applicant",
        filters={
            "national_id": national_id,
            "name": ["!=", applicant_name or ""],
            "application_status": ["!=", "Rejected"],
        },
        fields=["name", "student"],
    )
    for applicant in applicants:
        if applicant.student and applicant.student in {student_name, linked_student}:
            continue
        frappe.throw(
            _("National ID {0} is already used by Student Applicant {1}.").format(
                frappe.bold(national_id), frappe.bold(applicant.name)
            )
        )

    return national_id
