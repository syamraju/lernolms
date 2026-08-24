"""Run the whole showcase, in the one order that works.

The order is not stylistic. Each stage depends on rows the stage before it
created, and several controllers enforce that dependency rather than tolerating
it — a certificate refuses to be issued to somebody who is not enrolled, a
student event refuses to invite somebody who is not on the course, an
appointment refuses a slot outside published office hours. Reordering this list
does not produce a worse demo; it produces a traceback.

    people    → accounts exist before anything can be owned by them
    catalog   → courses exist before anybody can enrol
    programs  → a program is a list of courses
    learning  → enrollments and progress; everything below reads them
    batches   → cohorts, and the chat channels their hook creates
    credentials → certificates, gated on the progress `learning` recorded
    scheduling  → events, gated on the enrollment `learning` recorded
    messaging   → posts into the channels `batches` caused to exist
    discussions → batch and lesson Q&A threads, a separate store from chat
    commerce    → payments and badges, which depend on people and courses

Everything commits at the end rather than per stage. A half-seeded site is
harder to reason about than an unseeded one, and re-running after a failure is
free by design.
"""

from __future__ import annotations

import frappe

from . import (
	batches,
	catalog,
	commerce,
	credentials,
	discussions,
	learning,
	messaging,
	people,
	programs,
	scheduling,
)
from .common import DEMO_PASSWORD, assert_dev_site


def seed_showcase(quiet: bool = False) -> dict:
	"""Build the full demo dataset. Safe to run repeatedly.

	Returns a summary dict so a caller — a test, or a script — can assert on what
	was built rather than parse the printed report.
	"""
	assert_dev_site()

	accounts = people.seed_people()
	built = catalog.seed_catalog()
	program = programs.seed_programs()
	progress = learning.seed_learning(built)
	cohorts = batches.seed_batches(built)
	awards = credentials.seed_credentials(built, cohorts)
	calendar = scheduling.seed_scheduling()
	chat = messaging.seed_messaging(cohorts)
	threads = discussions.seed_discussions()
	money = commerce.seed_commerce()

	frappe.db.commit()

	summary = {
		"accounts": accounts,
		"courses": [course.name for course in built["courses"]],
		"program": program["program"].name,
		"enrollments": len(progress["enrollments"]),
		"batches": [cohorts[key].name for key in ("running", "upcoming", "finished")],
		"certificates": len(awards["certificates"]),
		"evaluations": len(awards["evaluations"]),
		"appointments": len(calendar["appointments"]),
		"events": len(calendar["events"]),
		"messages": chat["messages"],
		"direct_messages": chat["direct_messages"],
		"discussion_topics": threads["topics"],
		"payments": len(money["payments"]),
		"badges": len(money["badges"]),
	}

	if not quiet:
		_report(summary)

	return summary


def _report(summary: dict):
	"""Print what to log in as and what to click. The seeder's real output.

	A count of rows tells somebody the script worked. A list of accounts and what
	each one can show tells them how to give the demo, which is the thing they
	actually came for.
	"""
	print("\n" + "=" * 72)
	print("Learno demo data seeded")
	print("=" * 72)
	print(f"\nEvery account below signs in with the password: {DEMO_PASSWORD}\n")

	for email, role, sees in WALKTHROUGH:
		print(f"  {email:<28} {role}")
		print(f"  {'':<28} {sees}\n")

	print("-" * 72)
	print("Built:")
	print(f"  courses        {len(summary['courses'])}  (3 published, 1 draft)")
	print(f"  program        {summary['program']}")
	print(f"  batches        {len(summary['batches'])}  (running, upcoming, finished)")
	print(f"  enrollments    {summary['enrollments']}")
	print(f"  certificates   {summary['certificates']}")
	print(f"  evaluations    {summary['evaluations']}")
	print(f"  appointments   {summary['appointments']}")
	print(f"  events         {summary['events']}")
	print(f"  chat messages  {summary['messages']} in channels, {summary['direct_messages']} direct")
	print(f"  discussions    {summary['discussion_topics']} threads")
	print(f"  payments       {summary['payments']}")
	print(f"  badges         {summary['badges']}")
	print("-" * 72 + "\n")


#: Who to log in as, and what each account is worth showing. Kept next to the
#: seeder rather than in a wiki so it goes stale at the same rate as the data.
WALKTHROUGH = (
	(
		"student@learno.test",
		"Learner  →  /learn",
		"Dashboard with a course in progress, calendar with classes and office hours, "
		"chats, materials, a certificate, and a pending evaluation.",
	),
	(
		"instructor@learno.test",
		"Course Creator",
		"Owns three courses including a half-written draft, an assignment inbox with "
		"graded and ungraded work, published office hours, and booked appointments.",
	),
	(
		"nadia@learno.test",
		"Course Creator (second)",
		"Owns the paid course. Shows that an author sees their own catalogue, not "
		"everybody else's.",
	),
	(
		"evaluator@learno.test",
		"Batch Evaluator",
		"A bookable weekly schedule, upcoming evaluation slots, past pass/fail "
		"verdicts, and unmarked written quiz submissions.",
	),
	(
		"moderator@learno.test",
		"Moderator",
		"Runs all three cohorts: roster, timetable, live classes, announcements, "
		"assessments, certificates and batch feedback.",
	),
	(
		"sysadmin@learno.test",
		"System Manager",
		"Everything above plus platform statistics, users, data import and settings.",
	),
	(
		"priya@learno.test",
		"Learner (completed)",
		"The finished-course view: 100% progress, certificate issued, badges awarded, "
		"a passed evaluation and a paid enrollment with a coupon.",
	),
)
