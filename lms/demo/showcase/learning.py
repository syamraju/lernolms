"""What the learners have actually done: enrollments, progress and submissions.

An empty course is a screenshot; a course with a cohort halfway through it is a
demo. Every number the product shows — the continue-learning card, the progress
ring, the leader board, the instructor's submissions inbox, the evaluator's
queue — is derived from rows in here, so the shape of this module is really the
shape of what the demo can show.

Progress is spread deliberately rather than randomly. One learner has finished a
course (so the certificate and the congratulations screen have something to
render), one is mid-course (so "continue learning" resumes somewhere sensible),
one has barely started, and one has not started at all. The same spread runs
through the submissions: passed, failed, and not-yet-graded all exist, because
those are three different rows in the instructor's inbox and three different
badges in the learner's.
"""

from __future__ import annotations

import frappe

from .catalog import FLUIDS, HYDRAULICS, SAFETY
from .common import as_user, find_or_create, stamp
from .people import EVALUATOR, INSTRUCTOR, STUDENT

#: (course, learner, lessons-completed). ``None`` means every lesson.
#: Ordered so the story reads top to bottom: the demo student is mid-way through
#: the flagship course and finished the paid one.
PROGRESS_PLAN = [
	(HYDRAULICS, STUDENT, 4),
	(HYDRAULICS, "priya@learno.test", None),
	(HYDRAULICS, "arjun@learno.test", 6),
	(HYDRAULICS, "mei@learno.test", 2),
	(HYDRAULICS, "diego@learno.test", 1),
	(HYDRAULICS, "fatima@learno.test", 0),
	(SAFETY, STUDENT, None),
	(SAFETY, "priya@learno.test", 3),
	(SAFETY, "mei@learno.test", 1),
	(SAFETY, "diego@learno.test", 0),
	(FLUIDS, STUDENT, 0),
	(FLUIDS, "arjun@learno.test", 0),
]


def seed_learning(catalog: dict) -> dict:
	"""Enroll the cohort, walk them part-way through, and record what they submitted."""
	enrollments = [_enroll(course, member, completed) for course, member, completed in PROGRESS_PLAN]

	_quiz_submissions(catalog["quiz"])
	_subjective_submissions(catalog["subjective_quiz"])
	_assignment_submissions(catalog["assignment"])
	_exercise_submissions(catalog["exercise"])
	_lesson_notes()
	_reviews()

	return {"enrollments": enrollments}


# --- enrollment and progress ------------------------------------------------


def _enroll(course: str, member: str, completed: int | None):
	"""Enroll ``member`` and mark the first ``completed`` lessons done.

	Run as Administrator rather than as the learner: `LMS Enrollment` refuses a
	self-enrollment into a paid course without a matching payment, and the demo
	wants learners inside the paid course without pretending every one of them
	went through a checkout. The controller rewrites `owner` to the member
	anyway, so the row still looks like the learner's own.
	"""
	enrollment = find_or_create(
		"LMS Enrollment",
		{"course": course, "member": member},
		{"member_name": frappe.db.get_value("User", member, "full_name")},
	)

	lessons = _ordered_lessons(course)
	target = len(lessons) if completed is None else min(completed, len(lessons))

	for lesson in lessons[:target]:
		_mark_complete(course, member, lesson)

	if target:
		frappe.db.set_value("LMS Enrollment", enrollment.name, "current_lesson", lessons[target - 1].name)

	return enrollment


def _ordered_lessons(course: str) -> list:
	"""Every lesson of a course, in the order a learner meets them.

	Chapter order comes from the course's own child table and lesson order from
	the chapter's, so this walks both rather than sorting by name — lesson names
	are `{####} {title}`, which sorts by creation, not by curriculum.
	"""
	lessons = []
	for chapter in frappe.get_all(
		"Chapter Reference", filters={"parent": course}, fields=["chapter"], order_by="idx"
	):
		for row in frappe.get_all(
			"Lesson Reference",
			filters={"parent": chapter.chapter},
			fields=["lesson"],
			order_by="idx",
		):
			lessons.append(
				frappe.db.get_value(
					"Course Lesson", row.lesson, ["name", "chapter", "title"], as_dict=True
				)
			)
	return [lesson for lesson in lessons if lesson]


def _mark_complete(course: str, member: str, lesson):
	"""One completed-lesson row, as the learner, so ownership looks real."""
	if frappe.db.exists("LMS Course Progress", {"member": member, "lesson": lesson.name}):
		return

	with as_user(member):
		doc = frappe.new_doc("LMS Course Progress")
		doc.update(
			{
				"course": course,
				"chapter": lesson.chapter,
				"lesson": lesson.name,
				"member": member,
				"status": "Complete",
			}
		)
		doc.insert(ignore_permissions=True)


# --- submissions ------------------------------------------------------------


def _quiz_submissions(quiz):
	"""Auto-scored attempts, spread across pass, near-miss and fail.

	Marks are written per question rather than only as a total so the review
	screen has something to show against each answer — a submission with only a
	score renders as a number and nothing else.
	"""
	plan = [
		(STUDENT, [5, 5, 5, 0, 5]),
		("priya@learno.test", [5, 5, 5, 5, 5]),
		("arjun@learno.test", [5, 0, 5, 5, 0]),
		("mei@learno.test", [0, 5, 0, 0, 5]),
	]

	questions = frappe.get_all(
		"LMS Quiz Question",
		filters={"parent": quiz.name},
		fields=["question", "marks"],
		order_by="idx",
	)

	for member, marks in plan:
		if frappe.db.exists("LMS Quiz Submission", {"quiz": quiz.name, "member": member}):
			continue

		result = []
		for row, awarded in zip(questions, marks, strict=False):
			text = frappe.db.get_value("LMS Question", row.question, "question")
			result.append(
				{
					"question": text,
					"question_name": row.question,
					"answer": _plausible_answer(row.question, correct=bool(awarded)),
					"is_correct": 1 if awarded else 0,
					"marks": awarded,
					"marks_out_of": row.marks,
				}
			)

		with as_user(member):
			doc = frappe.new_doc("LMS Quiz Submission")
			doc.update(
				{
					"quiz": quiz.name,
					"quiz_title": quiz.title,
					"member": member,
					"member_name": frappe.db.get_value("User", member, "full_name"),
					"course": quiz.course,
					"score_out_of": quiz.total_marks,
					"passing_percentage": quiz.passing_percentage,
					"evaluation_status": "Not Required",
				}
			)
			doc.set("result", result)
			doc.insert(ignore_permissions=True)


def _plausible_answer(question: str, correct: bool) -> str:
	"""The option the learner picked — the right one, or the first wrong one.

	Reading the options back off the question means the review screen shows an
	answer that actually appears in the question, instead of a placeholder that
	makes the whole submission look synthetic.
	"""
	doc = frappe.db.get_value(
		"LMS Question",
		question,
		[f"option_{i}" for i in range(1, 5)] + [f"is_correct_{i}" for i in range(1, 5)],
		as_dict=True,
	)
	if not doc:
		return ""

	options = [(doc.get(f"option_{i}"), doc.get(f"is_correct_{i}")) for i in range(1, 5)]
	wanted = [text for text, flag in options if text and bool(flag) == correct]
	return wanted[0] if wanted else next((text for text, _f in options if text), "")


def _subjective_submissions(quiz):
	"""Written answers, one already marked and one still waiting.

	The pending one is the point: it is what makes the evaluator's queue
	non-empty, and what makes the learner's "awaiting evaluation" state visible
	on the same quiz at the same time.
	"""
	questions = frappe.get_all(
		"LMS Quiz Question",
		filters={"parent": quiz.name},
		fields=["question", "marks"],
		order_by="idx",
	)

	answers = [
		"I would say: 'I can't bypass that interlock, and neither can you — it is the "
		"only thing standing between the operator and the ram. Give me ten minutes and "
		"I will raise a permit so you can work on it properly.' Then I would raise the "
		"permit myself so the offer is real rather than a brush-off.",
		"A contractor hung a personal lock but never verified zero energy, so the "
		"accumulator was still charged. The isolation looked complete on the board. If "
		"anyone had opened the line it would have discharged at full pressure.",
		"I would speak to the author first, in private, and give them the chance to add "
		"it. If it is not added within the day I would raise it with the safety lead, "
		"because an incomplete report is worse than none — it makes the gap look checked.",
	]

	plan = [
		(STUDENT, "Pending", None),
		("priya@learno.test", "Evaluated", [9, 8, 9]),
	]

	for member, status, marks in plan:
		if frappe.db.exists("LMS Quiz Submission", {"quiz": quiz.name, "member": member}):
			continue

		result = []
		for index, row in enumerate(questions):
			result.append(
				{
					"question": frappe.db.get_value("LMS Question", row.question, "question"),
					"question_name": row.question,
					"answer": answers[index % len(answers)],
					"marks": (marks or [0, 0, 0])[index] if marks else 0,
					"marks_out_of": row.marks,
					"evaluator_feedback": (
						"Clear reasoning and the right order of actions." if marks else None
					),
				}
			)

		with as_user(member):
			doc = frappe.new_doc("LMS Quiz Submission")
			doc.update(
				{
					"quiz": quiz.name,
					"quiz_title": quiz.title,
					"member": member,
					"member_name": frappe.db.get_value("User", member, "full_name"),
					"course": quiz.course,
					"score_out_of": quiz.total_marks,
					"passing_percentage": quiz.passing_percentage,
					"evaluation_status": status,
					"evaluator": EVALUATOR if marks else None,
					"evaluated_on": stamp(-3, 16) if marks else None,
					"evaluator_comment": (
						"Strong on the refusal script. Tighten the escalation timeline next time."
						if marks
						else None
					),
				}
			)
			doc.set("result", result)
			doc.insert(ignore_permissions=True)


def _assignment_submissions(assignment):
	"""One of each grading state, so the inbox shows all three badges at once."""
	plan = [
		(
			STUDENT,
			"Not Graded",
			"I chose a 45 cc/rev variable displacement piston pump. At 1450 rpm that gives "
			"65 L/min at 100% efficiency; assuming 92% volumetric efficiency on a system "
			"with two years of wear, 60 L/min. That leaves headroom over the 38 L/min duty "
			"without running the relief valve continuously...",
			None,
		),
		(
			"priya@learno.test",
			"Pass",
			"Fixed displacement gear pump at 28 cc/rev, 1450 rpm, with an accumulator to "
			"cover the peak. The press only draws peak flow for 4 seconds in 40, so sizing "
			"for peak wastes energy for the other 36...",
			"Excellent — the accumulator argument is exactly the reasoning this assignment is looking for.",
		),
		(
			"arjun@learno.test",
			"Fail",
			"I picked the biggest pump in the catalogue so it definitely has enough flow.",
			"Oversizing is the failure mode the lesson warns about. Redo with the duty cycle worksheet and resubmit.",
		),
	]

	# The lesson link is what lets a submission be opened from inside the session
	# player rather than only from the instructor's inbox.
	lesson = frappe.db.get_value("Course Lesson", {"assignment": assignment.name}, "name")

	for member, status, answer, comment in plan:
		find_or_create(
			"LMS Assignment Submission",
			{"assignment": assignment.name, "member": member},
			{
				"member_name": frappe.db.get_value("User", member, "full_name"),
				"course": assignment.course,
				"lesson": lesson,
				"assignment_title": assignment.title,
				"type": assignment.type,
				"question": assignment.question,
				"answer": f"<p>{answer}</p>",
				"status": status,
				"comments": f"<p>{comment}</p>" if comment else None,
				"evaluator": INSTRUCTOR if status != "Not Graded" else None,
			},
		)


def _exercise_submissions(exercise):
	"""A passing solution and a near-miss that gets the boundary condition wrong."""
	passing = (
		"def flow_regime(velocity, diameter, kinematic_viscosity):\n"
		"    re = velocity * diameter / kinematic_viscosity\n"
		"    if re < 2300:\n"
		"        return 'laminar'\n"
		"    if re > 4000:\n"
		"        return 'turbulent'\n"
		"    return 'transitional'\n"
	)
	failing = (
		"def flow_regime(velocity, diameter, kinematic_viscosity):\n"
		"    re = velocity * diameter / kinematic_viscosity\n"
		"    # forgot the transitional band entirely\n"
		"    return 'laminar' if re < 2300 else 'turbulent'\n"
	)

	for member, code, status in [
		("priya@learno.test", passing, "Passed"),
		(STUDENT, failing, "Failed"),
	]:
		find_or_create(
			"LMS Programming Exercise Submission",
			{"exercise": exercise.name, "member": member},
			{
				"member_name": frappe.db.get_value("User", member, "full_name"),
				"exercise_title": exercise.title,
				"code": code,
				"status": status,
			},
		)


# --- learner-generated content ----------------------------------------------


def _lesson_notes():
	"""Highlights the demo student made while reading — the notes panel needs rows."""
	lessons = _ordered_lessons(HYDRAULICS)
	if len(lessons) < 3:
		return

	notes = [
		(
			lessons[0],
			"Yellow",
			"Pressure is what the load creates, not what the pump delivers.",
			"<p>This is the sentence the whole first chapter hangs on. Come back to it.</p>",
		),
		(
			lessons[2],
			"Blue",
			"Add 10% for internal leakage on a worn system.",
			"<p>Ask Ivan whether 10% still holds for the older press on line 3.</p>",
		),
	]

	for lesson, colour, highlight, note in notes:
		find_or_create(
			"LMS Lesson Note",
			{"lesson": lesson.name, "member": STUDENT},
			{
				"course": HYDRAULICS,
				"color": colour,
				"highlighted_text": highlight,
				"note": note,
			},
		)


def _reviews():
	"""Ratings on both published courses, so the star average is not one person's opinion."""
	plan = [
		(
			HYDRAULICS,
			"priya@learno.test",
			5,
			"The duty-cycle worksheet alone was worth it. I sized a replacement pump the week after.",
		),
		(
			HYDRAULICS,
			"arjun@learno.test",
			4,
			"Very clear. I would have liked one more worked example in the sizing chapter.",
		),
		(
			HYDRAULICS,
			"mei@learno.test",
			5,
			"Finally understood why our press overheats in summer. Ivan answers questions fast.",
		),
		(
			SAFETY,
			STUDENT,
			4,
			"The scenario quiz is the best part — being marked by a human made me actually think.",
		),
		(
			SAFETY,
			"priya@learno.test",
			5,
			"Nadia's LOTO chapter should be mandatory for every contractor who walks on site.",
		),
	]

	for course, member, rating, text in plan:
		if frappe.db.exists("LMS Course Review", {"course": course, "owner": member}):
			continue

		with as_user(member):
			doc = frappe.new_doc("LMS Course Review")
			doc.update({"course": course, "rating": rating / 5, "review": text})
			doc.insert(ignore_permissions=True)

