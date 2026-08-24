# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""What `bench purge-test-data` must and must not delete.

The tests are written around the ways bulk user deletion goes wrong, because
every one of them is unrecoverable on a site without a backup: taking an account
that only looked like a fixture, taking the demo content a fresh site is
supposed to show, or taking a suite's fixtures out from under it while it runs.
"""

import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.lms.dev_cleanup import (
	DEMO_USERS,
	find_orphaned_parents,
	find_test_users,
	protected_users,
	purge,
)
from lms.lms.dev_fixtures import DEV_USERS
from lms.lms.test_batch_access import _batch, _user


class TestWhatIsSafeToDelete(FrappeTestCase):
	def test_an_address_outside_the_test_domains_is_never_a_candidate(self):
		"""The failure that has no undo: a real account that pattern-matched."""
		real = _user("cleanup-keeps-real-people@oxium.org")
		fixture = _user("cleanup-takes-fixtures@example.com")

		targets, _ = find_test_users(min_age_minutes=0)

		self.assertIn(fixture, targets)
		self.assertNotIn(real, targets)

	def test_the_demo_accounts_survive(self):
		"""They sit at example.com but own the course a fresh dev site shows."""
		targets, skipped = find_test_users(min_age_minutes=0)

		for demo in DEMO_USERS:
			self.assertNotIn(demo, targets)
			self.assertNotIn(demo, skipped)

	def test_the_named_dev_logins_survive(self):
		"""Deleting these would silently undo lms.lms.dev_fixtures."""
		for spec in DEV_USERS:
			self.assertIn(spec["email"], protected_users())

	def test_administrator_and_guest_survive(self):
		for reserved in ("Administrator", "Guest"):
			self.assertIn(reserved, protected_users())

	def test_the_demo_list_still_matches_demo_data(self):
		"""A demo account added over there and not here becomes deletable here.

		Reading the source rather than importing it: create_demo_data() writes to
		the database, so importing the emails is not free.
		"""
		source = Path(__file__).parent.parent / "demo" / "demo_data.py"
		declared = set(re.findall(r'email="([^"]+)"', source.read_text()))

		self.assertTrue(declared, "found no demo emails to check — did demo_data.py move?")
		self.assertEqual(declared - DEMO_USERS, set())


class TestLeavingLiveTestRunsAlone(FrappeTestCase):
	def test_an_account_created_seconds_ago_is_skipped(self):
		"""Several sessions share this dev site; a new fixture may be in use."""
		fresh = _user("cleanup-mid-run@example.com")

		targets, skipped = find_test_users(min_age_minutes=5)

		self.assertIn(fresh, skipped)
		self.assertNotIn(fresh, targets)

	def test_the_age_floor_can_be_lifted(self):
		fresh = _user("cleanup-no-floor@example.com")

		targets, skipped = find_test_users(min_age_minutes=0)

		self.assertIn(fresh, targets)
		self.assertEqual(skipped, [])


class TestPurging(FrappeTestCase):
	def setUp(self):
		super().setUp()
		# Every case here calls purge(), which refuses to run without developer_mode.
		# The dev site this was written on has it set, so the guard never fired
		# locally; CI does not, and all four errored on the guard rather than on
		# anything about purging. Turn it on explicitly for the duration so these
		# assert about the code and not about how the runner happens to be
		# configured. TestTheProductionGuard below covers the refusal itself.
		developer_mode = patch.dict(frappe.conf, {"developer_mode": 1})
		developer_mode.start()
		self.addCleanup(developer_mode.stop)

	def test_a_dry_run_deletes_nothing(self):
		user = _user("cleanup-dry-run@example.com")

		summary = purge(dry_run=True, users=[user])

		self.assertIn(user, summary["users"])
		self.assertEqual(summary["deleted"], {})
		self.assertTrue(frappe.db.exists("User", user))

	def test_the_user_and_its_contact_go_together(self):
		"""A Contact left pointing at a deleted user reads as a blank, not an error."""
		user = _user("cleanup-with-contact@example.com")
		self.assertTrue(frappe.db.exists("Contact", {"user": user}))

		summary = purge(dry_run=False, users=[user])

		failures = summary["deleted"].get("failed", [])
		self.assertFalse(frappe.db.exists("User", user), failures)
		self.assertFalse(frappe.db.exists("Contact", {"user": user}), failures)

	def test_a_batch_left_with_no_staff_goes_too(self):
		"""Otherwise the batch survives unreachable: no staff, so nobody can open
		it, and nobody can add staff to it from the UI either."""
		user = _user("cleanup-sole-instructor@example.com")
		batch = _batch("Cleanup Sole Instructor Cohort", user)

		self.assertIn(("LMS Batch", batch), find_orphaned_parents([user]))
		summary = purge(dry_run=False, users=[user])

		self.assertFalse(frappe.db.exists("LMS Batch", batch), summary["deleted"].get("failed", []))

	def test_a_batch_that_keeps_an_instructor_stays(self):
		"""The other half: a shared batch is not collateral."""
		leaving = _user("cleanup-one-of-two@example.com")
		staying = _user("cleanup-stays@oxium.org")
		batch = _batch(
			"Cleanup Shared Cohort",
			staying,
			instructors=[{"instructor": staying}, {"instructor": leaving}],
		)

		self.assertEqual(find_orphaned_parents([leaving]), [])
		purge(dry_run=False, users=[leaving])

		self.assertTrue(frappe.db.exists("LMS Batch", batch))


class TestTheProductionGuard(FrappeTestCase):
	def test_it_refuses_to_run_without_developer_mode(self):
		"""The one check standing between a dev convenience and mass deletion."""
		with patch.dict(frappe.conf, {"developer_mode": 0}):
			with self.assertRaises(frappe.ValidationError):
				purge(dry_run=True)
