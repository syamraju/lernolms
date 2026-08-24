"""Seed `LMS Batch.moderators` for batches that predate the field.

`batch_access.batch_moderators` unions the owner in regardless of what the child
table holds, so an unpatched batch is never orphaned — this makes the table
honest rather than fixing a broken state.

Seeded from `owner` alone, deliberately. The alternative, seeding from
`LMS Batch.instructors`, looked tempting until the data was checked:
`Course Instructor.instructor` is a plain Link to User with no role check, so it
happily names people who do not hold `Moderator` at all. Owner is the field the
creator rule already keys on (LMSBatch.validate_moderators), so seeding from
anything else would put a row in that the rule does not protect.
"""

import frappe


def execute():
	frappe.reload_doc("lms", "doctype", "batch_moderator")
	frappe.reload_doc("lms", "doctype", "lms_batch")

	batches = frappe.get_all("LMS Batch", fields=["name", "owner"])
	for batch in batches:
		if not batch.owner or batch.owner == "Guest":
			continue
		if frappe.db.exists(
			"Batch Moderator",
			{"parent": batch.name, "parenttype": "LMS Batch", "moderator": batch.owner},
		):
			continue
		# Written directly rather than through doc.save(): these rows exist to
		# mirror `owner`, and a full save would re-run every batch validation
		# (seat counts, timetable windows, conferencing accounts) against data
		# that may predate those rules and fail the patch for unrelated reasons.
		frappe.get_doc(
			{
				"doctype": "Batch Moderator",
				"parent": batch.name,
				"parenttype": "LMS Batch",
				"parentfield": "moderators",
				"moderator": batch.owner,
			}
		).insert(ignore_permissions=True)

	frappe.db.commit()
