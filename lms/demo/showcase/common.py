"""Shared plumbing for the showcase seeder.

Everything here exists to make the seeder **re-runnable**. A demo dataset that
can only be created once is useless: the first time somebody clicks "delete" in
a walkthrough, or a schema change lands, you want to run the seeder again and
get the same site back. So every builder in this package names its documents
deterministically and goes through :func:`upsert`, which updates in place rather
than inserting a duplicate.

The other job here is ownership. Documents created by `bench execute` are owned
by Administrator, and a demo where every course was authored by Administrator
looks like a demo. :func:`as_user` switches `frappe.session.user` for the
duration of a block so the "Created by" column tells the story the demo needs.
"""

from __future__ import annotations

import contextlib

import frappe
from frappe import _
from frappe.utils import add_days, get_datetime, getdate, nowdate

#: Same throwaway password as ``lms.lms.dev_fixtures`` so there is exactly one
#: credential to remember for the whole dev site. See that module for why it is
#: a written-down constant rather than a generated secret.
DEMO_PASSWORD = "learno-dev"


def assert_dev_site():
	"""Refuse to seed known-password accounts onto anything but a dev site.

	Same guard, same reasoning as ``lms.lms.dev_fixtures``: the seeder creates
	a dozen accounts that share one published password. On a real site that is
	not a demo, it is a breach. There is deliberately no force flag.
	"""
	if not frappe.conf.get("developer_mode"):
		frappe.throw(
			_(
				"The showcase seeder refuses to run without developer_mode. It creates "
				"accounts with a published password and must never touch a real site. "
				"Enable it with: bench --site <site> set-config developer_mode 1"
			)
		)


@contextlib.contextmanager
def as_user(email: str):
	"""Run a block as ``email`` so the documents it creates are owned by them.

	Restores the previous user even if the block raises — a seeder that leaves
	the session pointed at a demo student would silently mis-own everything
	created after the failure, which is far harder to notice than the failure.
	"""
	previous = frappe.session.user
	# Impersonation is the whole point of this helper: the seeder writes demo content
	# as its demo users so "Created by" reads like a real site rather than a wall of
	# Administrator. assert_dev_site() has already refused to run anywhere without
	# developer_mode, and the restore below sits in a finally, so no failure inside
	# the block can leave the session switched.
	frappe.set_user(email)  # nosemgrep
	try:
		yield
	finally:
		frappe.set_user(previous)  # nosemgrep


def upsert(doctype: str, name: str | None, values: dict, tables: dict | None = None):
	"""Create ``doctype`` named ``name``, or bring an existing one back in line.

	``tables`` is ``{fieldname: [row dicts]}`` and is always **replaced**, never
	appended to. Appending is what turns a second run into a course with six
	copies of every chapter, which is the single most common way a re-runnable
	seeder stops being re-runnable.

	Passing an explicit ``name`` needs ``frappe.flags.in_import``: `set_new_name`
	discards a caller-set name for any doctype that is not `autoname: prompt`,
	and courses, batches and quizzes all slugify their title instead. Without the
	flag ``demo-hydraulic-systems`` silently becomes
	``hydraulic-systems-fundamentals``, and every cross-module reference to the
	constant stops resolving. The flag is the framework's own escape hatch for
	exactly this — it is what the data importer sets — and it is scoped to the
	single insert rather than left on.
	"""
	if name and frappe.db.exists(doctype, name):
		doc = frappe.get_doc(doctype, name)
	else:
		doc = frappe.new_doc(doctype)
		if name:
			doc.name = name

	doc.update(values)

	for fieldname, rows in (tables or {}).items():
		doc.set(fieldname, [])
		for row in rows:
			doc.append(fieldname, row)

	if not doc.is_new():
		doc.save(ignore_permissions=True)
		return doc

	previous = frappe.flags.in_import
	frappe.flags.in_import = bool(name)
	try:
		doc.insert(ignore_permissions=True)
	finally:
		frappe.flags.in_import = previous
	return doc


def find_or_create(doctype: str, filters: dict, values: dict, tables: dict | None = None):
	"""Upsert for doctypes that hash their names, keyed on ``filters`` instead.

	Chat messages, appointments and student events all autoname by hash, so there
	is no stable name to upsert on. Their natural key is a combination of fields
	— sender plus content, or student plus slot — and that is what goes here.
	"""
	existing = frappe.db.exists(doctype, filters)
	if existing:
		doc = frappe.get_doc(doctype, existing)
	else:
		doc = frappe.new_doc(doctype)
		doc.update(filters)

	doc.update(values)

	for fieldname, rows in (tables or {}).items():
		doc.set(fieldname, [])
		for row in rows:
			doc.append(fieldname, row)

	if doc.is_new():
		doc.insert(ignore_permissions=True)
	else:
		doc.save(ignore_permissions=True)
	return doc


# --- dates ------------------------------------------------------------------
#
# The demo is anchored on "today" rather than on fixed calendar dates so that a
# site seeded in March still shows a cohort in progress in September. Anything
# that renders as "upcoming" or "overdue" is derived from these.


def today():
	return getdate(nowdate())


def days(offset: int):
	"""``offset`` days from today, as a date."""
	return getdate(add_days(nowdate(), offset))


def stamp(day_offset: int, hour: int = 10, minute: int = 0):
	"""A datetime ``day_offset`` days away at a given wall-clock time.

	Composed from a formatted string rather than by adjusting a date object:
	``add_to_date`` on a date-only input hands back a `date`, which has no hour
	to replace, and that only shows up at the call site.
	"""
	return get_datetime(f"{add_days(nowdate(), day_offset)} {hour:02d}:{minute:02d}:00")


def editorjs(*blocks) -> str:
	"""Wrap EditorJS blocks in the envelope lesson content is stored as.

	Lessons keep their body as an EditorJS document string, and several features
	read it structurally rather than as prose — the materials shelf collects
	``upload`` blocks, the session player renders ``quiz`` blocks as live
	assessments. Hand-writing that envelope in every lesson is how the version
	key drifts, so it is written once here.
	"""
	import json

	return json.dumps({"time": 1772449622100, "blocks": list(blocks), "version": "2.29.0"})


def para(text: str) -> dict:
	return {"id": frappe.generate_hash(length=10), "type": "paragraph", "data": {"text": text}}


def heading(text: str, level: int = 3) -> dict:
	return {
		"id": frappe.generate_hash(length=10),
		"type": "header",
		"data": {"text": text, "level": level},
	}


def bullets(items: list) -> dict:
	return {
		"id": frappe.generate_hash(length=10),
		"type": "list",
		"data": {"style": "unordered", "items": list(items)},
	}


def youtube(video_id: str) -> dict:
	return {
		"id": frappe.generate_hash(length=10),
		"type": "embed",
		"data": {
			"service": "youtube",
			"source": f"https://www.youtube.com/watch?v={video_id}",
			"embed": video_id,
			"caption": "",
		},
	}


def upload(file_url: str, file_name: str, file_type: str = "PDF") -> dict:
	"""An attachment block — this is what the Materials shelf actually collects."""
	return {
		"id": frappe.generate_hash(length=10),
		"type": "upload",
		"data": {"file_url": file_url, "file_name": file_name, "file_type": file_type},
	}


def quiz_block(quiz: str) -> dict:
	return {"id": frappe.generate_hash(length=10), "type": "quiz", "data": {"quiz": quiz}}


def assignment_block(assignment: str) -> dict:
	return {
		"id": frappe.generate_hash(length=10),
		"type": "assignment",
		"data": {"assignment": assignment},
	}
