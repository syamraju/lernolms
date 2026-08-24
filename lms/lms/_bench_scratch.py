import json

import frappe

print("JSONSTART")
print(
	json.dumps(
		frappe.get_all(
			"File", filters={"file_name": ["like", "%.pdf"]}, fields=["file_name", "file_url", "file_size"]
		),
		indent=1,
		default=str,
	)
)
