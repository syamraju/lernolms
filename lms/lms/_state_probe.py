import json

import frappe

out = {}
out["users"] = frappe.get_all(
	"User",
	filters={"name": ["not in", ("Administrator", "Guest")]},
	fields=["name", "full_name", "enabled"],
	limit=100,
)
roles = {}
for u in out["users"]:
	roles[u["name"]] = frappe.get_roles(u["name"])
out["roles"] = roles
for dt in [
	"LMS Course",
	"LMS Batch",
	"LMS Program",
	"LMS Quiz",
	"LMS Assignment",
	"LMS Enrollment",
	"LMS Certificate",
	"LMS Live Class",
	"LMS Student Event",
	"LMS Chat Channel",
	"Course Lesson",
	"Course Chapter",
	"LMS Category",
	"LMS Badge",
	"LMS Payment",
	"LMS Certificate Request",
	"LMS Programming Exercise",
	"LMS Assessment",
	"LMS Batch Timetable",
]:
	try:
		out[dt] = frappe.db.count(dt)
	except Exception as e:
		out[dt] = f"ERR {e}"
print(json.dumps(out, indent=1, default=str))
