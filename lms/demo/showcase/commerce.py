"""Money and recognition: payments, a coupon, and badges.

Two small features that are easy to leave out of a demo and awkward to explain
without. Billing has no screen at all until a payment row exists, and the badge
strip on a profile is blank until somebody has been awarded something.

Payments are recorded rather than transacted. Nothing here touches a gateway —
these are the rows a completed checkout would have left behind, written directly
so the billing and invoice screens have something real to render on a site with
no payment gateway configured. The coupon is enabled and unexpired so the
checkout flow itself can still be demoed live.
"""

from __future__ import annotations

import json

import frappe

from .batches import RUNNING
from .catalog import SAFETY
from .common import days, find_or_create, upsert
from .people import STUDENT

SOURCE = "Demo Walkthrough"
COUPON_CODE = "LEARNO25"


def seed_commerce() -> dict:
	source = _source()
	coupon = _coupon()
	payments = _payments(source)
	badges = _badges()

	return {"source": source, "coupon": coupon, "payments": payments, "badges": badges}


def _source():
	"""Where a signup came from. Every payment links one, so it is created first."""
	return upsert("LMS Source", SOURCE, {"source": SOURCE})


def _coupon():
	"""A live, redeemable discount, so the checkout screen can be demoed end to end."""
	existing = frappe.db.exists("LMS Coupon", {"code": COUPON_CODE})
	return upsert(
		"LMS Coupon",
		existing,
		{
			"code": COUPON_CODE,
			"discount_type": "Percentage",
			"percentage_discount": 25,
			"expires_on": days(90),
			"usage_limit": 50,
			"enabled": 1,
		},
		{"applicable_items": [{"reference_doctype": "LMS Course", "reference_name": SAFETY}]},
	)


def _address(member: str):
	"""A billing address — `LMS Payment` requires one, and invoices print it."""
	full_name = frappe.db.get_value("User", member, "full_name") or member
	title = f"{full_name} (Demo)"
	existing = frappe.db.exists("Address", {"address_title": title})

	return upsert(
		"Address",
		existing,
		{
			"address_title": title,
			"address_type": "Billing",
			"address_line1": "Unit 14, Peenya Industrial Area",
			"city": "Bengaluru",
			"state": "Karnataka",
			"pincode": "560058",
			"country": "India",
			"email_id": member,
		},
	)


def _payments(source) -> list:
	"""Two settled payments against the paid course: one full price, one with the coupon."""
	plan = [
		(STUDENT, 4900, 0, None),
		("priya@learno.test", 4900, 1225, COUPON_CODE),
	]

	created = []
	for member, amount, discount, coupon_code in plan:
		address = _address(member)
		created.append(
			find_or_create(
				"LMS Payment",
				{
					"member": member,
					"payment_for_document_type": "LMS Course",
					"payment_for_document": SAFETY,
				},
				{
					"billing_name": frappe.db.get_value("User", member, "full_name"),
					"address": address.name,
					"amount": amount - discount,
					"original_amount": amount,
					"discount_amount": discount,
					"currency": "INR",
					"source": source.name,
					"payment_received": 1,
					"member_consent": 1,
					"coupon_code": coupon_code,
					"order_id": f"demo_order_{member.split('@')[0]}",
					"payment_id": f"demo_pay_{member.split('@')[0]}",
				},
			)
		)
	return created


def _badges() -> list:
	"""Two badges, awarded by hand.

	`event` is "Manual Assignment" rather than a rule, because a rule-driven badge
	re-evaluates on every document change on the site — which is exactly what you
	do not want a demo fixture doing in the background while somebody is clicking
	through a walkthrough.

	Manual badges still need a `condition`, and it has to be a JSON **filter**
	rather than a Python expression: `assign_badge` passes it straight to
	`frappe.get_all` as filters, while `validate_badge_criteria` runs the same
	string through `safe_eval`. An empty `{}` satisfies the first and fails the
	second, so each condition below is a real, non-empty filter that also
	describes what the badge actually means.
	"""
	definitions = [
		{
			"title": "First Circuit",
			"description": "Completed every lesson in Hydraulic Systems Fundamentals.",
			"reference_doctype": "LMS Enrollment",
			"condition": '{"progress": 100}',
			"holders": ["priya@learno.test", STUDENT],
		},
		{
			"title": "Cohort Contributor",
			"description": "Answered a classmate's question in a batch discussion.",
			"reference_doctype": "LMS Batch Enrollment",
			"condition": json.dumps({"batch": RUNNING}),
			"holders": ["priya@learno.test", "diego@learno.test", "fatima@learno.test"],
		},
	]

	created = []
	for spec in definitions:
		badge = upsert(
			"LMS Badge",
			spec["title"],
			{
				"title": spec["title"],
				"description": spec["description"],
				"image": "/assets/lms/images/lms-logo.png",
				"reference_doctype": spec["reference_doctype"],
				"user_field": "member",
				"event": "Manual Assignment",
				"condition": spec["condition"],
				"grant_only_once": 1,
				"enabled": 1,
			},
		)
		created.append(badge)

		for member in spec["holders"]:
			find_or_create(
				"LMS Badge Assignment",
				{"badge": badge.name, "member": member},
				{
					"issued_on": days(-20),
					"badge_image": badge.image,
					"badge_description": badge.description,
					"member_name": frappe.db.get_value("User", member, "full_name"),
				},
			)

	return created
