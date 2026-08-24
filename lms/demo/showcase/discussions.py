"""Threaded Q&A: batch discussions and per-lesson questions.

This is a *different* store from `lms.lms.chat`, and the distinction is easy to
miss when seeding. Batch **channels** (`LMS Chat Channel` / `LMS Chat Message`)
are the admin-side Chats tab. The learner's "Batch discussion" pane and the
"Questions" tab under a lesson are frappe's own `Discussion Topic` /
`Discussion Reply`, keyed to a reference document.

Seeding one and not the other is how you end up with a demo where the moderator's
chat is full and the learner's chat says "No messages yet" — which is exactly
what happened before this module existed.
"""

from __future__ import annotations

import frappe

from .batches import RUNNING
from .catalog import HYDRAULICS
from .common import as_user
from .people import INSTRUCTOR, MODERATOR, STUDENT


def seed_discussions() -> dict:
	topics = _batch_topics()
	topics += _lesson_topics()
	return {"topics": len(topics)}


def _topic(doctype: str, docname: str, title: str, opener: str, replies: list):
	"""One thread: a topic owned by whoever raised it, plus its replies.

	Keyed on (reference, title) so a re-run adds nothing. Each reply is keyed on
	its own text for the same reason — a thread that grows by three messages
	every time the seeder runs stops being a demo and starts being a scroll.
	"""
	existing = frappe.db.exists(
		"Discussion Topic",
		{"reference_doctype": doctype, "reference_docname": docname, "title": title},
	)

	if existing:
		topic = frappe.get_doc("Discussion Topic", existing)
	else:
		with as_user(opener):
			topic = frappe.new_doc("Discussion Topic")
			topic.update(
				{"reference_doctype": doctype, "reference_docname": docname, "title": title}
			)
			topic.insert(ignore_permissions=True)

	for author, text in replies:
		if frappe.db.exists("Discussion Reply", {"topic": topic.name, "reply": text}):
			continue

		with as_user(author):
			reply = frappe.new_doc("Discussion Reply")
			reply.update({"topic": topic.name, "reply": text})
			reply.insert(ignore_permissions=True)

	return topic


def _batch_topics() -> list:
	"""What the cohort talks about between sessions.

	Only moderators, evaluators and enrolled learners may reply here —
	`lms.lms.utils.validate_batch_access` says so, and a batch *instructor* who is
	not also enrolled does not qualify. So the staff voice in these threads is the
	moderator's; the instructors answer in the lesson threads below, where
	`validate_course_access` does let them in.
	"""
	return [
		_topic(
			"LMS Batch",
			RUNNING,
			"Recording for Thursday's pump sizing clinic?",
			STUDENT,
			[
				(
					STUDENT,
					"<p>I had a shift clash and missed the second half. Is the recording up "
					"anywhere yet?</p>",
				),
				(
					MODERATOR,
					"<p>Up now — it is linked from the class in the Classes tab. The sizing "
					"walkthrough starts around 34 minutes.</p>",
				),
				(STUDENT, "<p>Found it, thank you.</p>"),
			],
		),
		_topic(
			"LMS Batch",
			RUNNING,
			"Can we use our own plant data for the report?",
			"priya@learno.test",
			[
				(
					"priya@learno.test",
					"<p>Would you rather we sized the pump for the worked example, or for a "
					"real circuit from our own site?</p>",
				),
				(
					MODERATOR,
					"<p>Ivan's answer from the clinic: real circuit every time, if you have "
					"the numbers. Say which system it is and state your assumptions — that is "
					"most of the mark.</p>",
				),
				(
					"diego@learno.test",
					"<p>Mine is a mobile unit rather than a fixed press. Still fine?</p>",
				),
				(
					MODERATOR,
					"<p>Fine, and more interesting. Duty cycles on mobile plant are much less "
					"forgiving — flag it in your intro paragraph.</p>",
				),
			],
		),
		_topic(
			"LMS Batch",
			RUNNING,
			"Evaluation slots — how long do they run?",
			"mei@learno.test",
			[
				(
					"mei@learno.test",
					"<p>Booking the certificate evaluation. Is half an hour the whole thing?</p>",
				),
				(
					MODERATOR,
					"<p>Half an hour, and Eva runs it as a conversation rather than a test. "
					"Bring a circuit you have worked on.</p>",
				),
			],
		),
	]


def _lesson_topics() -> list:
	"""Questions under specific lessons — the tab is otherwise always empty."""
	lessons = frappe.get_all(
		"Course Lesson",
		filters={"course": HYDRAULICS, "is_published": 1},
		fields=["name", "title"],
		order_by="creation",
		limit=3,
	)
	if len(lessons) < 3:
		return []

	return [
		_topic(
			"Course Lesson",
			lessons[0].name,
			"Is pressure really not the pump's doing?",
			"arjun@learno.test",
			[
				(
					"arjun@learno.test",
					"<p>The lesson says the pump makes flow, not pressure. But the nameplate "
					"on ours says 210 bar. What is that number then?</p>",
				),
				(
					INSTRUCTOR,
					"<p>That is the pressure the pump is <em>rated to withstand</em>, not one "
					"it generates. Dead-head a pump into an open tank and you will read "
					"almost nothing on the gauge.</p>",
				),
			],
		),
		_topic(
			"Course Lesson",
			lessons[1].name,
			"Which symbol is the pilot line again?",
			"fatima@learno.test",
			[
				(
					"fatima@learno.test",
					"<p>Dashed versus dotted — I keep mixing them up on the reference sheet.</p>",
				),
				(
					"priya@learno.test",
					"<p>Dashed is pilot, dotted is drain. I wrote it on the top of my copy.</p>",
				),
				(INSTRUCTOR, "<p>That is it. Dashed pilots, dotted drains.</p>"),
			],
		),
		_topic(
			"Course Lesson",
			lessons[2].name,
			"Where does the 10% leakage allowance come from?",
			STUDENT,
			[
				(
					STUDENT,
					"<p>Is the 10% a standard, or a rule of thumb from experience?</p>",
				),
				(
					INSTRUCTOR,
					"<p>Rule of thumb, and a conservative one. New gear pumps run closer to "
					"3–5%; ten covers a system a few years into its life.</p>",
				),
			],
		),
	]
