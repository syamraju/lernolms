"""Programs: a course sequence with its own roster and its own certificate.

One program is enough to demo the feature, but it has to be a program that means
something — a named qualification made of the courses already in the catalogue,
with the order enforced, so the "you must finish course 1 first" gate has
something to gate. Members carry a progress figure each so the program's member
list is a spread rather than a column of zeroes.
"""

from __future__ import annotations

import frappe

from .catalog import FLUIDS, HYDRAULICS, SAFETY
from .common import as_user, upsert
from .people import MODERATOR, STUDENT

PROGRAM = "Certified Hydraulics Technician"

#: Progress is stored on the member row rather than derived, so it is set to
#: match what `learning.PROGRESS_PLAN` actually did — a program page claiming
#: 80% for somebody whose courses are all at zero is the kind of detail that
#: makes a demo audience stop believing the rest of the screen.
MEMBERS = [
	(STUDENT, 62),
	("priya@learno.test", 95),
	("arjun@learno.test", 48),
	("mei@learno.test", 22),
	("diego@learno.test", 8),
]


def seed_programs() -> dict:
	with as_user(MODERATOR):
		program = upsert(
			"LMS Program",
			PROGRAM,
			{
				"title": PROGRAM,
				"published": 1,
				"enforce_course_order": 1,
			},
			{
				"program_courses": [
					{"course": HYDRAULICS, "course_title": _title(HYDRAULICS)},
					{"course": SAFETY, "course_title": _title(SAFETY)},
					{"course": FLUIDS, "course_title": _title(FLUIDS)},
				],
				"program_members": [
					{
						"member": member,
						"full_name": frappe.db.get_value("User", member, "full_name"),
						"progress": progress,
					}
					for member, progress in MEMBERS
				],
			},
		)

	return {"program": program}


def _title(course: str) -> str:
	return frappe.db.get_value("LMS Course", course, "title") or course
