#!/usr/bin/env python3
"""Validate the Persian localization assets without requiring a Frappe site."""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRANSLATIONS = ROOT / "education" / "translations" / "fa.csv"
DOCTYPE_ROOT = ROOT / "education" / "education" / "doctype"
PERSIAN = re.compile(r"[\u0600-\u06FF]")
errors = []

rows = []
with TRANSLATIONS.open(encoding="utf-8-sig", newline="") as handle:
    for line_number, row in enumerate(csv.reader(handle), start=1):
        if not row or all(not cell.strip() for cell in row):
            continue
        if len(row) != 2 or not row[0].strip() or not row[1].strip():
            errors.append(f"fa.csv:{line_number}: expected two non-empty columns")
            continue
        if not PERSIAN.search(row[1]):
            errors.append(f"fa.csv:{line_number}: translation has no Persian characters")
        rows.append((row[0].strip(), row[1].strip()))

counts = Counter(key for key, _ in rows)
duplicates = sorted(key for key, count in counts.items() if count > 1)
if duplicates:
    errors.append("duplicate translation keys: " + ", ".join(duplicates[:20]))

required = {"Student", "Instructor", "Course", "Date of Birth", "Save", "Cancel"}
missing = sorted(required.difference(counts))
if missing:
    errors.append("missing required translation keys: " + ", ".join(missing))

json_count = 0
for path in sorted(DOCTYPE_ROOT.rglob("*.json")):
    try:
        json.loads(path.read_text(encoding="utf-8"))
        json_count += 1
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(f"{path.relative_to(ROOT)}: invalid JSON ({exc})")


# Validate the custom management permission model without a running Frappe site.
MANAGEMENT_ROLES = {
    "Education Executive Manager",
    "Education Training Manager",
    "Education Learner Manager",
    "Education Faculty Manager",
}
PERMISSION_POLICY = {
    "student": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Learner Manager": {"read", "write", "create"},
        "Education Training Manager": {"read"},
        "Education Faculty Manager": {"read"},
        "_forbidden": {"Academics User"},
    },
    "student_applicant": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Learner Manager": {"read", "write", "create"},
        "_forbidden": {"Academics User"},
    },
    "faculty": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Faculty Manager": {"read", "write", "create"},
        "Education Training Manager": {"read"},
        "Education Learner Manager": {"read"},
        "_forbidden": {"Education Manager", "Academics User"},
    },
    "course": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Training Manager": {"read", "write", "create"},
        "Education Faculty Manager": {"read"},
        "Education Learner Manager": {"read"},
        "_forbidden": {"Education Manager", "Academics User", "Faculty"},
    },
    "course_enrollment": {
        "Education Executive Manager": {"read", "write", "create", "delete", "submit"},
        "Education Learner Manager": {"read", "write", "create", "submit"},
        "Education Training Manager": {"read"},
        "Education Faculty Manager": {"read"},
        "_forbidden": {"Academics User"},
    },
    "student_attendance": {
        "Education Executive Manager": {"read", "write", "create", "delete", "submit"},
        "Education Training Manager": {"read", "write", "create", "submit"},
        "Education Learner Manager": {"read"},
        "Education Faculty Manager": {"read"},
        "_forbidden": {"Academics User"},
    },
    "student_admission": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Learner Manager": {"read", "write", "create"},
        "Education Training Manager": {"read"},
        "_forbidden": {"Academics User"},
    },
    "admission_register": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Learner Manager": {"read", "write", "create", "submit"},
        "Education Training Manager": {"read"},
    },
    "student_batch_name": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Training Manager": {"read", "write", "create"},
        "Education Faculty Manager": {"read"},
        "Education Learner Manager": {"read"},
        "_forbidden": {"Academics User"},
    },
    "program": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Training Manager": {"read", "write", "create"},
        "Education Faculty Manager": {"read"},
        "Education Learner Manager": {"read"},
        "_forbidden": {"Academics User", "Faculty"},
    },
    "subject_schedule": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Training Manager": {"read", "write", "create"},
        "Education Faculty Manager": {"read", "write", "create"},
        "Education Learner Manager": {"read"},
        "_forbidden": {"Academics User"},
    },
    "assessment_plan": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Training Manager": {"read", "write", "create", "submit"},
        "Education Faculty Manager": {"read"},
        "_forbidden": {"Academics User"},
    },
    "assessment_result": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Training Manager": {"read", "write", "create", "submit"},
        "Education Faculty Manager": {"read"},
        "Education Learner Manager": {"read"},
        "_forbidden": {"Academics User"},
    },
    "grade_book": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Training Manager": {"read", "write", "create"},
        "Education Faculty Manager": {"read"},
        "Education Learner Manager": {"read"},
        "_forbidden": {"Academics User", "Education Manager"},
    },
    "student_leave_application": {
        "Education Executive Manager": {"read", "write", "create", "delete"},
        "Education Training Manager": {"read", "write", "create", "submit"},
        "Education Faculty Manager": {"read"},
        "Education Learner Manager": {"read"},
        "_forbidden": {"Academics User"},
    },
    "student_id_card": {
        "Education Executive Manager": {"read", "write", "create", "print", "report"},
        "Education Learner Manager": {"read", "write", "create", "print", "report"},
        "Education Training Manager": {"read", "print"},
        "Education Faculty Manager": {"read", "print"},
    },
}

for doctype_name, policy in PERMISSION_POLICY.items():
    doctype_path = DOCTYPE_ROOT / doctype_name / f"{doctype_name}.json"
    try:
        doctype_data = json.loads(doctype_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(f"{doctype_path.relative_to(ROOT)}: cannot validate permissions ({exc})")
        continue

    permission_rows = doctype_data.get("permissions", [])
    by_role = {}
    for permission in permission_rows:
        role_name = permission.get("role")
        if role_name in by_role:
            errors.append(f"{doctype_name}: duplicate permission row for {role_name}")
        by_role[role_name] = permission

    forbidden = policy.get("_forbidden", set())
    leaked = forbidden.intersection(by_role)
    if leaked:
        errors.append(f"{doctype_name}: legacy broad roles still have access: {sorted(leaked)}")

    for role_name, required_permissions in policy.items():
        if role_name.startswith("_"):
            continue
        permission = by_role.get(role_name)
        if permission is None:
            errors.append(f"{doctype_name}: missing management role {role_name}")
            continue
        missing_permissions = sorted(
            name for name in required_permissions if not permission.get(name)
        )
        if missing_permissions:
            errors.append(
                f"{doctype_name}: {role_name} missing {', '.join(missing_permissions)}"
            )
        if role_name != "Education Executive Manager" and permission.get("delete"):
            errors.append(f"{doctype_name}: {role_name} must not physically delete records")


WORKSPACE_POLICY = {
    "education_executive": "Education Executive Manager",
    "education_training": "Education Training Manager",
    "education_learners": "Education Learner Manager",
    "education_faculty": "Education Faculty Manager",
}
for workspace_name, expected_role in WORKSPACE_POLICY.items():
    workspace_path = (
        ROOT / "education" / "education" / "workspace"
        / workspace_name / f"{workspace_name}.json"
    )
    try:
        workspace = json.loads(workspace_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(f"{workspace_path.relative_to(ROOT)}: cannot validate workspace ({exc})")
        continue

    roles = [row.get("role") for row in workspace.get("roles", [])]
    if roles != [expected_role]:
        errors.append(
            f"{workspace_name}: expected only {expected_role}, found {roles}"
        )
    if workspace.get("module") != "Education":
        errors.append(f"{workspace_name}: workspace must belong to the Education module")
    if workspace.get("public") != 1 or workspace.get("is_hidden") != 0:
        errors.append(f"{workspace_name}: workspace must be visible to its assigned role")
    if workspace.get("type") != "Workspace":
        errors.append(f"{workspace_name}: invalid workspace type")

legacy_workspace_path = (
    ROOT / "education" / "education" / "workspace" / "education" / "education.json"
)
try:
    legacy_workspace = json.loads(legacy_workspace_path.read_text(encoding="utf-8"))
    legacy_roles = {row.get("role") for row in legacy_workspace.get("roles", [])}
    if legacy_roles != {"System Manager", "Education Executive Manager"}:
        errors.append(
            "legacy Education workspace must be restricted to executive administrators"
        )
except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
    errors.append(f"legacy Education workspace: cannot validate roles ({exc})")


NUMBER_CARD_POLICY = {
    "yarh_total_students": "Student",
    "yarh_total_courses": "Course",
    "yarh_total_faculty": "Faculty",
    "yarh_total_enrollments": "Course Enrollment",
    "yarh_total_applicants": "Student Applicant",
    "yarh_total_batches": "Student Batch Name",
    "yarh_total_sessions": "Subject Schedule",
    "yarh_total_assessments": "Assessment Result",
    "yarh_total_attendance": "Student Attendance",
}
for card_name, expected_doctype in NUMBER_CARD_POLICY.items():
    card_path = ROOT / "education" / "number_card" / card_name / f"{card_name}.json"
    try:
        card = json.loads(card_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(f"{card_path.relative_to(ROOT)}: cannot validate number card ({exc})")
        continue
    if card.get("doctype") != "Number Card" or card.get("type") != "Document Type":
        errors.append(f"{card_name}: invalid Number Card type")
    if card.get("document_type") != expected_doctype or card.get("function") != "Count":
        errors.append(f"{card_name}: expected a Count card for {expected_doctype}")
    if card.get("module") != "Education" or card.get("is_standard") != 1:
        errors.append(f"{card_name}: number card must be a standard Education asset")
    try:
        json.loads(card.get("filters_json") or "[]")
        json.loads(card.get("dynamic_filters_json") or "[]")
    except (TypeError, json.JSONDecodeError) as exc:
        errors.append(f"{card_name}: invalid filter JSON ({exc})")

WORKSPACE_CARD_POLICY = {
    "education_executive": {
        "yarh_total_students", "yarh_total_courses",
        "yarh_total_faculty", "yarh_total_enrollments",
    },
    "education_training": {
        "yarh_total_courses", "yarh_total_batches", "yarh_total_sessions",
        "yarh_total_attendance", "yarh_total_assessments",
    },
    "education_learners": {
        "yarh_total_students", "yarh_total_applicants",
        "yarh_total_enrollments", "yarh_total_batches",
    },
    "education_faculty": {
        "yarh_total_faculty", "yarh_total_sessions",
        "yarh_total_assessments", "yarh_total_attendance",
    },
}
for workspace_name, expected_cards in WORKSPACE_CARD_POLICY.items():
    workspace_path = (
        ROOT / "education" / "education" / "workspace"
        / workspace_name / f"{workspace_name}.json"
    )
    try:
        workspace = json.loads(workspace_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        continue
    actual_cards = {
        row.get("number_card_name") for row in workspace.get("number_cards", [])
    }
    if actual_cards != expected_cards:
        errors.append(
            f"{workspace_name}: KPI cards mismatch; expected {sorted(expected_cards)}, "
            f"found {sorted(actual_cards)}"
        )
    for card_name in actual_cards:
        if card_name not in NUMBER_CARD_POLICY:
            errors.append(f"{workspace_name}: unknown KPI card {card_name}")

print(f"Persian translation rows: {len(rows)}")
print(f"Doctype JSON files validated: {json_count}")
if errors:
    print("\n".join(f"ERROR: {item}" for item in errors), file=sys.stderr)
    sys.exit(1)
print("Persian localization asset checks passed.")
