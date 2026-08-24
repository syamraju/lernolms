"""The student calendar: office hours, appointments and study groups.

Three different things land on a learner's calendar and each comes from a
different place — an instructor publishing weekly office hours, a one-to-one
appointment booked into one of those slots, and a peer-organised study group that
repeats. The calendar only looks like a calendar when all three are on it, in
both directions from today.

One wrinkle shapes this module: `LMSAppointment.validate_not_in_the_past` refuses
a *new* booking in the past, which is right — nobody should be able to book
yesterday. But a demo needs a completed appointment in the history, so the one
past appointment here is inserted on a legal future date and then moved back with
a direct field write. That is deliberate, and it is the only place in this
package that goes around a controller.
"""

from __future__ import annotations

import frappe
from frappe.utils import getdate

from .catalog import HYDRAULICS, SAFETY
from .common import as_user, days, upsert
from .people import INSTRUCTOR, INSTRUCTOR_2, STUDENT

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
TIMEZONE = "Asia/Kolkata"


def seed_scheduling() -> dict:
	availability = _availability()
	appointments = _appointments()
	events = _student_events()

	return {"availability": availability, "appointments": appointments, "events": events}


def _availability():
	"""Published office hours for both instructors.

	Weekday-wide windows rather than two narrow ones, because the booking wizard
	is demoed by picking a day and expecting slots to be there — a schedule that
	only opens on Tuesdays makes the wizard look broken four days out of five.
	"""
	created = []
	for instructor, course, duration in [
		(INSTRUCTOR, HYDRAULICS, 30),
		(INSTRUCTOR_2, SAFETY, 45),
	]:
		existing = frappe.db.exists(
			"LMS Instructor Availability", {"instructor": instructor, "course": course}
		)
		with as_user(instructor):
			created.append(
				upsert(
					"LMS Instructor Availability",
					existing,
					{
						"instructor": instructor,
						"course": course,
						"slot_duration": duration,
						"timezone": TIMEZONE,
						"published": 1,
						"instructor_name": frappe.db.get_value("User", instructor, "full_name"),
						"course_title": frappe.db.get_value("LMS Course", course, "title"),
					},
					{
						"schedule": [
							{"day": day, "start_time": "09:00:00", "end_time": "17:00:00"}
							for day in WEEKDAYS
						]
					},
				)
			)
	return created


def _next_weekday(offset_from: int = 1):
	"""The first weekday at least ``offset_from`` days out.

	Study groups are scheduled on weekdays like everything else, so a fixed
	"+3 days" offset would put one on a Saturday two weeks in seven depending on
	which day the seeder happened to run.
	"""
	offset = offset_from
	while days(offset).strftime("%A") not in WEEKDAYS:
		offset += 1
	return days(offset)


#: Half-hour slots inside the published 09:00–17:00 window, tried in order.
SLOTS = (
	("10:00:00", "10:30:00"),
	("11:00:00", "11:30:00"),
	("14:00:00", "14:30:00"),
	("15:00:00", "15:30:00"),
	("16:00:00", "16:30:00"),
)


def _free_slot(instructor: str, from_offset: int = 1) -> tuple:
	"""The first weekday slot this instructor has not already been booked into.

	Fixed dates would be simpler, and would keep breaking. A dev site is shared:
	somebody demoing the booking flow last week leaves a real appointment behind,
	and `LMSAppointment.validate_slot_is_free` — correctly — refuses to
	double-book a human. Searching for a free slot means the seeder survives
	whatever the site already contains, including its own previous runs.

	Weekdays only, because that is what `_availability` publishes.
	"""
	for offset in range(from_offset, from_offset + 45):
		date = days(offset)
		if date.strftime("%A") not in WEEKDAYS:
			continue

		taken = frappe.get_all(
			"LMS Appointment",
			filters={"instructor": instructor, "date": date, "status": ["!=", "Cancelled"]},
			pluck="start_time",
		)
		taken = {str(value) for value in taken}

		for start, end in SLOTS:
			if start not in taken:
				return date, start, end

	frappe.throw(f"No free appointment slot for {instructor} in the next 45 days.")


def _appointments():
	"""One upcoming, one cancelled, one completed in the past."""
	created = []

	date, start, end = _free_slot(INSTRUCTOR, from_offset=2)
	upcoming = _book(
		STUDENT,
		INSTRUCTOR,
		HYDRAULICS,
		date,
		start,
		end,
		"Upcoming",
		"The duty-cycle worksheet — I get a different flow figure every time I redo it.",
	)
	created.append(upcoming)

	date, start, end = _free_slot(INSTRUCTOR, from_offset=6)
	cancelled = _book(
		"arjun@learno.test",
		INSTRUCTOR,
		HYDRAULICS,
		date,
		start,
		end,
		"Cancelled",
		"Wanted to go over the pump report feedback. Rescheduling after the shutdown.",
	)
	created.append(cancelled)

	date, start, end = _free_slot(INSTRUCTOR, from_offset=3)
	past = _book(
		"priya@learno.test",
		INSTRUCTOR,
		HYDRAULICS,
		date,
		start,
		end,
		"Completed",
		"Accumulator sizing for the press circuit.",
	)
	if past:
		# Moved backwards with a direct write on purpose: see the module docstring.
		# `validate_not_in_the_past` is right to refuse this through the normal
		# path, and a demo history is not a good enough reason to weaken it.
		frappe.db.set_value("LMS Appointment", past.name, "date", days(-8), update_modified=False)
		frappe.db.set_value(
			"LMS Appointment", past.name, "day", getdate(days(-8)).strftime("%A"), update_modified=False
		)
	created.append(past)

	return [row for row in created if row]


def _book(student, instructor, course, date, start, end, status, topic):
	existing = frappe.db.exists(
		"LMS Appointment", {"student": student, "instructor": instructor, "topic": topic}
	)
	if existing:
		return frappe.get_doc("LMS Appointment", existing)

	with as_user(student):
		doc = frappe.new_doc("LMS Appointment")
		doc.update(
			{
				"course": course,
				"instructor": instructor,
				"student": student,
				"date": date,
				"start_time": start,
				"end_time": end,
				"status": "Upcoming",
				"topic": topic,
				"timezone": TIMEZONE,
				"meet_link": "https://meet.example.com/demo-office-hours",
			}
		)
		doc.insert(ignore_permissions=True)

	if status != "Upcoming":
		# Status moves after insert: `validate` only re-runs the slot rules when
		# the slot itself changed, so cancelling or completing is a normal save.
		doc.status = status
		doc.save(ignore_permissions=True)

	return doc


def _student_events():
	"""Peer-organised study sessions, including a repeating one.

	The repeating event is the interesting case: it is stored as a single row
	with a rule, and the calendar expands it over whatever window it is asked
	for — so one document has to put five markers on a month view.
	"""
	created = []

	created.append(
		_event(
			STUDENT,
			{
				"title": "Study group: circuit diagrams",
				"course": HYDRAULICS,
				"event_type": "Study Group",
				"date": _next_weekday(1),
				"start_time": "20:00:00",
				"end_time": "21:00:00",
				"description": "We work through the symbol sheet together. Bring a drawing from your own plant.",
				"meet_link": "https://meet.example.com/demo-study-group",
				"repeat_enabled": 1,
				"repeat_every": 1,
				"repeat_unit": "Weeks",
				"repeat_on": _next_weekday(1).strftime("%A"),
				"repeat_ends": "After",
				"repeat_count": 6,
			},
			participants=["priya@learno.test", "arjun@learno.test", "mei@learno.test"],
		)
	)

	created.append(
		_event(
			"priya@learno.test",
			{
				"title": "Assignment review swap",
				"course": HYDRAULICS,
				"event_type": "Discussion",
				"date": _next_weekday(9),
				"start_time": "19:00:00",
				"end_time": "20:00:00",
				"description": "Read each other's pump reports before they are marked.",
			},
			participants=[STUDENT, "diego@learno.test"],
		)
	)

	created.append(
		_event(
			STUDENT,
			{
				"title": "Revision day — no calls",
				"course": SAFETY,
				"event_type": "Other",
				"date": days(4),
				"all_day": 1,
				"description": "Blocking the day out before the safety evaluation.",
			},
			participants=[],
		)
	)

	return [row for row in created if row]


def _event(organiser: str, values: dict, participants: list):
	"""One student event, owned by whoever organised it.

	Participants have to be reachable from the event's course —
	`validate_participants` enforces that — so this is called after enrollment
	has run, never before.
	"""
	existing = frappe.db.exists("LMS Student Event", {"title": values["title"], "owner": organiser})

	rows = [
		{
			"participant": member,
			"full_name": frappe.db.get_value("User", member, "full_name"),
			"participant_role": "Student",
		}
		for member in participants
	]

	with as_user(organiser):
		return upsert("LMS Student Event", existing, values, {"participants": rows})

