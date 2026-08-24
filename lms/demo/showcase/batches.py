"""Cohorts: three batches, deliberately at three points in their lifecycle.

A batch is the busiest object in the product — it owns a roster, a timetable, a
set of live classes, a chat tree, an assessment list and a certification policy —
and almost every one of those renders differently depending on whether the batch
has started. One running cohort is therefore not enough to demo the feature: you
need one in progress (roster full, classes both behind and ahead of today), one
that has not opened yet (seats available, self-enrollment on), and one that has
finished (certificates issued, feedback collected).

The chat channels underneath each batch are **not** created here. `lms.lms.chat`
seeds them from a hook on batch insert, so creating them again would be a second
source of truth for the channel tree. Messages go into whatever that hook made —
see :mod:`lms.demo.showcase.messaging`.
"""

from __future__ import annotations

import frappe

from .catalog import FLUIDS, HYDRAULICS, SAFETY
from .common import as_user, days, find_or_create, upsert
from .people import INSTRUCTOR, INSTRUCTOR_2, LEARNERS, MODERATOR, STUDENT

RUNNING = "demo-autumn-cohort"
UPCOMING = "demo-winter-cohort"
FINISHED = "demo-spring-cohort"

TIMEZONE = "Asia/Kolkata"


def seed_batches(catalog: dict) -> dict:
	running = _running_batch(catalog)
	upcoming = _upcoming_batch()
	finished = _finished_batch()

	_enroll(running, LEARNERS)
	_enroll(finished, LEARNERS[:4])
	_enroll(upcoming, LEARNERS[:2])

	_live_classes(running)
	_live_classes_for_finished(finished)
	_feedback(finished)

	return {"running": running, "upcoming": upcoming, "finished": finished}


def _batch(name: str, values: dict, tables: dict | None = None):
	"""Create a batch as the moderator who runs it.

	Ownership matters more here than elsewhere: `LMSBatch.add_creator_as_moderator`
	seeds the moderators table from whoever is creating the batch, and
	`validate_moderators` then refuses to let that person be removed. Creating
	batches as Administrator would hard-wire Administrator into every cohort.
	"""
	with as_user(MODERATOR):
		return upsert("LMS Batch", name, values, tables)


def _running_batch(catalog: dict):
	"""In flight: started two weeks ago, ends in six, everything populated."""
	return _batch(
		RUNNING,
		{
			"title": "Autumn Cohort 2026",
			"description": "The full hydraulics + safety track, run live over eight weeks.",
			"batch_details": (
				"<p>Eight weeks, two live sessions a week, one instructor-marked report and "
				"a written safety review. Sessions are recorded, but the discussion in them "
				"is the point — come with questions from your own plant.</p>"
				"<h3>What you get</h3>"
				"<ul><li>Live teaching from Ivan and Nadia</li>"
				"<li>An evaluator-marked safety review</li>"
				"<li>A certificate on completion</li></ul>"
			),
			"start_date": days(-14),
			"end_date": days(42),
			"start_time": "18:00:00",
			"end_time": "19:30:00",
			"timezone": TIMEZONE,
			"medium": "Online",
			"category": "Engineering",
			"published": 1,
			"seat_count": 24,
			"certification": 1,
			"evaluation": 1,
			"evaluation_end_date": days(56),
			"show_live_class": 1,
			"conferencing_provider": "Learno Huddle",
			"allow_self_enrollment": 1,
		},
		{
			"courses": [
				{"course": HYDRAULICS, "title": "Hydraulic Systems Fundamentals"},
				{"course": SAFETY, "title": "Industrial Safety & Compliance"},
			],
			"instructors": [{"instructor": INSTRUCTOR}, {"instructor": INSTRUCTOR_2}],
			"moderators": [{"moderator": MODERATOR}],
			"assessment": [
				{"assessment_type": "LMS Quiz", "assessment_name": catalog["quiz"].name},
				{"assessment_type": "LMS Quiz", "assessment_name": catalog["subjective_quiz"].name},
				{"assessment_type": "LMS Assignment", "assessment_name": catalog["assignment"].name},
			],
			"timetable_legends": [
				{"reference_doctype": "Course Lesson", "label": "Lesson", "color": "#2490EF"},
				{"reference_doctype": "LMS Quiz", "label": "Assessment", "color": "#F2994A"},
				{"reference_doctype": "LMS Assignment", "label": "Assignment", "color": "#8B5CF6"},
			],
			"timetable": _timetable(catalog),
		},
	)


def _timetable(catalog: dict) -> list:
	"""A week-by-week plan straddling today, so past and future both render.

	Dates are validated against the batch duration by `LMSBatch.validate_timetable`,
	so every offset here has to sit inside the running batch's own window.
	"""
	lessons = frappe.get_all(
		"Course Lesson",
		filters={"course": HYDRAULICS, "is_published": 1},
		fields=["name"],
		order_by="creation",
		limit=6,
	)

	rows = []
	for index, lesson in enumerate(lessons):
		rows.append(
			{
				"reference_doctype": "Course Lesson",
				"reference_docname": lesson.name,
				"date": days(-12 + index * 5),
				"start_time": "18:00:00",
				"end_time": "19:30:00",
				"duration": "01:30:00",
			}
		)

	rows.append(
		{
			"reference_doctype": "LMS Quiz",
			"reference_docname": catalog["quiz"].name,
			"date": days(7),
			"start_time": "18:00:00",
			"end_time": "18:30:00",
			"duration": "00:30:00",
			"milestone": 1,
		}
	)
	rows.append(
		{
			"reference_doctype": "LMS Assignment",
			"reference_docname": catalog["assignment"].name,
			"date": days(21),
			"start_time": "18:00:00",
			"end_time": "19:00:00",
			"duration": "01:00:00",
			"milestone": 1,
		}
	)
	return rows


def _upcoming_batch():
	"""Not open yet: the state where a batch page is a sales page, not a classroom."""
	return _batch(
		UPCOMING,
		{
			"title": "Winter Cohort 2027",
			"description": "Next run of the hydraulics track. Seats open now.",
			"batch_details": (
				"<p>The same eight-week track, starting after the shutdown period. "
				"Enrollment is open and seats are limited to twenty.</p>"
			),
			"start_date": days(35),
			"end_date": days(91),
			"start_time": "18:00:00",
			"end_time": "19:30:00",
			"timezone": TIMEZONE,
			"medium": "Online",
			"category": "Engineering",
			"published": 1,
			"seat_count": 20,
			"certification": 1,
			"allow_self_enrollment": 1,
			"show_live_class": 1,
			"conferencing_provider": "Learno Huddle",
		},
		{
			"courses": [
				{"course": HYDRAULICS, "title": "Hydraulic Systems Fundamentals"},
				{"course": FLUIDS, "title": "Applied Fluid Dynamics"},
			],
			"instructors": [{"instructor": INSTRUCTOR}],
			"moderators": [{"moderator": MODERATOR}],
		},
	)


def _finished_batch():
	"""Closed out: certificates issued, feedback in, nothing left on the calendar."""
	return _batch(
		FINISHED,
		{
			"title": "Spring Cohort 2026",
			"description": "The first run of the hydraulics track. Completed.",
			"batch_details": (
				"<p>Completed. Twenty-two learners finished, eighteen took the certificate "
				"evaluation, and the recordings stay available to the cohort.</p>"
			),
			"start_date": days(-120),
			"end_date": days(-60),
			"start_time": "18:00:00",
			"end_time": "19:30:00",
			"timezone": TIMEZONE,
			"medium": "Online",
			"category": "Engineering",
			"published": 1,
			"seat_count": 24,
			"certification": 1,
			"evaluation": 1,
			"evaluation_end_date": days(-45),
			"conferencing_provider": "Learno Huddle",
		},
		{
			"courses": [{"course": HYDRAULICS, "title": "Hydraulic Systems Fundamentals"}],
			"instructors": [{"instructor": INSTRUCTOR}],
			"moderators": [{"moderator": MODERATOR}],
		},
	)


# --- roster, classes, feedback ----------------------------------------------


def _enroll(batch, members: list):
	for member in members:
		find_or_create(
			"LMS Batch Enrollment",
			{"batch": batch.name, "member": member},
			{
				"member_name": frappe.db.get_value("User", member, "full_name"),
				"confirmation_email_sent": 1,
			},
		)


def _live_classes(batch):
	"""Two sessions behind today and three ahead, so both halves of the list render."""
	plan = [
		(-12, "Kick-off: how this cohort runs", INSTRUCTOR, 60),
		(-7, "Reading circuit diagrams together", INSTRUCTOR, 90),
		(-2, "Pump sizing clinic", INSTRUCTOR, 90),
		(1, "Lock-out procedures, with cases", INSTRUCTOR_2, 90),
		(6, "Assignment surgery: bring your report", INSTRUCTOR, 60),
		(13, "Contamination and filtration", INSTRUCTOR, 90),
	]

	for offset, title, host, duration in plan:
		find_or_create(
			"LMS Live Class",
			{"batch_name": batch.name, "title": title},
			{
				"description": f"Live session for {batch.title}.",
				"date": days(offset),
				"time": "18:00:00",
				"duration": duration,
				"timezone": TIMEZONE,
				"host": host,
				"conferencing_provider": "Learno Huddle",
				"join_url": f"/lms/batches/{batch.name}/live-class",
				"auto_recording": "Cloud",
			},
		)


def _live_classes_for_finished(batch):
	for offset, title in [(-110, "Kick-off"), (-95, "Circuit diagrams"), (-70, "Wrap-up and Q&A")]:
		find_or_create(
			"LMS Live Class",
			{"batch_name": batch.name, "title": title},
			{
				"description": f"Recording available to {batch.title}.",
				"date": days(offset),
				"time": "18:00:00",
				"duration": 90,
				"timezone": TIMEZONE,
				"host": INSTRUCTOR,
				"conferencing_provider": "Learno Huddle",
				"auto_recording": "Cloud",
			},
		)


def _feedback(batch):
	"""Ratings on the finished cohort — the batch feedback screen needs rows."""
	plan = [
		(
			STUDENT,
			5,
			5,
			5,
			"Best training I have been sent on. The live sessions were worth rearranging shifts for.",
		),
		(
			"priya@learno.test",
			5,
			4,
			5,
			"Content was excellent. One session ran over and I missed the last twenty minutes.",
		),
		(
			"arjun@learno.test",
			4,
			5,
			4,
			"Pitched slightly above me at the start, but the instructors stayed behind to catch me up.",
		),
	]

	for member, content, instructors, value, text in plan:
		find_or_create(
			"LMS Batch Feedback",
			{"batch": batch.name, "member": member},
			{
				"member_name": frappe.db.get_value("User", member, "full_name"),
				"feedback": text,
				"content": content / 5,
				"instructors": instructors / 5,
				"value": value / 5,
			},
		)

