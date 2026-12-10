import time
from unittest.mock import Mock, patch

import frappe
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from frappe.tests.utils import FrappeTestCase

from education.api.openmaic import (
	_build_assertion,
	_build_jwk,
	_hash_grant,
	_normalize_return_path,
	_opaque_id,
	_require_enabled,
	_require_service_account,
	_require_user,
	get_launchable_courses,
)


class TestOpenMAICHelpers(FrappeTestCase):
	def setUp(self):
		self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
		self.private_pem = self.private_key.private_bytes(
			encoding=serialization.Encoding.PEM,
			format=serialization.PrivateFormat.PKCS8,
			encryption_algorithm=serialization.NoEncryption(),
		).decode("utf-8")
		self.config = {
			"openmaic_jwt_private_key": self.private_pem,
			"openmaic_jwt_issuer": "https://education.example.invalid",
			"openmaic_jwt_audience": "openmaic",
			"openmaic_jwt_kid": "test-key-1",
			"openmaic_subject_hmac_key": "test-only-subject-key-material-32-bytes-minimum",
		}

	def test_grant_hash_is_one_way_sha256_hex(self):
		self.assertEqual(len(_hash_grant("opaque-test-grant")), 64)
		self.assertNotEqual(_hash_grant("opaque-test-grant"), "opaque-test-grant")

	def test_return_path_is_allowlisted(self):
		self.assertEqual(_normalize_return_path("/classroom"), "/classroom")
		for path in ("https://attacker.invalid", "//attacker.invalid", "/classroom?next=x", "../admin"):
			with self.assertRaises(frappe.ValidationError):
				_normalize_return_path(path)

	def test_subject_is_stable_and_pseudonymous(self):
		first = _opaque_id("edu-user", "learner@example.invalid", "test-secret-material-32-bytes-minimum")
		second = _opaque_id("edu-user", "learner@example.invalid", "test-secret-material-32-bytes-minimum")
		other_key = _opaque_id(
			"edu-user", "learner@example.invalid", "rotated-secret-material-32-bytes-minimum"
		)
		self.assertEqual(first, second)
		self.assertNotEqual(first, other_key)
		self.assertNotIn("learner@example.invalid", first)

	def test_assertion_is_rs256_and_has_limited_claims(self):
		grant = Mock(
			user="learner@example.invalid",
			role="learner",
			course="COURSE-001",
			return_path="/classroom",
		)
		token, payload = _build_assertion(grant, self.config, now=int(time.time()))
		decoded = jwt.decode(
			token,
			self.private_key.public_key(),
			algorithms=["RS256"],
			audience="openmaic",
			issuer="https://education.example.invalid",
		)
		self.assertEqual(decoded, payload)
		self.assertEqual(decoded["role"], "learner")
		self.assertEqual(decoded["exp"] - decoded["iat"], 300)
		self.assertNotIn("email", decoded)
		self.assertNotIn("national_id", decoded)

	def test_jwks_contains_only_public_rsa_material(self):
		jwk = _build_jwk(self.config)
		self.assertEqual(jwk["kty"], "RSA")
		self.assertEqual(jwk["alg"], "RS256")
		self.assertEqual(jwk["kid"], "test-key-1")
		self.assertNotIn("d", jwk)
		self.assertNotIn("p", jwk)
		self.assertNotIn("q", jwk)

	def test_gateway_is_disabled_unless_explicitly_enabled(self):
		with patch("education.api.openmaic._config", return_value={"openmaic_enabled": False}):
			with self.assertRaises(frappe.ValidationError):
				_require_enabled()

	def test_launchable_courses_are_limited_to_current_student_enrollments(self):
		rows = [
			{
				"enrollment": "EDU-CE-2026-00001",
				"course": "CYBER-101",
				"course_name": "مبانی امنیت سایبری",
				"program": "Cybersecurity",
				"academic_term": "2026-A",
			}
		]
		with (
			patch("education.api.openmaic._require_enabled"),
			patch("education.api.openmaic._require_user", return_value="learner@example.invalid"),
			patch("education.api.openmaic.frappe.get_all", return_value=[frappe._dict(name="STU-001")]),
			patch("education.api.openmaic.frappe.db.sql", return_value=rows) as query,
		):
			result = get_launchable_courses()

		self.assertEqual(result, rows)
		self.assertEqual(query.call_args.args[1], ("STU-001",))
		self.assertIn("enrollment.docstatus = 1", query.call_args.args[0])
		self.assertIn("enrollment.status = 'Running'", query.call_args.args[0])

	def test_launchable_courses_return_empty_when_user_has_no_student_record(self):
		with (
			patch("education.api.openmaic._require_enabled"),
			patch("education.api.openmaic._require_user", return_value="staff@example.invalid"),
			patch("education.api.openmaic.frappe.get_all", return_value=[]),
			patch("education.api.openmaic.frappe.db.sql") as query,
		):
			self.assertEqual(get_launchable_courses(), [])
		query.assert_not_called()

	def test_launchable_courses_reject_ambiguous_student_identity(self):
		with (
			patch("education.api.openmaic._require_enabled"),
			patch("education.api.openmaic._require_user", return_value="learner@example.invalid"),
			patch(
				"education.api.openmaic.frappe.get_all",
				return_value=[frappe._dict(name="STU-001"), frappe._dict(name="STU-002")],
			),
		):
			with self.assertRaises(frappe.PermissionError):
				get_launchable_courses()

	def test_guest_cannot_create_a_launch_grant(self):
		with patch("frappe.session.user", "Guest"):
			with self.assertRaises(frappe.PermissionError):
				_require_user()

	def test_only_configured_service_account_can_exchange_grants(self):
		config = {"openmaic_service_user": "openmaic-service@example.invalid"}
		with (
			patch("education.api.openmaic._config", return_value=config),
			patch("frappe.session.user", "ordinary-user@example.invalid"),
		):
			with self.assertRaises(frappe.PermissionError):
				_require_service_account()

		with (
			patch("education.api.openmaic._config", return_value=config),
			patch("frappe.session.user", "openmaic-service@example.invalid"),
			patch("frappe.get_roles", return_value=["All"]),
		):
			_require_service_account()

	def test_service_account_with_any_application_role_is_rejected(self):
		config = {"openmaic_service_user": "openmaic-service@example.invalid"}
		with (
			patch("education.api.openmaic._config", return_value=config),
			patch("frappe.session.user", "openmaic-service@example.invalid"),
			patch("frappe.get_roles", return_value=["All", "Website User"]),
		):
			with self.assertRaises(frappe.PermissionError):
				_require_service_account()

	def test_administrator_cannot_be_configured_as_openmaic_service(self):
		config = {"openmaic_service_user": "Administrator"}
		with (
			patch("education.api.openmaic._config", return_value=config),
			patch("frappe.session.user", "Administrator"),
		):
			with self.assertRaises(frappe.PermissionError):
				_require_service_account()

	def test_short_subject_hmac_key_is_rejected(self):
		grant = Mock(
			user="learner@example.invalid",
			role="learner",
			course="COURSE-001",
			return_path="/classroom",
		)
		config = {**self.config, "openmaic_subject_hmac_key": "too-short"}
		with self.assertRaises(ValueError):
			_build_assertion(grant, config)

	def test_rsa_key_below_minimum_strength_is_rejected(self):
		weak_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
		weak_pem = weak_key.private_bytes(
			encoding=serialization.Encoding.PEM,
			format=serialization.PrivateFormat.PKCS8,
			encryption_algorithm=serialization.NoEncryption(),
		).decode("utf-8")
		config = {**self.config, "openmaic_jwt_private_key": weak_pem}
		with self.assertRaises(ValueError):
			_build_jwk(config)
