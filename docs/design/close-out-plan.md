# Learno — close-out plan, one contract per surface

**Compiled:** 2026-08-21 12:31 IST · branch `feat/student-calendar`
**Full version (formatted):** https://claude.ai/code/artifact/7c396a26-eabd-4d02-9a69-a0520df99b6a

Sessions run forever because nothing tells them they are finished. QA_ISSUES.md holds
42 findings with no owners, six feature workstreams share one working tree, and no
surface has a written definition of done. This file is that definition.

**A session works ONE surface. A session that cannot state its exit test has not started.**

---

## Shipped — closed, do not reopen without a new instruction

| Surface | Owner | Stop rule |
|---|---|---|
| Certification | certification session (PR #1) | Freeze semantics are settled. Do not revisit. |
| Privilege / data-leak ratchet | low-privilege-leaks + DocPerm | New permission work adds a case to the DocPerm snapshot test; it does not get a parallel scheme. |
| Chat, DM & calls | a0, reviewed by DM-permissions | No further review passes. Two already ran. |
| Programs | program-visibility (`523680b`) | Tab behaviour is pinned by test. |
| Course authoring & curriculum | Udemy-flow (PR #2) | Two surfaces became one — do not let it become three. One deletion owed: the standalone wizard route. |
| Batches & moderation | batch sessions | Verify by signing in as Moderator and Course Creator and opening a batch (QA-037). Then close. No refactor of the moderation model. |

## Closing today — one sitting each

**Calendar, events & 1:1 appointments** — owner: calendar-overlay session (`e54e2d5`)
- Done when: an existing event can be opened and edited (QA-021); delete and 1:1 cancel both confirm (QA-022, QA-026); timezone stated once on the calendar and once in the booking wizard (QA-025).
- Exit test: `learnoOverlay.test.ts` + one test per confirm dialog + a browser pass as `student@learno.test`.
- Stop rule: QA-021 is the only structural item. If it grows past one sitting, ship the other three and file it separately.

**Student portal** — owner: student-login-view session
- Done when: an enrolled learner is never told to "Enroll" (QA-032); chapter counts agree (QA-033); "1 Courses" pluralised (QA-028); Documentation points at Learno's docs (QA-030); Change password stays in-product (QA-031).
- Exit test: one vitest for the enrolment state machine in `StudentSession.vue`; the rest is one browser pass.
- Stop rule: QA-032 is the only one that blocks a learner. Do it first; the other four can wait.

**Statistics, counters & onboarding** — owner: UNASSIGNED
- Done when: completions stop counting a 31.1% enrolment as complete (QA-015); learner-facing enrolment counts are right (QA-018); a plain Course Creator no longer sees the site-wide dashboard (QA-035); the checklist reflects real content (QA-038); a dismissed onboarding panel stays dismissed (QA-039).
- Exit test: backend tests on the two count functions in `api.py` / `utils.py`.
- Stop rule: QA-039 first — it occludes the quiz editor's whole settings column, so it is a blocker wearing a cosmetic label. Do not redesign the panel; make dismissal persist.

**App shell, sidebar & login** — owner: UNASSIGNED
- Done when: a failed boot resource renders an error state, not a dead screen (QA-002, QA-007, QA-020); nav items are links (QA-008); login submit has an accessible name (QA-003); the empty "More" section and `/lms/settings` 404 are wired up or removed (QA-016, QA-017).
- Exit test: mount `AppSidebar` with a rejected boot resource and assert an error state renders.
- Stop rule: **QA-001 is not a product defect — do not fix it.** The vite dev server never renders the Jinja document, so `window.csrf_token` is undefined; the bench-served build injects it correctly. Document it in the dev README and close.

## Needs a decision — not a session's call

**Quiz & assessment integrity (QA-012, severity 8/10 — the worst in the sweep)**
- Reads as fixed: `process_results` carries a comment naming the exact hole, and subjective quizzes are marked by an evaluator (`89a2acd`).
- Done when: a test posts a student-supplied `marks` on a subjective answer and asserts the server ignores it. Until that exists the fix is a claim.
- ~20 lines, and the highest-value thing left on this list.

**Dev fixtures, demo data & the disposable site — DECIDED 2026-08-21**

The user's call: **the dev site is disposable and the seeder rebuilds it.** So
`bench purge-test-data` (`8880490`) is a feature, not an incident — the 11:56 run that
removed 81 accounts and 19 of 23 courses was the command doing its job.

- The two commands are one loop: purge empties, seeder refills. Document the loop in the dev README.
- Done when: `purge-test-data --yes` then the seeder, from a COLD start, produces a demo-able site you can sign into as all five `@learno.test` accounts. A seeder that only works on a dirty site is the failure mode to watch for.
- **Nobody hand-crafts fixtures again.** Missing test data is answered by re-seeding — never by a session recreating rows by hand, and never by blocking on what a purge removed.
- `_bench_scratch.py`, `_state_probe.py`, `_tmp_user_cleanup.py` get promoted into a tested module or deleted — never committed under a feature message.

---

## Why they never stopped

1. **An open pile anyone can pull from.** 42 findings, no owners → every session always has something legitimate to do next. *A finding belongs to exactly one surface; a session works one surface.*
2. **No definition of done.** "Fix the calendar" has no end; the three bullets above do.
3. **One working tree, eleven writers.** Private index, own paths only, and the old-value third argument on `git update-ref` so a race refuses instead of overwriting.
4. **The build is a deploy.** `yarn build` writes into `lms/public/frontend` with `emptyOutDir`. One nominated session builds, once, after the commits land.
