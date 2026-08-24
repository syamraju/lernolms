"""Getting certified: the evaluator, their queue, and the certificates that result.

Certification is the one flow in the product that spans three roles end to end —
a learner books a slot, an evaluator marks it, and a certificate appears on a
public verification page. Demoing it convincingly means every stage has to exist
at once: a booking that has not happened yet, one being marked, one that passed,
one that failed, and certificates already issued and verifiable.

Certificates are the fussiest documents here. `LMSCertificate.validate_criteria`
refuses to issue a course certificate to anybody below 100% progress, which is
correct and is also why the course certificates below are issued only to the two
learners `learning.PROGRESS_PLAN` actually takes to the end. Everybody else gets
a **batch** certificate, which is gated on cohort membership instead.
"""

from __future__ import annotations

import frappe

from .catalog import HYDRAULICS, SAFETY
from .common import as_user, days, find_or_create, upsert
from .people import EVALUATOR, MODERATOR, STUDENT


def seed_credentials(catalog: dict, cohorts: dict) -> dict:
	evaluator = _evaluator()
	_attach_evaluator_to_courses()
	requests = _certificate_requests()
	evaluations = _evaluations()
	certificates = _certificates(cohorts)

	return {
		"evaluator": evaluator,
		"requests": requests,
		"evaluations": evaluations,
		"certificates": certificates,
	}


def _evaluator():
	"""The evaluator's bookable week.

	Without a schedule the booking wizard has no slots to offer, so the learner
	side of certification cannot be demoed at all — this is the record that makes
	the whole flow reachable from the UI.
	"""
	return upsert(
		"Course Evaluator",
		EVALUATOR,
		{
			"evaluator": EVALUATOR,
			"full_name": frappe.db.get_value("User", EVALUATOR, "full_name"),
			"username": frappe.db.get_value("User", EVALUATOR, "username"),
		},
		{
			"schedule": [
				{"day": "Tuesday", "start_time": "10:00:00", "end_time": "13:00:00"},
				{"day": "Thursday", "start_time": "14:00:00", "end_time": "17:00:00"},
				{"day": "Friday", "start_time": "10:00:00", "end_time": "12:00:00"},
			],
			"courses": [
				{"course": HYDRAULICS, "course_title": _title(HYDRAULICS)},
				{"course": SAFETY, "course_title": _title(SAFETY)},
			],
		},
	)


def _attach_evaluator_to_courses():
	"""Point both certified courses at the evaluator, so 'book a slot' appears."""
	for course in (HYDRAULICS, SAFETY):
		if frappe.db.get_value("LMS Course", course, "evaluator") != EVALUATOR:
			frappe.db.set_value("LMS Course", course, "evaluator", EVALUATOR)


def _certificate_requests():
	"""Booked slots: two ahead of today, one behind and marked done.

	The upcoming ones are what put an entry on the learner's calendar and a row
	in the evaluator's list; the completed one is what stops the list looking
	like nothing has ever happened.
	"""
	plan = [
		(STUDENT, SAFETY, 3, "10:00:00", "10:30:00", "Upcoming"),
		("diego@learno.test", HYDRAULICS, 5, "14:00:00", "14:30:00", "Upcoming"),
		("priya@learno.test", HYDRAULICS, -6, "10:00:00", "10:30:00", "Completed"),
		("mei@learno.test", HYDRAULICS, -9, "11:00:00", "11:30:00", "Completed"),
	]

	created = []
	for member, course, offset, start, end, status in plan:
		date = days(offset)
		created.append(
			find_or_create(
				# Keyed without the date on purpose. The dates here are relative to
				# today, so they move every day the seeder is re-run, while
				# `validate_if_existing_requests` allows a member only one upcoming
				# request per course. Keying on the date would create a second row
				# tomorrow and be refused by that rule; keying on member+course
				# reschedules the row that is already there.
				"LMS Certificate Request",
				{"member": member, "course": course},
				{
					"date": date,
					"evaluator": EVALUATOR,
					"evaluator_name": frappe.db.get_value("User", EVALUATOR, "full_name"),
					"member_name": frappe.db.get_value("User", member, "full_name"),
					"course_title": _title(course),
					"start_time": start,
					"end_time": end,
					"day": date.strftime("%A"),
					"timezone": "Asia/Kolkata",
					"status": status,
					"google_meet_link": "https://meet.example.com/demo-evaluation",
				},
			)
		)
	return created


def _evaluations():
	"""Marked evaluations, one of each outcome.

	A pass, a fail and one still in progress. The fail matters as much as the
	pass: it is the only way to show that the evaluator's verdict is a real
	decision and not a rubber stamp.
	"""
	plan = [
		(
			"priya@learno.test",
			HYDRAULICS,
			-6,
			"Pass",
			5,
			"Traced the press circuit from memory and caught the deliberately mis-drawn "
			"relief valve. Sizing reasoning was the strongest I have heard this cohort.",
		),
		(
			"mei@learno.test",
			HYDRAULICS,
			-9,
			"Fail",
			2,
			"Confident on components, but could not explain why pressure rises. Recommended "
			"a re-take after Chapter 1 and the sizing worksheet.",
		),
		(
			STUDENT,
			SAFETY,
			-1,
			"In Progress",
			4,
			"Written answers marked; oral component still to schedule.",
		),
	]

	created = []
	for member, course, offset, status, rating, summary in plan:
		date = days(offset)
		with as_user(EVALUATOR):
			created.append(
				find_or_create(
					# Member plus course, not the date — same reasoning as the
					# requests above: a relative date is not a stable key, and
					# keying on one grows a fresh row every day the seeder runs.
					"LMS Certificate Evaluation",
					{"member": member, "course": course},
					{
						"date": date,
						"member_name": frappe.db.get_value("User", member, "full_name"),
						"evaluator": EVALUATOR,
						"evaluator_name": frappe.db.get_value("User", EVALUATOR, "full_name"),
						"start_time": "10:00:00",
						"end_time": "10:30:00",
						"status": status,
						"rating": rating / 5,
						"summary": summary,
					},
				)
			)
	return created


def _certificates(cohorts: dict):
	"""Issued certificates — course-based where earned, batch-based otherwise.

	Course certificates are gated on 100% progress by the controller, so only the
	two learners who actually finished get one. The rest are issued against the
	completed cohort, which is gated on membership instead — and which is also
	what the certified-participants screen lists.
	"""
	created = []

	course_awards = [
		("priya@learno.test", HYDRAULICS, -6),
		(STUDENT, SAFETY, -2),
	]
	batch_awards = [
		(STUDENT, -58),
		("priya@learno.test", -58),
		("arjun@learno.test", -57),
	]

	with as_user(MODERATOR):
		for member, course, offset in course_awards:
			created.append(
				_issue(
					{"member": member, "course": course},
					{
						"issue_date": days(offset),
						"member_name": frappe.db.get_value("User", member, "full_name"),
						"course_title": _title(course),
						"published": 1,
						"evaluator": EVALUATOR,
						"evaluator_name": frappe.db.get_value("User", EVALUATOR, "full_name"),
					},
				)
			)

		finished = cohorts["finished"]
		for member, offset in batch_awards:
			created.append(
				_issue(
					{"member": member, "batch_name": finished.name},
					{
						"issue_date": days(offset),
						"member_name": frappe.db.get_value("User", member, "full_name"),
						"batch_title": finished.title,
						"published": 1,
					},
				)
			)

	return [row for row in created if row]


def _issue(key: dict, values: dict):
	"""Issue one certificate, or leave the existing one alone.

	Deliberately not an upsert: `LMSCertificate.before_save` mints the
	verification code and freezes the design only on insert, precisely so that a
	certificate an employer already has a link to never changes underneath them.
	Re-running the seeder must respect that.
	"""
	if frappe.db.exists("LMS Certificate", key):
		return frappe.get_doc("LMS Certificate", frappe.db.exists("LMS Certificate", key))

	doc = frappe.new_doc("LMS Certificate")
	doc.update(key)
	doc.update(values)
	doc.insert(ignore_permissions=True)
	return doc


def _title(course: str) -> str:
	return frappe.db.get_value("LMS Course", course, "title") or course
