# Copyright (c) 2026
# Education Yarh learner identity card lifecycle.

import base64
import hashlib
import secrets
from urllib.parse import quote

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.model.document import Document
from frappe.utils import getdate, today
from frappe.utils.file_manager import save_file
from frappe.utils.print_format_generator import get_qr_code

from education.api.permissions import require_management_role


CARD_MANAGEMENT_ROLES = {
    "Education Executive Manager",
    "Education Learner Manager",
}


class StudentIDCard(Document):
    def validate(self):
        if not self.student or not frappe.db.exists("Student", self.student):
            frappe.throw(_("A valid Student record is required."))

        if self.expiry_date and self.issue_date:
            if getdate(self.expiry_date) < getdate(self.issue_date):
                frappe.throw(_("Card expiry date cannot be before the issue date."))

        if not self.is_new() and self.has_value_changed("status"):
            frappe.throw(_("Use the revoke action to change a card's status."))

        if self.is_new() and not self.flags.get("allow_reissue"):
            active_card = frappe.db.get_value(
                "Student ID Card", {"student": self.student, "status": "Issued"}, "name"
            )
            if active_card:
                frappe.throw(
                    _("Student {0} already has an active card {1}. Use the reissue action.")
                    .format(frappe.bold(self.student), frappe.bold(active_card))
                )

        if self.is_new():
            self.status = "Issued"
            self.issue_date = self.issue_date or today()
            self.issued_by = frappe.session.user

    def before_insert(self):
        token = secrets.token_urlsafe(32)
        self.token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        self._verification_token = token

    def after_insert(self):
        token = getattr(self, "_verification_token", None)
        if not token:
            return

        verification_url = (
            f"{frappe.utils.get_url()}/api/method/"
            "education.education.doctype.student_id_card.student_id_card.verify_card"
            f"?token={quote(token, safe='')}"
        )
        data_uri = get_qr_code(verification_url)
        if not data_uri or "," not in data_uri:
            frappe.throw(_("Could not generate the secure card verification QR code."))

        _header, encoded = data_uri.split(",", 1)
        qr_file = save_file(
            fname=f"{self.name}-verification.svg",
            content=base64.b64decode(encoded),
            dt=self.doctype,
            dn=self.name,
            is_private=1,
        )
        self.db_set("qr_code", qr_file.file_url)

    @frappe.whitelist()
    def revoke(self, reason):
        require_management_role(CARD_MANAGEMENT_ROLES, doc=self, permission_type="write")
        if self.status != "Issued":
            frappe.throw(_("Only an issued card can be revoked."))
        if not reason or not reason.strip():
            frappe.throw(_("A reason is required to revoke a card."))

        self.db_set(
            {
                "status": "Revoked",
                "revoked_by": frappe.session.user,
                "revoked_on": today(),
                "revocation_reason": reason.strip(),
            }
        )
        self.add_comment(
            "Info",
            _("Card revoked by {0}. Reason: {1}").format(
                frappe.session.user, reason.strip()
            ),
        )
        return self.name


@frappe.whitelist()
def issue_student_id_card(student, expiry_date=None):
    """Issue a new card and retain older cards as revoked history."""
    require_management_role(CARD_MANAGEMENT_ROLES)
    student_doc = frappe.get_doc("Student", student)
    student_doc.check_permission("read")
    if not student_doc.enabled:
        frappe.throw(_("Disabled students cannot be issued an active ID card."))

    if expiry_date and getdate(expiry_date) < getdate(today()):
        frappe.throw(_("Card expiry date cannot be in the past."))

    card = frappe.get_doc(
        {
            "doctype": "Student ID Card",
            "student": student_doc.name,
            "expiry_date": expiry_date,
        }
    )
    card.flags.allow_reissue = True
    card.insert(ignore_permissions=True)

    previous_cards = frappe.get_all(
        "Student ID Card",
        filters={
            "student": student_doc.name,
            "status": "Issued",
            "name": ["!=", card.name],
        },
        pluck="name",
    )
    for previous_name in previous_cards:
        previous = frappe.get_doc("Student ID Card", previous_name)
        previous.db_set(
            {
                "status": "Revoked",
                "revoked_by": frappe.session.user,
                "revoked_on": today(),
                "revocation_reason": _("Replaced by card {0}.").format(card.name),
            }
        )
        previous.add_comment(
            "Info",
            _("Automatically revoked when card {0} was issued.").format(card.name),
        )

    return {
        "name": card.name,
        "student": card.student,
        "status": card.status,
        "issue_date": card.issue_date,
        "expiry_date": card.expiry_date,
        "qr_code": card.qr_code,
    }


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=30, seconds=60)
def verify_card(token=None):
    """Public verification endpoint; returns only minimum non-sensitive identity data."""
    if not token or len(token) > 256:
        return {"valid": False, "status": "Invalid"}

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    card = frappe.db.get_value(
        "Student ID Card",
        {"token_hash": token_hash},
        ["name", "student", "status", "issue_date", "expiry_date"],
        as_dict=True,
    )
    if not card:
        return {"valid": False, "status": "Invalid"}

    if card.status != "Issued":
        return {"valid": False, "status": card.status}

    if card.expiry_date and getdate(card.expiry_date) < getdate(today()):
        return {"valid": False, "status": "Expired"}

    student_name = frappe.db.get_value("Student", card.student, "student_name")
    return {
        "valid": True,
        "status": "Valid",
        "card_number": card.name,
        "student_name": student_name,
        "issue_date": card.issue_date,
        "expiry_date": card.expiry_date,
    }
