"""Secure, feature-flagged launch bridge for OpenMAIC.

Only active learners with a submitted, running Course Enrollment may obtain a
one-time launch grant. OpenMAIC exchanges the grant using a dedicated Frappe
service account; browser-supplied identity and role claims are never trusted.
"""

import base64
import hashlib
import hmac
import secrets
import time

import frappe
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from frappe import _
from frappe.utils import add_to_date, get_datetime, now_datetime

GRANT_TTL_SECONDS = 60
ASSERTION_TTL_SECONDS = 300
ALLOWED_RETURN_PATHS = {"/classroom"}


def _config():
	return frappe.conf


def _require_enabled():
	if not _config().get("openmaic_enabled"):
		frappe.throw(_("درگاه کلاس هوشمند هنوز فعال نشده است."), frappe.ValidationError)


def _require_user():
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("برای ورود به کلاس هوشمند ابتدا وارد آموزش‌یار شوید."), frappe.PermissionError)
	return user


@frappe.whitelist()
def get_launchable_courses() -> list[dict]:
	"""List only running, submitted course enrollments belonging to the current learner."""
	_require_enabled()
	user = _require_user()
	student_rows = frappe.get_all(
		"Student",
		filters={"user": user},
		fields=["name"],
		limit_page_length=2,
	)
	if not student_rows:
		return []
	if len(student_rows) != 1:
		frappe.throw(_("پرونده فراگیر برای این حساب یکتا نیست."), frappe.PermissionError)

	return frappe.db.sql(
		"""
		SELECT
			enrollment.name AS enrollment,
			enrollment.course,
			course.course_name,
			enrollment.program,
			enrollment.academic_term,
			enrollment.enrollment_date
		FROM `tabCourse Enrollment` AS enrollment
		INNER JOIN `tabCourse` AS course ON course.name = enrollment.course
		WHERE enrollment.student = %s
			AND enrollment.docstatus = 1
			AND enrollment.status = 'Running'
		ORDER BY enrollment.enrollment_date DESC
		""",
		(student_rows[0].name,),
		as_dict=True,
	)


def _require_service_account():
	service_user = _config().get("openmaic_service_user")
	if not service_user or service_user in {"Guest", "Administrator"} or frappe.session.user != service_user:
		frappe.throw(_("اعتبار سرویس کلاس هوشمند معتبر نیست."), frappe.PermissionError)

	# The service identity calls only this whitelisted exchange endpoint. It must
	# have no application roles (Frappe's implicit "All" role is harmless), so a
	# misconfigured account cannot inherit broad document or administration access.
	roles = set(frappe.get_roles(service_user))
	if roles - {"All"}:
		frappe.throw(_("اعتبار سرویس کلاس هوشمند معتبر نیست."), frappe.PermissionError)


def _hash_grant(grant_code):
	return hashlib.sha256(grant_code.encode()).hexdigest()


def _normalize_return_path(return_path):
	if not isinstance(return_path, str) or return_path not in ALLOWED_RETURN_PATHS:
		frappe.throw(_("مسیر بازگشت درخواست‌شده مجاز نیست."), frappe.ValidationError)
	return return_path


def _opaque_id(kind, value, secret):
	if not secret or len(secret.encode()) < 32:
		raise ValueError("OpenMAIC subject HMAC key must contain at least 32 bytes")
	message = f"{kind}:{value}".encode()
	digest = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
	return f"{kind}:{digest}"


def _b64url_uint(value):
	length = max(1, (value.bit_length() + 7) // 8)
	return base64.urlsafe_b64encode(value.to_bytes(length, "big")).rstrip(b"=").decode("ascii")


def _load_private_key(config):
	pem = config.get("openmaic_jwt_private_key")
	if not pem:
		raise ValueError("OpenMAIC JWT signing key is not configured")
	if isinstance(pem, str):
		pem = pem.replace("\\n", "\n").encode("utf-8")
	private_key = serialization.load_pem_private_key(pem, password=None)
	if not isinstance(private_key, RSAPrivateKey) or private_key.key_size < 3072:
		raise ValueError("OpenMAIC signing key must be RSA with at least 3072 bits")
	return private_key


def _build_assertion(grant, config, now=None):
	issuer = config.get("openmaic_jwt_issuer")
	audience = config.get("openmaic_jwt_audience")
	kid = config.get("openmaic_jwt_kid")
	subject_key = config.get("openmaic_subject_hmac_key")
	if not all((issuer, audience, kid, subject_key)):
		raise ValueError("OpenMAIC issuer, audience, kid and subject key are required")

	private_key = _load_private_key(config)
	if not isinstance(private_key, RSAPrivateKey):
		raise ValueError("OpenMAIC signing key must be an RSA private key")

	now = int(now if now is not None else time.time())
	payload = {
		"iss": issuer,
		"aud": audience,
		"sub": _opaque_id("edu-user", grant.user, subject_key),
		"iat": now,
		"nbf": now,
		"exp": now + ASSERTION_TTL_SECONDS,
		"jti": secrets.token_urlsafe(24),
		"role": grant.role,
		"course_id": _opaque_id("edu-course", grant.course, subject_key),
		"return_path": grant.return_path,
	}
	token = jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": kid, "typ": "JWT"})
	return token, payload


def _build_jwk(config):
	private_key = _load_private_key(config)
	if private_key.__class__.__name__ != "RSAPrivateKey":
		raise ValueError("OpenMAIC signing key must be an RSA private key")
	public_numbers = private_key.public_key().public_numbers()
	return {
		"kty": "RSA",
		"use": "sig",
		"alg": "RS256",
		"kid": config.get("openmaic_jwt_kid"),
		"n": _b64url_uint(public_numbers.n),
		"e": _b64url_uint(public_numbers.e),
	}


@frappe.whitelist(methods=["POST"])
def create_launch_grant(course: str, return_path: str = "/classroom") -> dict:
	"""Create a short-lived grant for the current learner and an active course."""
	_require_enabled()
	user = _require_user()
	return_path = _normalize_return_path(return_path)

	student_rows = frappe.get_all(
		"Student",
		filters={"user": user},
		fields=["name"],
		limit_page_length=2,
	)
	if len(student_rows) != 1:
		frappe.throw(_("پرونده فراگیر معتبر برای این حساب پیدا نشد."), frappe.PermissionError)

	student = student_rows[0].name
	if not frappe.db.exists("Course", course):
		frappe.throw(_("دوره موردنظر در دسترس نیست."), frappe.PermissionError)

	enrollment = frappe.db.get_value(
		"Course Enrollment",
		{"student": student, "course": course, "docstatus": 1, "status": "Running"},
		"name",
	)
	if not enrollment:
		frappe.throw(_("برای ورود به این کلاس ثبت‌نام فعال ندارید."), frappe.PermissionError)

	launch_url = _config().get("openmaic_launch_url")
	if not launch_url or not launch_url.startswith("https://"):
		frappe.throw(_("نشانی امن کلاس هوشمند پیکربندی نشده است."), frappe.ValidationError)

	grant_code = secrets.token_urlsafe(32)
	expires_at = add_to_date(now_datetime(), seconds=GRANT_TTL_SECONDS)
	frappe.get_doc(
		{
			"doctype": "OpenMAIC Launch Grant",
			"grant_hash": _hash_grant(grant_code),
			"user": user,
			"student": student,
			"course": course,
			"role": "learner",
			"return_path": return_path,
			"expires_at": expires_at,
		}
	).insert(ignore_permissions=True)

	return {
		"grant_code": grant_code,
		"expires_in": GRANT_TTL_SECONDS,
		"launch_url": launch_url,
	}


@frappe.whitelist(methods=["POST"])
def exchange_launch_grant(grant_code: str) -> dict:
	"""Exchange a one-time grant for a server-to-server signed assertion."""
	_require_enabled()
	_require_service_account()

	if not isinstance(grant_code, str) or not 40 <= len(grant_code) <= 128:
		frappe.throw(_("کد ورود معتبر نیست یا منقضی شده است."), frappe.PermissionError)

	grant_hash = _hash_grant(grant_code)
	rows = frappe.db.sql(
		"""
		SELECT name, user, student, course, role, return_path, expires_at, consumed_at
		FROM `tabOpenMAIC Launch Grant`
		WHERE grant_hash = %s
		FOR UPDATE
		""",
		(grant_hash,),
		as_dict=True,
	)
	if not rows:
		frappe.throw(_("کد ورود معتبر نیست یا منقضی شده است."), frappe.PermissionError)

	grant = rows[0]
	if grant.consumed_at or get_datetime(grant.expires_at) <= now_datetime():
		frappe.throw(_("کد ورود معتبر نیست یا منقضی شده است."), frappe.PermissionError)

	# Re-check the enrollment at exchange time, not only when the grant was issued.
	if not frappe.db.exists(
		"Course Enrollment",
		{"student": grant.student, "course": grant.course, "docstatus": 1, "status": "Running"},
	):
		frappe.throw(_("دسترسی این ثبت‌نام دیگر معتبر نیست."), frappe.PermissionError)

	try:
		assertion, payload = _build_assertion(grant, _config())
	except (TypeError, ValueError, jwt.PyJWTError):
		frappe.log_error(
			title="OpenMAIC signing configuration error",
			message="OpenMAIC assertion could not be issued; sensitive configuration was not logged.",
		)
		frappe.throw(_("درگاه کلاس هوشمند به‌درستی پیکربندی نشده است."), frappe.ValidationError)

	# The row lock serializes concurrent exchanges. The request transaction commits
	# the consume marker together with the successful response.
	frappe.db.set_value(
		"OpenMAIC Launch Grant",
		grant.name,
		"consumed_at",
		now_datetime(),
		update_modified=False,
	)

	return {
		"assertion": assertion,
		"token_type": "Bearer",
		"expires_in": ASSERTION_TTL_SECONDS,
		"subject": payload["sub"],
		"roles": [grant.role],
		"course_id": payload["course_id"],
	}


# Public by design: JWKS contains only the active public verification key.
@frappe.whitelist(allow_guest=True)  # nosemgrep: frappe-semgrep-rules.rules.security.guest-whitelisted-method
def jwks() -> dict:
	"""Publish only the active public signing key for OpenMAIC verification."""
	_require_enabled()
	try:
		jwk = _build_jwk(_config())
	except (TypeError, ValueError):
		frappe.log_error(
			title="OpenMAIC JWKS configuration error",
			message="OpenMAIC public key could not be derived; sensitive configuration was not logged.",
		)
		frappe.throw(_("کلید عمومی درگاه کلاس هوشمند آماده نیست."), frappe.ValidationError)
	if not jwk["kid"]:
		frappe.throw(_("شناسه کلید درگاه کلاس هوشمند تنظیم نشده است."), frappe.ValidationError)
	return {"keys": [jwk]}
