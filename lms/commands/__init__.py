# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""Bench commands for the LMS app: `bench --site <site> <command>`.

Discovered by bench through `get_app_commands`, which imports `lms.commands` and
reads the `commands` list at the bottom. A command missing from that list is
invisible however well it is written.
"""

import click
import frappe
from frappe.commands import pass_context

from lms.lms.dev_cleanup import DEFAULT_MIN_AGE_MINUTES, purge


def _render(site: str, summary: dict, dry_run: bool) -> None:
	users = summary["users"]
	skipped = summary["skipped_recent"]
	orphans = summary["orphaned"]

	click.echo(f"\n{site}: {'would delete' if dry_run else 'deleted'} {len(users)} test users")
	for user in users:
		click.echo(f"    {user}")

	if orphans:
		click.echo(f"\n  ...and {len(orphans)} course(s)/batch(es) left with no staff:")
		for doctype, name in orphans:
			click.echo(f"    {doctype}: {name}")

	if skipped:
		click.echo(
			f"\n  skipped {len(skipped)} account(s) created in the last few minutes — "
			"a suite may still be using them:"
		)
		for user in skipped:
			click.echo(f"    {user}")

	deleted = summary["deleted"]
	if deleted:
		click.echo("\n  documents removed:")
		for doctype in sorted(key for key in deleted if key != "failed"):
			click.echo(f"    {deleted[doctype]:5d}  {doctype}")
	for failure in deleted.get("failed", []):
		click.secho(f"    FAILED  {failure}", fg="red")

	if dry_run:
		click.echo("\nDry run. Pass --yes to actually delete.\n")
	else:
		click.echo("")


@click.command("purge-test-data")
@click.option("--yes", is_flag=True, default=False, help="Actually delete. Without it, dry run.")
@click.option(
	"--min-age-minutes",
	default=DEFAULT_MIN_AGE_MINUTES,
	show_default=True,
	help="Leave accounts younger than this alone; a suite may still be using them.",
)
@pass_context
def purge_test_data(context, yes: bool, min_age_minutes: int):
	"""Delete the throwaway users and content that test runs leave on a dev site.

	Refuses to run without developer_mode. Dry run unless --yes is passed, since
	the interesting failure mode is deleting an account somebody actually wanted.
	"""
	for site in context.sites:
		frappe.init(site=site)
		frappe.connect()
		try:
			summary = purge(dry_run=not yes, min_age_minutes=min_age_minutes, commit=yes)
			_render(site, summary, dry_run=not yes)
		finally:
			frappe.destroy()


commands = [purge_test_data]
