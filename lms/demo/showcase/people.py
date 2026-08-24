"""The cast of the demo: one account per role, plus a cohort to fill the seats.

Why a cast rather than a crowd: the interesting differences in an LMS are
between *roles*, and a demo only shows them if there is somebody to log in as on
each side of every boundary. A learner who cannot author, an author who cannot
moderate, an evaluator who sees other people's submissions, a moderator who runs
a cohort, and an admin who sees the whole platform — five shells, five logins.

The five core accounts are the ones ``lms.lms.dev_fixtures`` already defines, so
they are reused rather than duplicated: a demo that invents a second Sara is a
demo where half the QA notes point at the wrong account. Everything added here
is the supporting cast the core five need in order to have anything to look at —
a second instructor to co-teach, and six learners so a cohort roster, a leader
board and a discussion thread all have more than one row.
"""

from __future__ import annotations

import frappe
from frappe.utils.password import update_password

from lms.lms.dev_fixtures import DEV_USERS
from lms.lms.utils import create_user

from .common import DEMO_PASSWORD

#: The supporting cast. Roles are exact, not cumulative, for the same reason
#: they are in ``dev_fixtures``: "does this leak to a plain learner?" needs an
#: account that really is only a plain learner.
CAST = [
	{
		"email": "nadia@learno.test",
		"first_name": "Nadia",
		"last_name": "Okonkwo",
		"roles": ["LMS Student", "Course Creator"],
		"headline": "Safety lead, 12 years on the plant floor",
	},
	{
		"email": "priya@learno.test",
		"first_name": "Priya",
		"last_name": "Nair",
		"roles": ["LMS Student"],
		"headline": "Maintenance technician",
	},
	{
		"email": "arjun@learno.test",
		"first_name": "Arjun",
		"last_name": "Mehta",
		"roles": ["LMS Student"],
		"headline": "Graduate trainee",
	},
	{
		"email": "mei@learno.test",
		"first_name": "Mei",
		"last_name": "Lin",
		"roles": ["LMS Student"],
		"headline": "Shift supervisor",
	},
	{
		"email": "diego@learno.test",
		"first_name": "Diego",
		"last_name": "Alvarez",
		"roles": ["LMS Student"],
		"headline": "Field service engineer",
	},
	{
		"email": "fatima@learno.test",
		"first_name": "Fatima",
		"last_name": "Zahra",
		"roles": ["LMS Student"],
		"headline": "Quality analyst",
	},
]

#: Handy aliases so the rest of the package reads as prose rather than as email
#: addresses. Changing an address means changing it here and nowhere else.
ADMIN = "sysadmin@learno.test"
MODERATOR = "moderator@learno.test"
EVALUATOR = "evaluator@learno.test"
INSTRUCTOR = "instructor@learno.test"
INSTRUCTOR_2 = "nadia@learno.test"
STUDENT = "student@learno.test"

#: The learners who fill a cohort. `STUDENT` leads the list because it is the
#: account the student shell is demoed from, so it is the one that gets the
#: richest history everywhere downstream.
LEARNERS = [
	STUDENT,
	"priya@learno.test",
	"arjun@learno.test",
	"mei@learno.test",
	"diego@learno.test",
	"fatima@learno.test",
]

STAFF = [ADMIN, MODERATOR, EVALUATOR, INSTRUCTOR, INSTRUCTOR_2]


def seed_people() -> list[str]:
	"""Create or repair every demo account and return the emails touched.

	Repair, not skip: an account whose password somebody changed mid-demo, or
	whose role somebody removed while showing off the roles screen, is fixed by
	re-running the seeder. That only works if this function re-applies state to
	accounts that already exist.
	"""
	touched = []

	for spec in DEV_USERS + CAST:
		user = create_user(
			email=spec["email"],
			first_name=spec["first_name"],
			last_name=spec["last_name"],
			full_name=f"{spec['first_name']} {spec['last_name']}",
			roles=spec["roles"],
		)
		_apply_roles(user, spec["roles"])
		_apply_profile(user, spec)
		update_password(user.name, DEMO_PASSWORD)
		touched.append(user.name)

	frappe.db.commit()
	return touched


def _apply_roles(user, roles: list[str]):
	"""Add missing roles to an account that already existed.

	``create_user`` only assigns roles at insert time, so an account created by
	an earlier fixture — or by somebody signing up through the UI during a demo —
	would otherwise keep whatever roles it was born with.
	"""
	existing = {row.role for row in user.roles}
	missing = [role for role in roles if role not in existing]
	if not missing and user.enabled:
		return

	for role in missing:
		user.append("roles", {"role": role})
	user.enabled = 1
	user.save(ignore_permissions=True)


def _apply_profile(user, spec: dict):
	"""Fill the profile fields the People and Profile screens actually render.

	An empty bio is not a neutral default in a demo — it makes the profile page
	look broken. Only fields that exist on this site's User doctype are written,
	because the LMS adds several of them as custom fields and a site that has not
	migrated yet should still get accounts.
	"""
	meta = frappe.get_meta("User")
	values = {"bio": spec.get("headline"), "enabled": 1}

	dirty = False
	for fieldname, value in values.items():
		if not value or not meta.has_field(fieldname):
			continue
		if user.get(fieldname) != value:
			user.set(fieldname, value)
			dirty = True

	if dirty:
		user.save(ignore_permissions=True)
