"""The course catalogue: courses, chapters, lessons and the assessments in them.

The catalogue is built to cover **states**, not just content. A demo that only
contains one published, free, finished course cannot show the course card grid,
the draft badge, the "upcoming" ribbon, the paid checkout, or the editor's
half-finished view — so the four courses here are deliberately in four different
states, and the lessons inside them deliberately span all four `item_type`s the
session player knows how to render.

The same logic drives the assessments. There is an objective quiz (auto-scored,
shows a result instantly), a subjective quiz (goes into an evaluator's queue and
blocks progress until marked), a graded assignment, and a programming exercise
with test cases — because those are four different screens, on four different
sidebars, for three different roles.
"""

from __future__ import annotations

import frappe

from .common import (
	as_user,
	assignment_block,
	bullets,
	editorjs,
	heading,
	para,
	quiz_block,
	upload,
	upsert,
	youtube,
)
from .handouts import seed_handouts
from .people import INSTRUCTOR, INSTRUCTOR_2

CATEGORIES = ["Engineering", "Safety & Compliance", "Data & Analytics", "Leadership"]

#: Course slugs, named once so batches, programs, certificates and the calendar
#: can all refer to the same course without a magic string in five files.
HYDRAULICS = "demo-hydraulic-systems"
SAFETY = "demo-industrial-safety"
FLUIDS = "demo-applied-fluid-dynamics"
DRAFT = "demo-plant-automation-draft"

OBJECTIVE_QUIZ = "demo-hydraulics-knowledge-check"
SUBJECTIVE_QUIZ = "demo-safety-scenario-review"
ASSIGNMENT = "demo-pump-selection-report"
EXERCISE = "demo-reynolds-number"


def seed_catalog() -> dict:
	"""Build the whole catalogue and return the handles the rest of the seeder needs.

	Assessments are created **before** the courses that contain them but linked
	back to those courses **after** — a chicken-and-egg the doctypes create
	between them. A lesson names its quiz, so the quiz has to exist first; but
	`LMS Quiz.course` is a Link, so the course has to exist before that field can
	be written. Splitting the link into a second pass is what breaks the cycle.
	"""
	_seed_categories()
	# Real PDFs, written before the lessons that link them: an `upload` block
	# pointing at a URL with no file behind it lists happily and downloads
	# nothing, which is a failure you only discover mid-demo.
	files = seed_handouts()

	quiz = _objective_quiz()
	subjective = _subjective_quiz()
	assignment = _assignment()
	exercise = _exercise()

	hydraulics = _hydraulics_course(quiz, assignment, exercise, files)
	safety = _safety_course(subjective, files)
	fluids = _fluids_course()
	draft = _draft_course()

	_link_to_courses(
		[
			(quiz, HYDRAULICS),
			(subjective, SAFETY),
			(assignment, HYDRAULICS),
			(exercise, HYDRAULICS),
		]
	)

	return {
		"courses": [hydraulics, safety, fluids, draft],
		"published": [hydraulics, safety, fluids],
		"quiz": quiz,
		"subjective_quiz": subjective,
		"assignment": assignment,
		"exercise": exercise,
	}


def _seed_categories():
	for category in CATEGORIES:
		upsert("LMS Category", category, {"category": category})


def _link_to_courses(links: list):
	"""Second pass: point each assessment at its course now that the course exists.

	A direct field write rather than a save, because these documents are already
	correct in every other respect and a full save would re-run validations that
	have nothing to do with the one field being set.

	The in-memory handle is updated alongside the row. Skipping that is a silent
	bug rather than a loud one: `seed_catalog` hands these very objects to the
	stages below it, and a submission built from a handle whose `course` is still
	`None` saves happily and simply never appears in the course's inbox.
	"""
	for doc, course in links:
		if frappe.db.get_value(doc.doctype, doc.name, "course") != course:
			frappe.db.set_value(doc.doctype, doc.name, "course", course)
		doc.course = course


# --- courses ----------------------------------------------------------------


def _course(name, owner, values, chapters):
	"""Create one course and rebuild its chapter/lesson tree underneath it.

	Owned by ``owner`` rather than by Administrator, because half the demo is
	showing that an instructor sees their own courses and not everybody else's,
	and ownership is what that hangs on.
	"""
	instructors = values.pop("_instructors", [owner])

	with as_user(owner):
		course = upsert(
			"LMS Course",
			name,
			values,
			{"instructors": [{"instructor": who} for who in instructors]},
		)
		chapter_names = [_chapter(course, index, spec) for index, spec in enumerate(chapters, start=1)]
		# Reload before the final save: creating lessons updates the course's own
		# lesson counter behind our back, so the in-memory copy is already stale
		# by the time the chapter list is ready to write.
		course.reload()
		course.set("chapters", [{"chapter": c} for c in chapter_names])
		course.save(ignore_permissions=True)
	return course


def _chapter(course, index: int, spec: dict) -> str:
	"""One chapter plus its lessons, keyed on (course, title) so re-runs update."""
	existing = frappe.db.exists("Course Chapter", {"course": course.name, "title": spec["title"]})
	chapter = upsert(
		"Course Chapter",
		existing,
		{
			"course": course.name,
			"title": spec["title"],
			"course_title": course.title,
			"is_published": spec.get("published", 1),
			"learning_objective": spec.get("objective"),
		},
	)

	lesson_names = [
		_lesson(course, chapter, position, lesson)
		for position, lesson in enumerate(spec["lessons"], start=1)
	]
	chapter.reload()
	chapter.set("lessons", [{"lesson": lesson} for lesson in lesson_names])
	chapter.save(ignore_permissions=True)
	return chapter.name


def _lesson(course, chapter, position: int, spec: dict) -> str:
	existing = frappe.db.exists(
		"Course Lesson", {"course": course.name, "chapter": chapter.name, "title": spec["title"]}
	)
	lesson = upsert(
		"Course Lesson",
		existing,
		{
			"course": course.name,
			"chapter": chapter.name,
			"title": spec["title"],
			"content": spec["content"],
			"item_type": spec.get("item_type", "Lecture"),
			"is_published": spec.get("published", 1),
			"duration_minutes": spec.get("minutes", 12),
			"include_in_preview": spec.get("preview", 0),
			"description": spec.get("description"),
			"quiz": spec.get("quiz"),
			"assignment": spec.get("assignment"),
			"exercise": spec.get("exercise"),
		},
	)
	return lesson.name


def _hydraulics_course(quiz, assignment, exercise, files):
	"""The flagship: published, free, certified, and the one with real depth.

	This is the course every other part of the demo points at — the cohort runs
	it, the program opens with it, the certificate is issued for it — so it is
	the one that carries a full three-chapter arc with every lesson type in it.
	"""
	return _course(
		HYDRAULICS,
		INSTRUCTOR,
		{
			"title": "Hydraulic Systems Fundamentals",
			"short_introduction": "Pressure, flow and control — the working knowledge behind every hydraulic circuit on the floor.",
			"description": (
				"<p>A hands-on introduction to the hydraulic systems that move industrial "
				"machinery. You will read circuit diagrams, size a pump against a real duty "
				"cycle, and diagnose the three failures that account for most downtime.</p>"
				"<p>No prior fluid-power experience is assumed. If you can read a spanner "
				"size you can take this course.</p>"
			),
			"category": "Engineering",
			"tags": "Hydraulics, Maintenance, Fundamentals",
			"published": 1,
			"featured": 1,
			"enable_certification": 1,
			"level": "Beginner Level",
			"language": "English",
			"subtitle": "From first principles to a working circuit",
			"course_type": "Course",
			"time_commitment": "2-4 hours per week",
			"card_gradient": "Blue",
			"enforce_lesson_completion": 1,
			"completion_deadline_days": 45,
			"welcome_message": "<p>Welcome aboard. Start with Chapter 1 — it sets up every diagram that follows.</p>",
			"congratulations_message": "<p>That is the whole circuit, end to end. Your certificate is on the Certificate tab.</p>",
			"learning_objectives": _objectives(
				"Read and trace a hydraulic circuit diagram",
				"Size a pump and reservoir against a duty cycle",
				"Diagnose contamination, cavitation and overheating",
			),
			"requirements": _objectives(
				"Basic workshop safety training",
				"Comfort with simple algebra",
			),
			"intended_learners": _objectives(
				"Maintenance technicians moving into fluid power",
				"Graduate engineers on a plant rotation",
			),
			"_instructors": [INSTRUCTOR, INSTRUCTOR_2],
		},
		[
			{
				"title": "Getting Started",
				"objective": "Understand what a hydraulic system is for and why pressure is not force.",
				"lessons": [
					{
						"title": "Why hydraulics?",
						"minutes": 8,
						"preview": 1,
						"description": "The one-minute version of why a 20 kg pump moves a 40 tonne press.",
						"content": editorjs(
							heading("Why hydraulics?"),
							para(
								"A hydraulic system trades a small force over a long distance for a "
								"large force over a short one. Everything else in this course is a "
								"consequence of that sentence."
							),
							youtube("QhA4h6qD4wY"),
							bullets(
								[
									"Pressure is what the load creates, not what the pump delivers.",
									"Flow is what sets speed.",
									"Every leak is a heat source before it is a puddle.",
								]
							),
						),
					},
					{
						"title": "Pressure, flow and the circuit diagram",
						"minutes": 15,
						"description": "The symbols you will see on every drawing for the rest of your career.",
						"content": editorjs(
							heading("Reading the drawing"),
							para(
								"Hydraulic schematics are drawn in ISO 1219 symbols. Learn eight of "
								"them and you can read almost any industrial circuit."
							),
							upload(files["symbols"], "ISO 1219 symbol reference.pdf"),
							para("Download the symbol sheet above and keep it next to the drawing."),
						),
					},
				],
			},
			{
				"title": "Core Concepts",
				"objective": "Size components and prove you can score the theory.",
				"lessons": [
					{
						"title": "Sizing a pump against a duty cycle",
						"minutes": 20,
						"content": editorjs(
							heading("Sizing a pump"),
							para(
								"Start from the slowest acceptable actuator speed, not from the pump "
								"catalogue. The catalogue will always sell you more flow than the "
								"circuit can dissipate."
							),
							bullets(
								[
									"Work out required flow at peak actuator speed.",
									"Add 10% for internal leakage on a worn system.",
									"Check the reservoir can hold three times the per-minute flow.",
								]
							),
							upload(files["duty_cycle"], "Duty cycle worksheet.pdf"),
						),
					},
					{
						"title": "Knowledge check",
						"item_type": "Quiz",
						"minutes": 10,
						"quiz": quiz.name,
						"description": "Five questions. You need 60% to move on.",
						"content": editorjs(
							para("Five questions on everything covered so far. Instant result."),
							quiz_block(quiz.name),
						),
					},
					{
						"title": "Pump selection report",
						"item_type": "Assignment",
						"minutes": 45,
						"assignment": assignment.name,
						"description": "Pick a pump for the press circuit and defend the choice.",
						"content": editorjs(
							para(
								"Write up your pump choice for the 40 tonne press circuit. Your "
								"instructor grades this one by hand."
							),
							assignment_block(assignment.name),
						),
					},
				],
			},
			{
				"title": "Practice",
				"objective": "Apply the maths in code and wrap up.",
				"lessons": [
					{
						"title": "Compute the Reynolds number",
						"item_type": "Coding Exercise",
						"minutes": 30,
						"exercise": exercise.name,
						"description": "Turn the laminar/turbulent rule of thumb into code.",
						"content": editorjs(
							heading("From formula to function"),
							para(
								"Whether flow is laminar or turbulent decides your pressure drop. "
								"Write the function that decides it."
							),
						),
					},
					{
						"title": "Where to go next",
						"minutes": 6,
						"content": editorjs(
							heading("Where to go next"),
							para(
								"You can now read a circuit, size its pump and spot the three common "
								"failures. Applied Fluid Dynamics picks up where this leaves off."
							),
							bullets(
								[
									"Join the Autumn Cohort discussion channel and post your report.",
									"Book an office-hours slot if the sizing worksheet fought back.",
									"Claim your certificate from the Certificate tab.",
								]
							),
						),
					},
				],
			},
		],
	)


def _safety_course(subjective, files):
	"""Paid, certified-by-evaluation, and taught by the second instructor.

	Paid because the billing screens have to have something to render, and
	evaluated because the evaluator shell needs a queue that is not empty.
	"""
	return _course(
		SAFETY,
		INSTRUCTOR_2,
		{
			"title": "Industrial Safety & Compliance",
			"short_introduction": "The regulations that govern the plant floor, and what they mean at 6am on a Tuesday.",
			"description": (
				"<p>Compliance is not paperwork; it is the set of decisions you make when "
				"something is already going wrong. This course works through lock-out "
				"procedures, permit-to-work, and incident reporting using real cases.</p>"
			),
			"category": "Safety & Compliance",
			"tags": "Safety, Compliance, Regulation",
			"published": 1,
			"paid_course": 1,
			"course_price": 4900,
			"currency": "INR",
			"amount_usd": 59,
			"enable_certification": 1,
			"level": "Intermediate Level",
			"language": "English",
			"card_gradient": "Amber",
			"time_commitment": "0-2 hours per week",
			"learning_objectives": _objectives(
				"Run a lock-out/tag-out procedure end to end",
				"Raise and close a permit to work",
				"Write an incident report that survives an audit",
			),
			"_instructors": [INSTRUCTOR_2],
		},
		[
			{
				"title": "Regulatory Ground Rules",
				"lessons": [
					{
						"title": "Who regulates what",
						"minutes": 12,
						"preview": 1,
						"content": editorjs(
							heading("Who regulates what"),
							para(
								"Three bodies, three different powers, and only one of them can shut "
								"your line down on the spot. Knowing which is which saves a day."
							),
						),
					},
					{
						"title": "Lock-out, tag-out",
						"minutes": 18,
						"content": editorjs(
							heading("Lock-out, tag-out"),
							para("Six steps, in order, every time. The order is the whole point."),
							upload(files["loto"], "LOTO checklist.pdf"),
						),
					},
				],
			},
			{
				"title": "Applied Judgement",
				"lessons": [
					{
						"title": "Permit to work in practice",
						"minutes": 15,
						"content": editorjs(
							heading("Permit to work"),
							para(
								"A permit is a conversation with a signature at the end. This lesson "
								"is about the conversation."
							),
						),
					},
					{
						"title": "Scenario review",
						"item_type": "Quiz",
						"minutes": 25,
						"quiz": subjective.name,
						"description": "Written answers, marked by an evaluator.",
						"content": editorjs(
							para(
								"Three scenarios, written answers. An evaluator marks these by hand, "
								"so your result appears once they have."
							),
							quiz_block(subjective.name),
						),
					},
					{
						"title": "Reporting and closing out",
						"minutes": 10,
						"content": editorjs(
							heading("Closing out"),
							para(
								"The report is written for somebody who was not there and will read "
								"it two years from now. Write for them."
							),
						),
					},
				],
			},
		],
	)


def _fluids_course():
	"""Published but flagged upcoming — the state that renders the 'coming soon' card."""
	return _course(
		FLUIDS,
		INSTRUCTOR,
		{
			"title": "Applied Fluid Dynamics",
			"short_introduction": "Pressure drop, turbulence and pump curves for people who maintain real systems.",
			"description": (
				"<p>The sequel to Hydraulic Systems Fundamentals. Where that course got a "
				"circuit working, this one makes it efficient.</p>"
			),
			"category": "Engineering",
			"tags": "Fluid Dynamics, Advanced",
			"published": 1,
			"upcoming": 1,
			"level": "Expert Level",
			"language": "English",
			"card_gradient": "Teal",
			"enable_certification": 1,
			"_instructors": [INSTRUCTOR],
		},
		[
			{
				"title": "Losses",
				"lessons": [
					{
						"title": "Major and minor losses",
						"minutes": 20,
						"content": editorjs(
							heading("Where the pressure goes"),
							para("Straight pipe is rarely the problem. Fittings usually are."),
						),
					},
					{
						"title": "Reading a pump curve",
						"minutes": 16,
						"content": editorjs(
							heading("Pump curves"),
							para("The operating point is where the system curve crosses the pump curve."),
						),
					},
				],
			},
			{
				"title": "Efficiency",
				"lessons": [
					{
						"title": "Variable speed drives",
						"minutes": 14,
						"content": editorjs(
							heading("Variable speed drives"),
							para("Throttling a fixed-speed pump is paying for flow you then destroy."),
						),
					},
					{
						"title": "Case study: the 40% saving",
						"minutes": 22,
						"content": editorjs(
							heading("Case study"),
							para("One plant, one pump swap, one year of metering."),
						),
					},
				],
			},
		],
	)


def _draft_course():
	"""Unpublished, half-written — what the course editor looks like mid-build."""
	return _course(
		DRAFT,
		INSTRUCTOR,
		{
			"title": "Plant Automation with PLCs",
			"short_introduction": "Ladder logic for people who already understand the machine.",
			"description": "<p>Draft. Chapter 2 still needs the ladder-logic worked examples.</p>",
			"category": "Engineering",
			"tags": "PLC, Automation",
			"published": 0,
			"status": "In Progress",
			"level": "Intermediate Level",
			"card_gradient": "Violet",
			"_instructors": [INSTRUCTOR],
		},
		[
			{
				"title": "Ladder Logic Basics",
				"lessons": [
					{
						"title": "Contacts, coils and rungs",
						"minutes": 18,
						"content": editorjs(
							heading("Contacts, coils and rungs"),
							para("A rung reads left to right and means 'if this, then that'."),
						),
					},
				],
			},
			{
				"title": "Worked Examples",
				"published": 0,
				"lessons": [
					{
						"title": "Conveyor interlock (draft)",
						"minutes": 0,
						"published": 0,
						"content": editorjs(para("TODO: worked example, with the timing diagram.")),
					},
				],
			},
		],
	)


def _objectives(*lines) -> list:
	return [{"objective": line} for line in lines]


# --- assessments ------------------------------------------------------------


def _objective_quiz():
	"""Auto-scored multiple choice — instant result, no human in the loop."""
	questions = [
		_question(
			"In a hydraulic circuit, what determines actuator speed?",
			[("Flow rate", 1), ("System pressure", 0), ("Fluid colour", 0), ("Reservoir size", 0)],
			explanation="Pressure rises to meet the load; flow sets how fast the actuator moves.",
		),
		_question(
			"Pressure in a hydraulic system is created by:",
			[
				("The pump, directly", 0),
				("Resistance to flow", 1),
				("The relief valve", 0),
				("The accumulator", 0),
			],
			explanation="A pump delivers flow. Pressure is what the resistance to that flow creates.",
		),
		_question(
			"Which of these are common causes of hydraulic overheating?",
			[
				("Internal leakage", 1),
				("Undersized reservoir", 1),
				("Clean filters", 0),
				("Continuous relief valve operation", 1),
			],
			multiple=True,
		),
		_question(
			"Cavitation happens when:",
			[
				("Pressure at the pump inlet drops below vapour pressure", 1),
				("The fluid is too cold", 0),
				("The relief valve is set too high", 0),
				("The actuator stalls", 0),
			],
		),
		_question(
			"What should you check first on a system that has lost pressure entirely?",
			[
				("Fluid level and the suction strainer", 1),
				("The actuator seals", 0),
				("The circuit diagram revision", 0),
				("The pump nameplate", 0),
			],
		),
	]

	return upsert(
		"LMS Quiz",
		OBJECTIVE_QUIZ,
		{
			"title": "Hydraulics Knowledge Check",
			"quiz_type": "Objective",
			"passing_percentage": 60,
			"total_marks": 25,
			"max_attempts": 3,
			"show_answers": 1,
			"show_submission_history": 1,
			"duration": "00:10:00",
		},
		{"questions": [{"question": q.name, "marks": 5, "type": "Choices"} for q in questions]},
	)


def _subjective_quiz():
	"""Open-ended and blocking — this is what fills the evaluator's queue."""
	questions = [
		_open_question(
			"A contractor asks you to bypass an interlock 'just for ten minutes'. "
			"Write the exact words you would use to refuse, and what you would offer instead."
		),
		_open_question(
			"Describe a lock-out you have seen done badly. What was missing, and what could "
			"have gone wrong as a result?"
		),
		_open_question(
			"You find an incident report that omits a near-miss you witnessed. What do you do, "
			"and in what order?"
		),
	]

	return upsert(
		"LMS Quiz",
		SUBJECTIVE_QUIZ,
		{
			"title": "Safety Scenario Review",
			"quiz_type": "Subjective",
			"block_progress_until_evaluated": 1,
			"passing_percentage": 70,
			"total_marks": 30,
			"max_attempts": 1,
		},
		{"questions": [{"question": q.name, "marks": 10, "type": "Open Ended"} for q in questions]},
	)


def _question(text, options, multiple=False, explanation=None):
	"""One multiple-choice question, keyed on its text so re-runs update in place."""
	values = {
		"question": text,
		"type": "Choices",
		"multiple": 1 if multiple else 0,
	}
	for index, (option, correct) in enumerate(options, start=1):
		values[f"option_{index}"] = option
		values[f"is_correct_{index}"] = correct
		if correct and explanation:
			values[f"explanation_{index}"] = explanation

	existing = frappe.db.exists("LMS Question", {"question": text})
	return upsert("LMS Question", existing, values)


def _open_question(text):
	existing = frappe.db.exists("LMS Question", {"question": text})
	return upsert("LMS Question", existing, {"question": text, "type": "Open Ended"})


def _assignment():
	existing = frappe.db.exists("LMS Assignment", {"title": "Pump Selection Report"})
	return upsert(
		"LMS Assignment",
		existing,
		{
			"title": "Pump Selection Report",
			"type": "Text",
			"is_published": 1,
			"grade_assignment": 1,
			"estimated_duration": 45,
			"description": "Choose a pump for the 40 tonne press circuit and justify it.",
			"question": (
				"<p>The press circuit needs 38 L/min at 210 bar, running 40% of a shift.</p>"
				"<p>Pick a pump from any manufacturer's catalogue and justify the choice in "
				"250 words. State your assumed volumetric efficiency and say what you would "
				"change if the duty cycle rose to 80%.</p>"
			),
			"instructions": (
				"<p>Answers are marked on reasoning, not on which pump you picked. Show the "
				"flow calculation.</p>"
			),
			"show_answer": 0,
		},
	)


def _exercise():
	existing = frappe.db.exists("LMS Programming Exercise", {"title": "Compute the Reynolds Number"})
	return upsert(
		"LMS Programming Exercise",
		existing,
		{
			"title": "Compute the Reynolds Number",
			"language": "Python",
			"is_published": 1,
			"problem_statement": (
				"<p>Write <code>flow_regime(velocity, diameter, kinematic_viscosity)</code> "
				"which returns <code>\"laminar\"</code> below Re 2300, <code>\"turbulent\"</code> "
				"above Re 4000, and <code>\"transitional\"</code> in between.</p>"
				"<p>Re = velocity × diameter / kinematic viscosity.</p>"
			),
			"starter_code": (
				"def flow_regime(velocity, diameter, kinematic_viscosity):\n"
				"    # Return 'laminar', 'transitional' or 'turbulent'\n"
				"    pass\n"
			),
			"solution_code": (
				"def flow_regime(velocity, diameter, kinematic_viscosity):\n"
				"    re = velocity * diameter / kinematic_viscosity\n"
				"    if re < 2300:\n"
				"        return 'laminar'\n"
				"    if re > 4000:\n"
				"        return 'turbulent'\n"
				"    return 'transitional'\n"
			),
			"hints": "<p>Compute Re once, then compare. Watch the boundaries — they are exclusive.</p>",
		},
		{
			"test_cases": [
				{"input": "flow_regime(0.5, 0.02, 0.00005)", "expected_output": "laminar"},
				{"input": "flow_regime(4.0, 0.05, 0.00002)", "expected_output": "turbulent"},
				{"input": "flow_regime(1.5, 0.04, 0.00002)", "expected_output": "transitional"},
			]
		},
	)
