"""A full demo dataset for Learno — every role, every screen, populated.

``lms.demo.demo_data`` seeds one course so a brand-new site is not empty. This
package is the other job: making a dev site show what the product *does*, from
six different logins, with nothing looking like a placeholder.

Run it with:

    bench --site lms.localhost execute lms.demo.showcase.seed_showcase

It is idempotent — run it again after clicking through a demo and the site comes
back. It refuses to run without ``developer_mode``, because every account it
creates shares one published password.

The stages and the order they must run in are documented in :mod:`.runner`.
"""

from .runner import seed_showcase

__all__ = ["seed_showcase"]
