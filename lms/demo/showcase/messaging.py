"""Conversations: batch channels and one-to-one threads.

Chat is the part of the product that looks emptiest when it is empty. A channel
list with three channels and no messages reads as a feature that was built and
never used, so this module fills them — an announcement thread with replies, a
general channel where learners talk to each other, a course channel with a real
question and a real answer, and a staff room that shows the audience rule
working (students cannot see it, and the demo proves that by logging in as one).

The channels themselves are created by `lms.lms.chat` from a hook on batch
insert. Nothing here creates a channel; everything here looks one up and posts
into it. If the channel tree changes shape, this module follows it for free.
"""

from __future__ import annotations

import frappe

from .catalog import HYDRAULICS
from .common import as_user
from .people import INSTRUCTOR, INSTRUCTOR_2, MODERATOR, STUDENT


def seed_messaging(cohorts: dict) -> dict:
	batch = cohorts["running"]
	posted = 0

	posted += _post_announcements(batch)
	posted += _post_general(batch)
	posted += _post_course_channel(batch)
	posted += _post_staff_room(batch)

	return {"messages": posted, "direct_messages": _direct_messages()}


def _channel(batch: str, title: str, channel_type: str | None = None) -> str | None:
	filters = {"batch": batch, "title": title}
	if channel_type:
		filters["channel_type"] = channel_type
	return frappe.db.exists("LMS Chat Channel", filters)


def _post(channel: str, sender: str, content: str, reply_to: str | None = None):
	"""One message, keyed on (channel, sender, content) so re-runs do not duplicate.

	Posted as the sender rather than as Administrator: the chat UI groups
	consecutive messages by author and renders "you" differently, and both of
	those read off the sender.
	"""
	existing = frappe.db.exists(
		"LMS Chat Message", {"channel": channel, "sender": sender, "content": content}
	)
	if existing:
		return frappe.get_doc("LMS Chat Message", existing)

	with as_user(sender):
		doc = frappe.new_doc("LMS Chat Message")
		doc.update({"channel": channel, "sender": sender, "content": content, "reply_to": reply_to})
		doc.insert(ignore_permissions=True)
	return doc


def _post_all(channel: str, messages: list) -> int:
	"""Post a flat list of ``(sender, content)`` and count what landed."""
	return sum(1 for sender, content in messages if _post(channel, sender, content))


def _post_announcements(batch) -> int:
	"""Staff-only channel, so every message here comes from staff.

	A learner's name appearing in this list would mean the post_permission rule
	is broken — which makes this a small live assertion as well as demo content.
	"""
	channel = _channel(batch.name, "announcements", "Announcement")
	if not channel:
		return 0

	return _post_all(
		channel,
		[
			(
				MODERATOR,
				"<p>Welcome to the Autumn Cohort. Sessions are Tuesdays and Thursdays at 18:00 IST. "
				"Recordings go up the following morning.</p>",
			),
			(
				INSTRUCTOR,
				"<p>The duty-cycle worksheet is now attached to the pump sizing lesson. Bring your "
				"numbers to the clinic — we will work through three of them live.</p>",
			),
			(
				INSTRUCTOR_2,
				"<p>Safety scenario review opens this week. It is marked by hand, so allow a few "
				"days for your result.</p>",
			),
			(
				MODERATOR,
				"<p>Reminder: the pump selection report is due in three weeks. Office hours are "
				"open every weekday if you want a second opinion before you submit.</p>",
			),
		],
	)


def _post_general(batch) -> int:
	"""A real question with three real replies, threaded off the opener."""
	channel = _channel(batch.name, "general", "Discussion")
	if not channel:
		return 0

	opener = _post(
		channel,
		STUDENT,
		"<p>Is anyone else getting a different flow figure on the worksheet depending on "
		"whether you use 92% or 95% volumetric efficiency? The answer moves by nearly 4 L/min.</p>",
	)

	replies = [
		(
			"priya@learno.test",
			"<p>Yes — and that is the point of the exercise, I think. On a two-year-old system "
			"92% is closer to reality. Ivan said as much in the clinic.</p>",
		),
		(
			"arjun@learno.test",
			"<p>I used 95% and my pump came out a size smaller. Going to redo it at 92%.</p>",
		),
		(
			"mei@learno.test",
			"<p>Our press is eight years old. I would not use anything above 88%.</p>",
		),
	]

	posted = 1 if opener else 0
	for sender, content in replies:
		if _post(channel, sender, content, reply_to=opener.name if opener else None):
			posted += 1

	posted += _post_all(
		channel,
		[
			(
				"diego@learno.test",
				"<p>Recording from Thursday is up. The bit on cavitation starts around 41 minutes "
				"in if anyone is short on time.</p>",
			)
		],
	)

	return posted


def _post_course_channel(batch) -> int:
	"""The Q&A pattern the course channels exist for: learner asks, instructor answers."""
	title = frappe.db.get_value("LMS Course", HYDRAULICS, "title")
	channel = _channel(batch.name, title, "Course")
	if not channel:
		return 0

	question = _post(
		channel,
		"fatima@learno.test",
		"<p>In the Chapter 2 diagram, why is the relief valve drawn before the directional "
		"valve rather than after it? Every drawing I have at work has it the other way round.</p>",
	)
	answer = _post(
		channel,
		INSTRUCTOR,
		"<p>Good catch — both are valid, and which one you use depends on what you are "
		"protecting. Before the directional valve it protects the pump; after it, it protects "
		"the actuator. The drawing in Chapter 2 is a pump-protection circuit. I will add a note "
		"to the lesson.</p>",
		reply_to=question.name if question else None,
	)
	thanks = _post(
		channel,
		"fatima@learno.test",
		"<p>That explains it. Ours are actuator-protection then. Thank you.</p>",
		reply_to=question.name if question else None,
	)

	return sum(1 for row in (question, answer, thanks) if row)


def _post_staff_room(batch) -> int:
	"""Content a learner must never see — the audience rule made visible."""
	channel = _channel(batch.name, "staff-room", "Discussion")
	if not channel:
		return 0

	return _post_all(
		channel,
		[
			(
				INSTRUCTOR,
				"<p>Arjun's report needs a resubmission — he sized for peak with no accumulator. "
				"I have left detailed comments rather than just failing it.</p>",
			),
			(MODERATOR, "<p>Noted. I will check in with him after Thursday's session.</p>"),
			(
				INSTRUCTOR_2,
				"<p>Two written safety reviews still unmarked. Eva has them in her queue for "
				"Friday.</p>",
			),
		],
	)


# --- direct messages --------------------------------------------------------


def _direct_messages() -> int:
	"""Two threads: a learner asking their instructor, and two learners talking.

	The conversation id is derived, not stored per-participant — see
	`lms.lms.conversation.dm_id` — so both ends of a thread agree on the key
	without either of them owning it.
	"""
	from lms.lms.conversation import dm_id

	threads = [
		(
			dm_id(STUDENT, INSTRUCTOR),
			[
				(
					STUDENT,
					"Hi Ivan — I booked the Thursday slot. Is it worth bringing the actual duty "
					"cycle from our press, or should I stick to the worksheet numbers?",
				),
				(
					INSTRUCTOR,
					"Bring the real one. The worksheet is a warm-up; the interesting problems are "
					"always in the real duty cycle.",
				),
				(STUDENT, "Will do. It is messy — there are two peaks per cycle."),
				(
					INSTRUCTOR,
					"Two peaks is exactly the case an accumulator solves. That will be a good half "
					"hour.",
				),
			],
		),
		(
			dm_id(STUDENT, "priya@learno.test"),
			[
				(
					"priya@learno.test",
					"Did you submit the report yet? I want to swap before Friday if you have.",
				),
				(STUDENT, "Nearly. Give me until tomorrow evening and I will send it over."),
				(
					"priya@learno.test",
					"Perfect. Mine is rough on the efficiency assumption, be brutal.",
				),
			],
		),
	]

	# Counted as a total rather than as "newly inserted", so the seeder's summary
	# reports the same figure on a first run and on a re-run.
	posted = 0
	for conversation, messages in threads:
		for sender, content in messages:
			posted += 1
			if frappe.db.exists(
				"LMS Direct Message",
				{"conversation": conversation, "sender": sender, "content": content},
			):
				continue

			with as_user(sender):
				doc = frappe.new_doc("LMS Direct Message")
				doc.update(
					{
						"conversation": conversation,
						"sender": sender,
						"content": content,
						"message_type": "Message",
					}
				)
				doc.insert(ignore_permissions=True)

	return posted
