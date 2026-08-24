"""Real, downloadable course handouts.

The Materials shelf lists whatever `upload` blocks a lesson contains, and it will
happily list a URL that points at nothing. That reads fine in a screenshot and
falls apart the moment somebody clicks download in front of an audience — which
is exactly the moment a demo is being judged.

So each handout is a genuine one-page PDF, written into the site's File store at
seed time. They are generated rather than committed: a handful of binary
fixtures in the repo would need updating by hand every time the wording changed,
and nothing here is worth that.

The PDFs are deliberately minimal — Helvetica, no images, no compression. A PDF
writer library would be a dependency added for the sake of a demo handout, and
the format's uncompressed subset is small enough to write directly.
"""

from __future__ import annotations

import frappe

PAGE_WIDTH = 595
PAGE_HEIGHT = 842


def seed_handouts() -> dict:
	"""Create every handout and return ``{key: file_url}`` for the catalogue."""
	return {key: _handout(key, spec) for key, spec in HANDOUTS.items()}


def _handout(key: str, spec: dict) -> str:
	"""One File document, reused if it is already there.

	Keyed on file name: frappe silently renames a colliding upload by appending a
	hash, so re-running without this check would leave a trail of
	``duty-cycle-worksheet-a1b2c3.pdf`` copies and the lesson would still point at
	the first one.
	"""
	existing = frappe.db.get_value("File", {"file_name": spec["file_name"]}, "file_url")
	if existing:
		return existing

	doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": spec["file_name"],
			"is_private": 0,
			"content": _pdf(spec["title"], spec["lines"]),
			"decode": False,
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)
	return doc.file_url


# --- the documents ----------------------------------------------------------

HANDOUTS = {
	"symbols": {
		"file_name": "ISO 1219 symbol reference.pdf",
		"title": "ISO 1219 Symbol Reference",
		"lines": [
			"The eight symbols that appear on almost every industrial circuit.",
			"",
			"Fixed displacement pump    Filled triangle pointing out of the circle.",
			"Variable displacement pump Same, with an arrow through the circle.",
			"Reservoir                  Open rectangle, lines entering from above.",
			"Relief valve               Square with a diagonal arrow and a spring.",
			"Directional valve          Two or three boxed positions side by side.",
			"Double-acting cylinder     Rectangle with a rod out of one end.",
			"Filter                     Diamond with a dashed line across it.",
			"Accumulator                Rounded vessel with a gas charge symbol.",
			"",
			"Line conventions",
			"  Solid   working line",
			"  Dashed  pilot line",
			"  Dotted  drain line",
			"",
			"Keep this next to the drawing until the symbols stop needing looking up.",
		],
	},
	"duty_cycle": {
		"file_name": "Duty cycle worksheet.pdf",
		"title": "Duty Cycle Worksheet",
		"lines": [
			"Work top to bottom. Do not start from the pump catalogue.",
			"",
			"1. Actuator bore diameter                  ______ mm",
			"2. Rod diameter                            ______ mm",
			"3. Required extend speed                   ______ mm/s",
			"4. Swept volume per stroke                 ______ L",
			"5. Required flow at peak speed             ______ L/min",
			"6. Assumed volumetric efficiency           ______ %",
			"7. Flow to specify (5 divided by 6)        ______ L/min",
			"8. Peak duration per cycle                 ______ s",
			"9. Cycle length                            ______ s",
			"10. Duty ratio (8 divided by 9)            ______ %",
			"",
			"If line 10 is below about 20%, size for average flow and cover the",
			"peak with an accumulator. Sizing for the peak means paying for flow",
			"you then destroy across the relief valve for the rest of the cycle.",
			"",
			"Bring this filled in to the pump sizing clinic.",
		],
	},
	"loto": {
		"file_name": "LOTO checklist.pdf",
		"title": "Lock-out / Tag-out Checklist",
		"lines": [
			"Six steps, in order, every time. The order is the whole point.",
			"",
			"1. Notify        Tell everyone affected before anything is touched.",
			"2. Shut down     Use the normal stopping procedure, not the isolator.",
			"3. Isolate       Every energy source. Electrical, hydraulic, pneumatic,",
			"                 gravity, and stored energy in accumulators and springs.",
			"4. Lock and tag  Your own lock. Your own name. One lock per person.",
			"5. Dissipate     Bleed pressure, block raised loads, discharge capacitors.",
			"6. Verify        Try to start it. Then test with an instrument, and test",
			"                 the instrument on a known live source afterwards.",
			"",
			"Removing somebody else's lock is a dismissal offence, not a shortcut.",
			"",
			"If any step cannot be completed, the job does not start.",
		],
	},
}


# --- the writer -------------------------------------------------------------


def _pdf(title: str, lines: list) -> bytes:
	"""A one-page, uncompressed PDF with a title and a block of monospaced text.

	Written by hand because the structure is fixed and tiny: five objects, one
	content stream, and an xref table whose entries are byte offsets into the
	file being built. The offsets are the only fiddly part, which is why the
	objects are assembled in a list and measured as they are appended rather than
	counted up front.
	"""
	content = _content_stream(title, lines)

	objects = [
		b"<< /Type /Catalog /Pages 2 0 R >>",
		b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
		(
			b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
			b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>"
			% (PAGE_WIDTH, PAGE_HEIGHT)
		),
		b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
		b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
		b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
	]

	out = bytearray(b"%PDF-1.4\n")
	offsets = []
	for number, body in enumerate(objects, start=1):
		offsets.append(len(out))
		out += b"%d 0 obj\n" % number
		out += body
		out += b"\nendobj\n"

	xref_at = len(out)
	out += b"xref\n0 %d\n" % (len(objects) + 1)
	out += b"0000000000 65535 f \n"
	for offset in offsets:
		out += b"%010d 00000 n \n" % offset

	out += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
	out += b"startxref\n%d\n%%%%EOF\n" % xref_at

	return bytes(out)


def _content_stream(title: str, lines: list) -> bytes:
	"""Page content: the title in bold, then the body in a monospaced face.

	Monospaced for the body because most of these handouts are tables and
	fill-in-the-blank lines, and proportional text turns both into a mess.
	"""
	parts = [
		b"BT",
		b"/F1 20 Tf",
		b"72 %d Td" % (PAGE_HEIGHT - 90),
		b"(%s) Tj" % _escape(title),
		b"ET",
		b"BT",
		b"/F2 10 Tf",
		b"13 TL",
		b"72 %d Td" % (PAGE_HEIGHT - 130),
	]
	for line in lines:
		parts.append(b"(%s) Tj T*" % _escape(line))
	parts.append(b"ET")

	return b"\n".join(parts)


def _escape(text: str) -> bytes:
	"""PDF string escaping, plus a fallback for anything outside Latin-1.

	The base-14 fonts are single-byte encoded, so an em dash or a curly quote
	written straight into the stream renders as mojibake rather than raising.
	Replacing them here keeps the handouts readable without pulling in a font
	subsetter for three characters.
	"""
	swaps = {"—": "-", "–": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "×": "x"}
	for bad, good in swaps.items():
		text = text.replace(bad, good)

	text = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
	return text.encode("latin-1", "replace")
