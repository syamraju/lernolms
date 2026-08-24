# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""Remove the throwaway accounts and content that test runs leave behind.

Why this exists: every suite run against a dev site creates its own users,
courses and batches, and nothing ever removes them. Inside a single day the site
here accumulated 81 stray accounts against 12 real ones. That is not cosmetic —
the user list stops being readable, "who is enrolled" answers become noise, and
`Throttled` starts firing in `setUp` because frappe caps user creation site-wide
per hour and the cap counts the corpses too.

Run it with:

	bench --site lms.localhost purge-test-data          # prints what it would do
	bench --site lms.localhost purge-test-data --yes    # actually deletes

This deletes users, so the safety is layered rather than trusted to one check:

1. **developer_mode.** Same guard as `lms.lms.dev_fixtures`, and for the same
   reason: the only thing separating a convenience command from mass user
   deletion on a production LMS. It raises rather than warns, and there is
   deliberately no force flag.
2. **Opt-in by domain, never by exclusion.** The targets are accounts under
   `TEST_EMAIL_DOMAINS`, minus an explicit protect list. The tempting inverse —
   "delete everything that is not on the keep list" — silently swallows every
   real account somebody adds later, and it fails in the one direction you can't
   undo.
3. **An age floor.** This dev site is worked on by several sessions at once. An
   account created seconds ago probably belongs to a suite that is running right
   now, and deleting its fixtures mid-run turns a passing test into a baffling
   failure somebody else has to chase.

Nothing here commits. The command does that once at the end, which also keeps
`FrappeTestCase`'s per-test rollback able to undo anything the tests delete.
"""

import frappe
from frappe import _

from lms.lms.dev_fixtures import DEV_USERS

#: Domains that exist only inside test fixtures. An address outside these is
#: never a candidate, whatever else it looks like.
TEST_EMAIL_DOMAINS = ("example.com", "fixtures.test")

#: Accounts that live at a test domain but are committed demo content, not
#: leftovers — they own the demo course a fresh dev site is meant to show.
#: Kept in sync with lms/demo/demo_data.py by test_dev_cleanup.
DEMO_USERS = frozenset(
	{
		"ash@ipp.com",
		"john.doe@example.com",
		"jane.smith@example.com",
		"jannat@example.com",
	}
)

RESERVED_USERS = frozenset({"Administrator", "Guest"})

#: Long enough to cover a suite that is mid-run, short enough to still be useful
#: immediately after one finishes.
DEFAULT_MIN_AGE_MINUTES = 5

#: Documents that exist only as a per-user side effect. Deleting the user and
#: leaving these behind is worse than not cleaning up at all: the rows survive
#: pointing at a name that no longer resolves, and every join over them starts
#: returning blanks instead of an error anybody would notice.
PER_USER_DOCS = (
	("LMS Enrollment", "member"),
	("LMS Batch Enrollment", "member"),
	("LMS Course Progress", "member"),
	("Course Evaluator", "evaluator"),
	("Notification Settings", "user"),
	("Notification Log", "for_user"),
	("Notification Log", "from_user"),
	("DocShare", "user"),
	("Contact", "user"),
	("Permission Log", "changed_by"),
)

#: Child tables naming whoever is responsible for a course or a batch. A parent
#: left with none of these is unreachable in the UI and un-fixable from it.
STAFF_TABLES = (("Course Instructor", "instructor"), ("Batch Moderator", "moderator"))


def _assert_developer_mode():
	if not frappe.conf.get("developer_mode"):
		frappe.throw(
			_(
				"lms.lms.dev_cleanup refuses to run without developer_mode. "
				"It deletes user accounts in bulk and is only ever meant for a dev site. "
				"Enable it with: bench --site <site> set-config developer_mode 1"
			)
		)


def protected_users() -> set[str]:
	"""Accounts this command must never touch, whatever domain they sit at."""
	return set(RESERVED_USERS) | set(DEMO_USERS) | {spec["email"] for spec in DEV_USERS}


def find_test_users(min_age_minutes: int = DEFAULT_MIN_AGE_MINUTES) -> tuple[list[str], list[str]]:
	"""Return (deletable, skipped_because_too_recent).

	Both lists are returned rather than just the first because "we left these
	alone and why" is the half of the summary that stops somebody re-running the
	command in a loop wondering why the count never reaches zero.
	"""
	from frappe.utils import add_to_date, now_datetime

	protected = protected_users()
	candidates = [
		u
		for u in frappe.get_all("User", pluck="name")
		if u not in protected and u.rpartition("@")[2] in TEST_EMAIL_DOMAINS
	]

	if not min_age_minutes:
		return sorted(candidates), []

	cutoff = add_to_date(now_datetime(), minutes=-min_age_minutes)
	recent = set(frappe.get_all("User", filters={"creation": [">", cutoff]}, pluck="name"))
	return sorted(u for u in candidates if u not in recent), sorted(u for u in candidates if u in recent)


def find_orphaned_parents(users: list[str]) -> list[tuple[str, str]]:
	"""Courses and batches that deleting `users` would leave with nobody running them.

	`parenttype` is read from the row rather than assumed: Course Instructor is a
	child table of both LMS Course and LMS Batch, so assuming "course" silently
	skips every batch — which is exactly the bug that made a first pass at this
	leave four headless batches behind.
	"""
	found = set()
	for doctype, fieldname in STAFF_TABLES:
		if not frappe.db.table_exists(doctype):
			continue
		rows = frappe.get_all(doctype, filters={fieldname: ["in", users]}, fields=["parent", "parenttype"])
		for parenttype, parent in {(r.parenttype, r.parent) for r in rows}:
			if not parenttype or not frappe.db.exists(parenttype, parent):
				continue
			remaining = frappe.db.count(doctype, {"parent": parent, fieldname: ["not in", users]})
			if not remaining:
				found.add((parenttype, parent))
	return sorted(found)


def _maybe_commit(commit: bool) -> None:
	if commit:
		# Deliberate, and not a request handler: this is a bench command that deletes
		# users in batches, and each batch has to survive the next one failing. A purge
		# that rolled everything back on the last error would leave the site in exactly
		# the state it was called to fix. Only the --yes path reaches here; dry_run
		# never calls it with commit=True.
		frappe.db.commit()  # nosemgrep


def _undo(save_point: str) -> None:
	"""Unwind the failed attempt, tolerating a savepoint that is already gone.

	`frappe.delete_doc` can unwind the transaction itself on its way out, which
	releases every savepoint under it. Rolling back to one that no longer exists
	raises 1305 and kills the run — the failure this is here to survive.
	"""
	try:
		frappe.db.rollback(save_point=save_point)
	except Exception:
		pass


def _delete(doctype: str, name: str, log: dict) -> None:
	"""Delete one document, falling back to `force` when a link check blocks it.

	The fallback is not laziness. These documents are cross-linked in ways that no
	deletion order untangles — a batch references a course that references an
	instructor row on the batch — and the whole target set is going away in the
	same pass, so a dangling link mid-run is not a reason to abandon it.

	Each attempt runs inside a savepoint. A bare `frappe.db.rollback()` here would
	discard every deletion made so far in the run, not just the one that failed,
	and would take the caller's uncommitted work with it. A test caught exactly
	that: the failed first attempt rolled the test's own fixtures out from under
	it, and the assertions then passed for the wrong reason.
	"""
	save_point = "lms_purge_delete"
	failure = ""
	for force in (False, True):
		frappe.db.savepoint(save_point)
		try:
			# The caller is a bench command gated on developer_mode, running as
			# Administrator with no session to check against, so DocPerms have nothing
			# to say here. What decides whether a document may go is protected_users()
			# and find_orphaned_parents() above, not the permission model.
			# nosemgrep: lms-unjustified-ignore-permissions - bench command, developer_mode only, runs as Administrator
			frappe.delete_doc(doctype, name, ignore_permissions=True, force=force, delete_permanently=True)
			log[doctype] = log.get(doctype, 0) + 1
			return
		except Exception as e:
			_undo(save_point)
			failure = f"{doctype} {name}: {type(e).__name__}: {e}"
	log.setdefault("failed", []).append(failure)


def purge(
	dry_run: bool = True,
	min_age_minutes: int = DEFAULT_MIN_AGE_MINUTES,
	users: list[str] | None = None,
	commit: bool = False,
) -> dict:
	"""Delete the test users and the content they orphan. Commits nothing.

	`users` is an explicit override for tests and one-off scripted runs; leaving
	it None discovers them. Without it a test could only exercise this against
	every fixture on the site, including ones belonging to whatever else is
	running.

	`commit` is off by default so that `FrappeTestCase` can roll the whole thing
	back. The command turns it on: a purge is not one atomic act, and committing
	as it goes means a document that refuses to die costs its own deletion rather
	than every deletion made before it.
	"""
	_assert_developer_mode()

	if users is None:
		users, skipped = find_test_users(min_age_minutes)
	else:
		users, skipped = sorted(users), []

	orphans = find_orphaned_parents(users)
	summary = {"users": users, "skipped_recent": skipped, "orphaned": orphans, "deleted": {}}
	if dry_run or not users:
		return summary

	log: dict = {}
	# Batches first: a batch points at courses, so the reverse order spends the
	# fallback on links that would have resolved themselves.
	for doctype, name in sorted(orphans, key=lambda pair: pair[0] != "LMS Batch"):
		_delete(doctype, name, log)
	_maybe_commit(commit)

	for doctype, fieldname in PER_USER_DOCS:
		if not frappe.db.table_exists(doctype):
			continue
		for name in frappe.get_all(doctype, filters={fieldname: ["in", users]}, pluck="name"):
			if frappe.db.exists(doctype, name):
				_delete(doctype, name, log)
		_maybe_commit(commit)

	for user in users:
		_delete("User", user, log)
	_maybe_commit(commit)

	summary["deleted"] = log
	return summary
