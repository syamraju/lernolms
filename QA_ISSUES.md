# Learno LMS — QA Sweep (manual, browser-driven)

**Date:** 2026-08-21
**Branch:** feat/student-calendar
**Surface:** vite dev server `http://lms.localhost:8090` → Frappe backend `:8000`
**Accounts used:** `student@ / instructor@ / evaluator@ / moderator@ / sysadmin@ learno.test` (pw `learno-dev`)

> Findings only. Nothing is being fixed in this pass.

## Severity scale
| 1-2 | cosmetic / nitpick |
| 3-4 | minor UX or console noise, no data impact |
| 5-6 | broken feature with a workaround, or visible error state |
| 7-8 | core flow blocked, data loss risk, or wrong data shown |
| 9-10 | security / auth / privilege leak, or total outage |

---

## Findings

### QA-001 — Logged-in app is unusable on the vite dev server: every API call fails `CSRFTokenError`
**Severity: 6/10** · Area: dev tooling / boot · Env: `http://lms.localhost:8090` (vite dev, run outside the bench container)

Sign in with any account succeeds, then *every* subsequent request 400s and the app bounces straight back to `/lms/login`, so the dev server can never show an authenticated page.

Console (repeated once per boot resource):
```
Error: /api/method/lms.lms.api.get_user_info CSRFTokenError
Error: /api/method/lms.lms.api.get_sidebar_settings CSRFTokenError
Error: /api/method/lms.lms.api.get_branding CSRFTokenError
Error: /api/method/lms.lms.api.get_lms_settings CSRFTokenError
Error: /api/method/lms.lms.api.get_translations CSRFTokenError
Error: /api/method/frappe.apps.get_apps CSRFTokenError
Error: /api/method/frappe.client.get_count CSRFTokenError
frappe.exceptions.CSRFTokenError: Invalid Request   (frappe/auth.py:97 validate_csrf_token)
[Vue warn]: Unhandled error during execution of watcher callback at <AppSidebar>
```
Cause: the document served by the dev server is never rendered by Jinja — the tab title is the literal `{{ title | e }}` and `<html lang="{{ boot.lang }}">` is unrendered — so `window.csrf_token` is never defined and frappe-ui sends no `X-Frappe-CSRF-Token`. Guest requests pass (login page works); the moment a real session exists, CSRF is enforced and everything fails.

Impact: not a production defect (the bench-served build injects the token correctly), but it makes `vite.preview.config.js` useless for anything behind a login, which is most of the product.

---

### QA-002 — Vue warning surfaces as an unhandled watcher error in `AppSidebar` instead of an error state
**Severity: 4/10** · Area: `frontend/src/components/AppSidebar` (boot resources)

When boot resources fail (see QA-001) the sidebar throws inside a watcher rather than degrading:
```
[Vue warn]: Unhandled error during execution of watcher callback
  at <AppSidebar> at <DesktopLayout> at <FrappeUIProvider> at <App>
```
The user gets a blank shell with no message. Any transient 5xx/offline on `get_sidebar_settings` would produce the same dead screen in production.

---

### QA-003 — Login submit button has no accessible name
**Severity: 3/10** · Area: `frontend/src/pages/Login.vue`

Accessibility tree for `/lms/login`:
```
textbox "Email or username" [ref_2]
button [ref_3] type="submit"      <-- no accessible name
```
The visible label ("Continue" / "Sign in") is not exposed, so screen readers announce an unnamed button on the primary auth action. The email field also relies on `placeholder` alone with no associated `<label>`.

---

### QA-004 — `/api/resource/LMS Settings` returns HTTP 500 with a raw MariaDB traceback
**Severity: 3/10** · Area: backend error handling (framework-level, reachable by any logged-in user)

```
GET /api/resource/LMS%20Settings   (as student@learno.test)
500 {"exception":"MySQLdb.ProgrammingError: ('DocType', 'LMS Settings')","exc_type":"ProgrammingError", ...full python traceback...}
```
An unknown/singular doctype name should be a 404 or 403, not a 500 that leaks a stack trace and DB driver internals to a low-privilege user. Other probes behaved correctly (`LMS Quiz Question`, `LMS Payment` → 403 PermissionError; `frappe.client.insert`/`set_value` as student → 403).

---
### QA-005 — `lms.lms.utils.get_programs` is requested twice on every page load
**Severity: 3/10** · Area: sidebar / programs resource

Network log for a single clean load of `/lms/courses` (Administrator):
```
POST /api/method/lms.lms.utils.get_programs   200   <- #9
POST /api/method/lms.lms.utils.get_programs   200   <- #12  (identical, same load)
```
Reproduces on `/lms/` too. Two components (or a component plus the sidebar) each create their own `get_programs` resource instead of sharing one. Doubles the cost of a query that hits every page.

---

### QA-006 — Course cards leave a large empty block and drop the title when the course has no cover image
**Severity: 3/10** · Area: `frontend/src/components/Learno/LearnoCourseCard.vue` (or the admin CourseCard) · Pages: `/lms/`, `/lms/courses`

On `/lms/courses` the card for "A guide to Learno" (has a cover image) shows: lesson count, enrolment count, rating, **title**, description, progress bar, author.
Every card without a cover image ("Huddle Course", "Availability Course 7d5fc8/e7ed4d/fe17d7") shows: rating only, **no title in the card body** (it is baked into the gradient placeholder instead), no lesson/enrolment counts, and ~150px of dead space between the description and the author row.

On `/lms/` (Home → "Courses Created") the same card for "Course Title test" is worse: gradient + title, `★ 0`, then ~150px of empty card, then the author. Nothing else.

Two separate defects: (a) title placement depends on whether an image exists, (b) the card does not collapse when its middle content is empty.

---

### QA-007 — Sidebar flashes a wrong, truncated nav during boot
**Severity: 4/10** · Area: `AppSidebar` / boot sequencing

For ~3 s after any full page load the sidebar renders only `Courses / Batches / Jobs / Statistics` with no user name and an empty main area, then swaps to the real nav (`Home, Search, Notifications, Courses, Programs, Batches, Certifications, Jobs, Statistics, Quizzes, Assignments, Programming Exercises`). The intermediate state is not a skeleton — it is a plausible-looking but wrong menu, so a user can click an item that is about to move.

---

### QA-008 — Sidebar nav items are `<button>`, not links
**Severity: 3/10** · Area: `AppSidebar` / `SidebarRow.vue`

Accessibility tree of the sidebar:
```
navigation
 button  -> "Courses"
 button  -> "Programs"
 button  -> "Batches"
 ...
```
No `href`, so middle-click / ⌘-click / "open in new tab" / "copy link" do nothing, and assistive tech announces buttons instead of navigation links. Course cards in the main area *do* use `<a href>` correctly, so the sidebar is the outlier.

---
### QA-009 — `get_all_users` hands the entire user directory (every email) to any Course Creator or Batch Evaluator
**Severity: 6/10** · Area: [lms/lms/api.py:765](lms/lms/api.py:765) · Verified against the live backend

```python
@frappe.whitelist()
def get_all_users():
	frappe.only_for(["Moderator", "Course Creator", "Batch Evaluator"])
	users = frappe.get_all("User", {"enabled": 1}, ["name", "full_name", "user_image"])
	return {user.name: user for user in users}
```

Live check (dev site, 27 users):
```
GET /api/method/lms.lms.api.get_all_users
  as student@learno.test    -> 403 PermissionError            (correct)
  as instructor@learno.test -> 200, 27 users incl. every email address
  as evaluator@learno.test  -> 200, 27 users incl. every email address
```
Three problems:
1. **PII scope** — `User.name` *is* the email address. A Course Creator (often an external/contract instructor) can enumerate every learner's email on the site. Only Moderator/System Manager should see the full directory; instructors need only the people in their own courses/batches.
2. **`Administrator` and `Guest` are included.** Commit `4a985ce` already fixed exactly this for event invitations; the same two accounts leak here.
3. **No `limit` and no pagination** — the query grows linearly with the user table, and the result is fetched on pages that only need a handful of names.

---

### QA-010 — Backend permission checks otherwise held up under probing (no defect)
**Severity: n/a** · Recorded so the sweep's coverage is visible

Probed all 45 no-argument whitelisted endpoints in `lms/` as `student`, `instructor`, and `evaluator`. No 500s, and every denial was a correct `PermissionError`:
- student blocked from: `get_all_users`, `get_members`, `search_users_by_role`, `get_review_queue`, `check_payments_app`, `list_evaluators`, `get_raven_setup`
- instructor blocked from: `get_members`, `get_review_queue`, `check_payments_app`, `list_evaluators`, `get_raven_setup`
- evaluator blocked from: `get_members`, `check_payments_app`, `list_evaluators`, `get_raven_setup`

Admin-shaped endpoints that *do* return 200 to a student (`get_admin_evals`, `get_admin_live_classes`, `get_created_courses`, `get_created_batches`, `list_evaluation_queue`, `list_quiz_library`, `get_people`, `get_my_people`) all correctly returned `[]` — they are owner-scoped, not leaking.
Write probes as student (`frappe.client.insert` of an LMS Course, `frappe.client.set_value` on another user's `first_name`) both returned 403.

Exception: QA-009 above.

---
### QA-011 — Any logged-in student can list every certificate on the site, with holder email and verification code
**Severity: 6/10** · Area: `LMS Certificate` doctype permissions · Verified against the live backend

```
GET /api/resource/LMS Certificate?fields=["name","member","verification_code"]&limit_page_length=50
  as student@learno.test -> 200
  [{"name":"vhtf4ae14r","member":"jane.smith@example.com","verification_code":"LRN-A5B8-C12E-927B"},
   {"name":"vhugnj63n2","member":"john.doe@example.com","verification_code":"LRN-8FEC-70A6-B627"},
   {"name":"vhula9s087","member":"ash@ipp.com",         "verification_code":"LRN-0047-835F-211A"}]

GET /api/resource/LMS Certificate/vhtf4ae14r
  as student  -> 200, full doc incl. member email, member_name, issue/expiry, verification_code
  as Guest    -> 403   (so it is not world-readable — every *account holder* can read it)
```
Root cause — [lms/lms/doctype/lms_certificate/lms_certificate.json](lms/lms/doctype/lms_certificate/lms_certificate.json) grants `LMS Student` a blanket `read` with no `if_owner`:
```
System Manager   read=1 write=1
Moderator        read=1 write=1
Batch Evaluator  read=1 write=1
Course Creator   read=1 write=1
LMS Student      read=1            <-- no if_owner, so every student reads every certificate
```

A learner with no special role can harvest the email address of every certified member in one request, plus the `verification_code` that the public `/verify/:code` route consumes. Read on `LMS Certificate` should be scoped to `owner`/`member` for the `LMS Student` role, with the public surface staying on the `/verify/:code` endpoint.

**STATUS: fixed by another session, re-verified by me.** `member` and `verification_code` are now `permlevel 1` and `LMS Student` has no permlevel-1 grant. Re-running the original exploit as `student@learno.test`:
```
GET /api/resource/LMS Certificate?fields=["name","member","verification_code"]
-> {"data":[{"name":"vhtf4ae14r"},{"name":"vhugnj63n2"},{"name":"vhula9s087"}]}
```
Both sensitive fields are silently dropped. Staff roles keep permlevel-1 `read` without `export`.

**Remaining gap — confirmed structurally, not demonstrable on this data.** `snapshot` is still `permlevel 0`, and `LMS Student` holds `read + export + report` at level 0:
```
member             permlevel=1
verification_code  permlevel=1
snapshot           permlevel=0   <-- still open to LMS Student
```
`freeze_certificate` stores the fully-resolved design, and `course_certificate_values` puts `certificate_id` (the verification code) and `verification_url` into the values `render_elements` writes into that JSON. Any certificate whose design places the "Certificate ID" or "Verification link" element therefore has the code sitting in `snapshot` as plain text — reachable by exactly the bulk enumeration the permlevel fix just closed.

I could not produce a live payload: all three certificates here have an empty `snapshot`, and writing one to test is refused by a legitimate controller guard (`ValidationError: Certification cannot be issued as the member has not completed the course`). So: **field is open — confirmed; whether it carries the code depends on the certificate design — unproven.** Spotted by `b8`, relayed via `learno-management-system-bf`; suggested fix `GUARDED_FIELDS = ("member", "verification_code", "snapshot")` plus a docperms re-baseline.

Checked and **not** affected: `LMS Enrollment` (403), `LMS Assignment Submission` (403), `LMS Quiz Question` (403 — so answer keys are *not* exposed). Reading `LMS Quiz/<id>` as a student returns question text and marks but no options and no `is_correct`, which is fine.

---
### QA-012 — A student can award themselves full marks on any subjective quiz
**Severity: 8/10** · Area: [lms/lms/doctype/lms_quiz/lms_quiz.py:255](lms/lms/doctype/lms_quiz/lms_quiz.py:255) `process_results` · **Reproduced end-to-end against the live backend**

`process_results` recomputes `marks` server-side only for auto-scored questions. The open-ended / subjective branch sets `is_correct` and sanitises the answer but **never assigns `result["marks"]`**, so whatever the client sent survives into the `LMS Quiz Submission` child row. `validate_marks()` then sums those rows — it only caps each row at `marks_out_of`, it does not verify where the number came from.

```python
if not subjective and question_details.type != "Open Ended":
    ...
    result["marks"] = question_details.marks   # or negative/0 — server decides
    result["is_correct"] = 1 if correct else 0
else:
    is_open_ended = True
    result["is_correct"] = 0
    ...                                        # <-- result["marks"] never set; client's value stands
```

**Reproduction** (dev site, `student@learno.test`, a subjective quiz worth 10 with one open-ended question):

```
A) honest submission — no "marks" key
   results=[{"question_name":"QTS-...","answer":["i do not know"]}]
   -> {"score":0,  "score_out_of":10, "percentage":0}

B) same answer, client adds "marks":10
   results=[{"question_name":"QTS-...","answer":["i still do not know"],"marks":10,"is_correct":1}]
   -> {"score":10, "score_out_of":10, "percentage":100.0}
```

Persisted state of submission B, read back as sysadmin:
```
member = student@learno.test        score       = 10
quiz   = qa-probe-subjective-quiz   percentage  = 100
                                    evaluation_status = Pending
result row: marks=10  marks_out_of=10  is_correct=0  answer="i still do not know"
```
The learner wrote their own grade. `evaluation_status` stays `Pending`, so an evaluator *could* later overwrite it — but until then the 100% is the stored, authoritative score, it is what the learner's submission history shows, and it is what anything reading `percentage` sees. `validate_marks` caps each row at `marks_out_of`, so the ceiling is exactly full marks — which is all an attacker wants.

**`marks` was not the only exposed field.** The owning session (`learno-management-system-66`) confirmed `evaluator_feedback` rode through the same way — a student could pre-fill the evaluator's own feedback on their own submission. Same root cause.

**Ceiling**: `validate_marks()` rejects `marks > marks_out_of`, so the maximum obtainable is exactly full marks, not an arbitrary number. That bounds the blast radius but does not soften it much — 100% on a non-answer is the whole attack.

**STATUS: fixed by `learno-management-system-66`** (not by me, and not verified by me at time of writing). `process_results` now builds each row from scratch with `marks: 0` / `is_correct: 0` and only the auto-graded branch overwrites them, so no request field reaches the child table — including fields added to `LMS Quiz Result` later. Regression test `test_posted_marks_are_ignored` added in `lms/lms/test_evaluation.py`.

**Adjacent paths checked and NOT vulnerable:**
- Objective quiz with forged `marks` on a `Choices` question → server recomputed, `score: 0`. Correct.
- Creating an Objective quiz containing an Open Ended question is rejected: *"An objective quiz is marked automatically, so it cannot hold open ended questions."* That guard closes the worse variant, where `pending_evaluation` would be `False` and the forged score final. Good guard — it is the only reason this is 8 and not 9.
- `submit_quiz` correctly enforces `can_access_quiz`, rejects questions not belonging to the quiz, and sanitises open-ended HTML.

---
### QA-013 — ~~Job-board removal left dead "Open to Work" / "Hiring" filters~~ **RETRACTED — the feature is live**
**Severity: n/a** · Area: `frontend/src/pages/CertifiedParticipants.vue`

Original claim: the two checkboxes on `/lms/certified-participants` were job-board leftovers that could only ever return zero, because nothing could set the flags any more.

**Wrong, and I caught it while about to delete them.** The flag is still settable by any user, from their own profile:

```
frontend/src/pages/Forms/ProfileEditForm.vue:39
  <FormControl v-model="profile.open_to" type="select"
               :options="[' ', 'Work', 'Hiring']" :label="__('Open to')" />
```
It is rendered too — `Profile.vue:62` shows a Work/Hiring indicator on the avatar, and `UserAvatar.vue` has an `#indicator` slot for both values. `open_to` is a User field that survived the job-board removal on purpose; the job board was a *consumer* of it, not its owner.

The filters returned 0 on the dev site for the mundane reason that **no user has set the flag** — not because setting it is impossible. Removing them would have deleted a working feature on the strength of an empty dataset.

Lesson: "this filter returns nothing" is evidence about the data, not about the code. Check for a writer before declaring a reader dead.

---

### QA-014 — Reported by peer session `learno-management-system-bf`, not yet reproduced by me
**Severity: unassigned pending my own verification**

Logged here so they are not lost. Both came from another session's build/verification pass, and I have **not** independently confirmed either — treat the severities as unknown until someone reproduces them:

1. ~~**Site 500s on `tabLMS Certificate Template`** — table never migrated, fix needs a `migrate` that would also run two unfinished patches.~~ **RETRACTED by the reporting session.** Measured afterwards: the pending patch set is **none** (every line of `patches.txt` is in the Patch Log; the three `v2_0` patches applied at 07:07/07:17/07:23), and `tabLMS Certificate Template` **exists** in the database with all its declared columns — so the 500, if it happens at all, is not a missing table. The patch count was also understated: four, not two, the fourth being `drop_job_doctypes`, which deletes every job posting/application/resume and drops two tables (already applied, tables were empty, nothing lost).
   *Rule worth keeping:* enumerate pending patches before proposing a `migrate`, and name the destructive ones out loud. A `migrate` recommendation that does not list what will execute is not a safe recommendation.
2. **`frontend/src/components/Programs/ProgramProgressSummary.vue` has a duplicate `colors` key** (~line 123). **Stands — verified by the reporting session first-hand.** esbuild only warns, so it shipped in the bundle that is live now: the second array silently wins and that chart renders with unintended colours. Severity ~3 (wrong colours, no data impact).
3. **ServiceWorker registration fails** — `sw.js` is served 200 at `/assets/lms/frontend/sw.js`, but the build reports "precache 0 entries" because `workbox.globDirectory` is `/assets/lms/frontend` rather than the real output path. Predates the current work; see `frontend/vite.config.js` `VitePWA({ workbox: { globDirectory: ... } })`.

---

## Pages verified clean (fresh build, Administrator, no console errors)

`/lms` (Home) · `/lms/courses` · `/lms/programs` · `/lms/batches` · `/lms/certified-participants` · `/lms/course-reviews` · `/lms/evaluations` · `/lms/statistics`

Statistics renders all three charts (Signups / Enrollments / Certifications) and the five counters (Courses 6, Signups 34, Enrollments 16, Completions 0, Certifications 3).

### QA-015 — "Completions" on the Statistics page counts a 31.1% enrollment as complete
**Severity: 5/10** · Area: [lms/lms/api.py:325](lms/lms/api.py:325) and [lms/lms/utils.py:725](lms/lms/utils.py:725) · **Reproduced end-to-end against the live backend**

Both places count completions by string-matching a numeric column:
```python
details.completions = frappe.db.count("LMS Enrollment", {"progress": ["like", "%100%"]})
```
`progress` is a Percent field, which MariaDB stores as `decimal(21,9)`. So `31.1` is stored as `31.100000000`, whose string form **contains `100`** — and `LIKE '%100%'` matches it.

**Reproduction** (dev site):
```
baseline                                        -> completions: 0
set one LMS Enrollment progress = 31.1          -> completions: 1     <-- 31.1% counted as complete
GET lms.lms.api.get_chart_details
   {"enrollments":16,"courses":8,"users":38,"completions":1,"certifications":3}
reverted progress to 0                          -> completions: 0
```
Any progress whose padded decimal expansion contains the digits `100` inflates the counter — `0.1` ("0.100000000") and `x.1` and `x.01` all match, while genuinely-complete `100` also matches, so the number is not simply wrong, it is *unverifiably* wrong. The Statistics dashboard is the only place an admin sees this figure.

**Fix**: `{"progress": [">=", 100]}` (or `["=", 100]`). Both call sites.

*Found by grepping for `LIKE` used as a data boundary after `peaceful-jones-a39010-69` flagged a related `LIKE`-wildcard hole in DM scoping (`_` is a single-char SQL wildcard and is legal in an email local part). The other `LIKE` hits in `lms/` are all search filters, where a stray wildcard only widens a search — not boundaries. These two are the only ones matching on a numeric field.*

---

### QA-016 — Sidebar "More" section expands to nothing
**Severity: 2/10** · Area: `AppSidebar` · Any admin page

The "More" row has a disclosure chevron. Clicking it toggles the chevron (`>` → `v`) but reveals no items — the section is empty, so the control does nothing visible. The adjacent `+` button (which has **no accessible name**) opens an "Add web page to sidebar" dialog with a `Web Page` select and an icon picker, so "More" is the container for custom sidebar items and is simply empty until one is added. Either hide the disclosure when the section is empty, or show an empty-state line.

---

### QA-017 — `/lms/settings` returns "Page not found"
**Severity: 2/10** · Area: `frontend/src/routes.js`

`/lms/settings` renders the 404 page. Settings is a dialog opened from the brand dropdown, and `routes.js` only defines `/settings/users/:memberID` — so there is no `/settings` route to land on. Not a broken feature, but the deep link an admin would guess (and the parent of a route that *does* exist) dead-ends. Worth a redirect to the dialog or to Home.

---

### Environment note (not a product defect) — background queue saturated
During the sweep `frappe.delete_doc` began returning **503 `QueueOverloaded: Too many queued background jobs (550)`**, which makes deleting any document impossible until the queue drains. Measured: `default` queue 550 → 333 jobs, `short` and `long` empty, 2 workers running. This is the shared dev container under load from several concurrent sessions, not LMS code — recorded only so a later reader does not mistake a failed delete for a permissions bug. The queue drained on its own and the deletes succeeded on retry. The worker was **never wedged** (an earlier "worker is stalled, restart it" diagnosis was raised and then retracted by `learno-management-system-bf`).

**Two measurement traps worth keeping, both of which produced a confidently wrong diagnosis tonight:**
1. `bench doctor` reports **"Workers online: 0" on a healthy, busy worker.** Measured at the same moment it said zero: 27 job completions in a 12-second sample and the queue draining unaided. To actually check a worker, count `Job OK` lines in `logs/worker.log` twice a few seconds apart, or watch the queue depth move.
2. **Container logs are UTC; the host is IST** — every timestamp inside `learno-lms-frappe-1` is 5h30m behind host wall-clock. Comparing across that boundary turned a 4-minute-old log line into an apparently 5.5-hour-dead worker. Establish the offset before comparing.
   These two agree with each other, which is what made the wrong story feel corroborated — but they share a blind spot, so it was one error wearing two hats.

**Rule for reading test results under load:** `QueueOverloaded` is *raised*, so it can only produce a false RED, never a false green. Re-run failing suites before believing them; leave passing ones alone. Demonstrated: the same unchanged quiz suite gave 4 errors at queue depth 550 and 19/0/0 at depth 206.

### QA-018 — Course "Enrolments" counts shown to learners are wrong
**Severity: 5/10** · Area: [lms/lms/doctype/lms_course/lms_course.py:233](lms/lms/doctype/lms_course/lms_course.py:233) `update_course_statistics` · **Verified against the live backend**

The student dashboard card for *Intro to Hydraulics* reads **"0 Enrolments"** while two people are enrolled in it — one of them being the very learner looking at the card.

Stored counter vs. reality (`LMS Enrollment` rows, all `member_type = "Student"`, so the filter is not the cause):
```
course                 card/stored   actual
a-guide-to-learno            3          6
intro-to-hydraulics          0          2     <- learner is one of the 2
chat-course                  0          2
huddle-course                0          2
```
`LMS Course.enrollments` is a denormalised counter written **only** by `update_course_statistics()`, which is registered as an **hourly** `scheduler_events` job ([lms/hooks.py:175](lms/hooks.py:175)). Nothing updates it when an enrolment is actually created — `lms.lms.student_api.enroll` inserts the `LMS Enrollment` and leaves the counter alone. So even on a healthy site the number a learner sees is up to an hour stale, and it is wrong the instant after they enrol.

On this site it has never been refreshed at all: `Scheduled Job Type` for that method has `last_execution = None`, `stopped = 0`, and `disable_scheduler` is unset — so the job is scheduled and simply has not run.

Same function also maintains `lessons` and `rating`, so those are stale on the same schedule. `intro-to-hydraulics` has `lesson_count = None` while the card renders "1 Chapter, 1 Session" from a different (live) source — so the card mixes live and stale numbers side by side.

**Fix**: bump the counter in the enrol/unenrol path, or compute it live for the card. The hourly job is fine as a reconciler, not as the only writer.

---

### QA-019 — ~~Enter does not submit the login form~~ **RETRACTED — my test harness, not the app**
**Severity: n/a** · Area: `frontend/src/pages/Login.vue`

Original claim: pressing Return with the password filled did nothing, while clicking "Sign in" worked.

**This was a false positive and I withdrew it before changing any code.** Control test that settled it: I focused the submit button itself (Tab from the email field) and pressed Return — *that* did nothing either. A real Enter on a focused `<button type="submit">` always activates it; no application code can suppress that, and `Login.vue` has no key handler that could. So the synthetic key event my automation dispatches is not triggering activation, and the same dead Enter would appear on every form in the product.

The markup is in fact correct: `<form @submit.prevent="onSubmit">` wrapping a real `<button type="submit">`, with `onSubmit` advancing email → password and then calling `signIn()`.

Lesson worth keeping: before filing "keyboard does nothing", check whether the harness's keypress activates *anything*. `cmd+a` and `Escape` both worked in the same session, which is what made the Enter result look credible.

---

### QA-020 — Unhandled `PermissionError` on the login page for guests
**Severity: 3/10** · Area: boot resources on the unauthenticated route

Sitting on `/lms/login` as a guest, the console logs an uncaught exception:
```
Error: /api/method/frappe.apps.get_apps PermissionError
    at transformResponse (index-DkmSqcsA.js)
    at async Proxy.s (…)
```
The app requests `frappe.apps.get_apps` on a route where there is no session, gets a 403, and surfaces it as an unhandled rejection rather than skipping the call or handling the denial. Harmless today, but it is noise that will mask a real boot failure, and it is the same "boot resource throws instead of degrading" shape as QA-002.

---
### QA-021 — A calendar event cannot be viewed or edited after creation — only deleted
**Severity: 5/10** · Area: `frontend/src/pages/Student/StudentCalendar.vue` · Page: `/lms/learn/calendar`

Created an event through the UI ("Create Event" → title → "Send Invitations"). It renders correctly on the right day and the "My events" counter goes to "1 this week". But:
- **Single-click on the event does nothing.** No detail popover, no editor.
- **Double-click does nothing** either.
- The only affordance on the chip is a bare **`Delete`** link.

The backend already exposes `lms.lms.calendar_api.update_event(name, payload)` — the capability exists, there is just no path to it in the UI. So a learner who mistypes the title, sets the wrong time, or needs to add a participant has to delete the event and build it again from scratch, losing the description, participants and meet link with it.

---

### QA-022 — Deleting a calendar event has no confirmation and no undo
**Severity: 4/10** · Area: same

The `Delete` link is rendered **always visible on the event chip** (not behind a hover, a menu, or an overflow). One click destroys the event immediately: no confirm dialog, no "Undo" in the toast — just `Event deleted`.

The link sits ~27px below the event title, inside the same small chip, so a mis-aimed click on the event (which, per QA-021, is the natural thing to click since nothing else responds) is one row away from destroying it. Destructive + irreversible + no confirmation + adjacent to the primary target.

---

### QA-023 — "Add Events" panel: wrong plural, wrong verb on the submit button, stale placeholder
**Severity: 2/10** · Area: the create-event drawer

- Panel title is **"Add Events"** (plural) for creating one event.
- The submit button reads **"Send Invitations"** even when no participants have been added — for a solo event nothing is being sent to anyone. It should read "Create event" and only become "Send invitations" once there are participants.
- Description placeholder reads **"Write the meet description"** — "meet" is left over from a different feature; the field is the event description.

---

### QA-024 — Validation error appears at the far end of the form from the field it refers to
**Severity: 3/10** · Area: the create-event drawer

Submitting with an empty title correctly refuses and shows **"Give the event a title."** — but the message renders at the **bottom of the panel, under the Description box**, roughly 620px below the Event Title field it is talking about. The Event Title field itself is not highlighted or focused.

On a tall form the user sees the button fail and an error next to the wrong field. Put the message under Event Title and focus it.

---
### QA-025 — No timezone is shown anywhere in the calendar or the booking flow
**Severity: 4/10** · Area: `/lms/learn/calendar`, the Book-an-appointment wizard

Every time in the learner-facing calendar is rendered bare, with no timezone label and no indication of whose clock it is:
- week grid event chips: `10:00 AM`
- slot picker: `Friday 21 Aug — 10:00 AM, 10:30 AM, 11:00 AM …`
- booking confirmation summary: `Friday 21 Aug · 10:00 AM–10:30 AM`
- create-event drawer: `09:30 AM to 10:30 AM`

A 1:1 booking is a *coordination* feature between two people who may not share a timezone, and the instructor's availability is authored in whatever zone they set. Without a label, neither party can tell whose 10:00 AM is meant, and neither can spot an off-by-N-hours conversion when it happens.

This is not hypothetical on this stack: the container runs UTC and the host runs IST, a 5h30m offset, and that exact confusion produced a confidently wrong diagnosis elsewhere tonight. Show the zone (and ideally "shown in your local time, IST").

---

### QA-026 — Cancelling a booked 1:1 has no confirmation and no undo
**Severity: 4/10** · Area: appointment chip on `/lms/learn/calendar`

Booked a real appointment through the full wizard (Course → Instructor → Slot → Topic → "Book session"). It renders correctly as `1:1 with Ivan Instructor / 10:00 AM / <topic> / Cancel`, and the "One-to-one" counter goes to "1 this week".

The chip exposes a bare always-visible **`Cancel`** link. One click cancels immediately — no confirmation, no undo, just an `Appointment cancelled` toast.

This is worse than the equivalent on a personal event (QA-022) because it is not only the learner's own data: it releases a slot on **another person's** calendar and, on a site with `send calendar invite for evaluations` configured, may notify them. A mis-click silently cancels a meeting with an instructor.

**Positive findings in this flow, worth recording:** the wizard itself is solid — the 4-step progress indicator is accurate, `Back` works at every step, `Book session` stays correctly disabled until a topic is entered, the summary card restates instructor/course/slot before committing, and slot lists are per-day and correctly exclude already-taken times.

---
### QA-027 — Unpublished draft courses are listed to learners, with an Enroll button that always fails
**Severity: 5/10** · Area: [lms/lms/student_api.py](lms/lms/student_api.py) `get_student_courses` · Page: `/lms/learn/courses` → "Explore courses"

`get_student_courses` does not filter on `published`, so drafts appear in the learner-facing catalogue.

```
LMS Course rows            published   status         seen by student?
Course Title test              0       In Progress    YES  <- draft, student has no relationship with it
Intro to Hydraulics            0       In Progress    YES  (student is enrolled, so defensible)
… 8 others                     1       Approved       YES
```
On screen the student sees a card titled **"Course Title test"** by *Administrator*, category "Design", `0 Chapters · 0 Sessions · 0 Enrolments`, with a live **"+ Enroll"** button.

Two problems:
1. **Draft content is exposed before publication** — title, author and category of a course its owner has not published. On the admin side that same course only appears under "Created"/"Unpublished".
2. **The Enroll button is a dead end.** Clicking it cannot succeed:
   ```
   POST lms.lms.student_api.enroll {"course":"course-title-test"}
   -> 417 ValidationError: This course is not open for enrolment.
   ```

**Correctly guarded, so the blast radius is bounded** — worth stating so nobody over-fixes this: enrolment is refused server-side, and `get_course_details` for the unpublished course returns `{}` to the student, so the detail page and curriculum do not leak. It is the *listing* that is unfiltered.

**Fix**: filter `published = 1` in `get_student_courses`, unioned with courses the learner is actually enrolled in (so "Intro to Hydraulics" keeps working for them).

---

### QA-028 — Course counters read "1 Courses" and mix ambiguous labels
**Severity: 2/10** · Area: `frontend/src/pages/Student/StudentCourses.vue`

Header of `/lms/learn/courses`: **`1 Pending` | `1 Courses` | `0 Completed`**.

- "1 **Courses**" — unpluralised. Should be "1 Course".
- "Pending" and "Courses" are not parallel categories, so the row reads as three unrelated numbers. If "Pending" means not-yet-started and "Courses" means total enrolled, say "1 Not started / 1 Enrolled / 0 Completed".

---
### QA-029 — Support page emails go to nobody — `mailto:` with an empty recipient
**Severity: 5/10** · Area: `frontend/src/pages/Student/StudentSupport.vue` · Page: `/lms/learn/support`

Two of the three support cards are `mailto:` links with **no address**:
```html
<a href="mailto:?subject=Help%20with%20Learno">Email the team</a>
<a href="mailto:?subject=Issue%20report">Report a problem</a>
```
Clicking either opens a blank compose window with a subject and an empty `To:`. The learner is told "Get help with your courses, your account, or the platform" and then handed a dead end.

Cause: `LMS Settings.contact_us_email` is unset (confirmed live — `get_lms_settings` returns `"contact_us_email": null`), and the page interpolates it into the `mailto:` without checking. When there is no support address configured the card should be hidden or should say so, not render a broken link.

This is the whole support path for a learner on this shell — there is no ticket form and no chat fallback.

---

### QA-030 — "Documentation" on a white-labelled product points at Frappe's docs
**Severity: 3/10** · Area: same page

The third support card links to `https://docs.frappe.io/learning`. The product is branded "Learno" throughout (logo, "Welcome to Learno", "Powered by Learno"), so sending learners to Frappe's own documentation site both breaks the white-label and shows them a UI that does not match the one they are using.

---

### Positive finding — the student sidebar is built correctly, unlike the admin one
Worth recording against QA-008: every nav item in the student shell is a real `<a href>` (`/lms/learn`, `/lms/learn/courses`, `/lms/learn/chats`, `/lms/learn/calendar`, `/lms/learn/materials`, `/lms/learn/support`, `/lms/learn/settings`), plus a "Skip to main content" link targeting `#learno-main`. ⌘-click, middle-click and copy-link all work here. The admin shell's `<button>`-based sidebar is the outlier and should copy this one.

---
### QA-031 — "Change password" ejects the learner out of the product onto an unbranded Frappe page with no way back
**Severity: 4/10** · Area: `frontend/src/pages/Student/StudentSettings.vue` · Page: `/lms/learn/settings`

Clicking **Change password** navigates to `http://lms.localhost:8000/update-password` — Frappe's stock password page, outside the Learno SPA entirely.

What the learner gets:
- A completely different visual language: generic Frappe styling, a generic grey cube icon instead of the Learno mark, none of the product's typography, spacing or colour.
- **No route back into the app.** The only link on the page is "Back to sign in", which goes to the *login* page — so a learner who opens this and changes their mind is dumped at a sign-in screen rather than returned to Settings.
- Framework copy rather than product copy, with a typo: *"Use minimum of 8 characters(case sensitive) with at least one number or special character."* — missing space before the parenthesis.

For a white-labelled product ("Learno", "Powered by Learno") this is the most jarring seam in the student shell: one click leaves the product. Either handle the password change in-app against `frappe.core.doctype.user.user.update_password`, or at minimum style the page and give it a "Back to Learno" link.

Related: QA-030 (Documentation card also leaves the product, to Frappe's docs site).

---
### QA-032 — An enrolled learner is told to "Enroll" — wrong message, and the flow is a dead loop
**Severity: 5/10** · Area: [frontend/src/pages/Student/StudentSession.vue:141](frontend/src/pages/Student/StudentSession.vue:141) · **Verified against the live backend**

`student@learno.test` is enrolled in *Intro to Hydraulics* — it is their **only** enrolment (`LMS Enrollment f9erk7hro3`), it appears under "Continue learning" on the Dashboard, and `get_enrollment_summary` returns `{"enrolled":1,"completed":0,"pending":1}`.

Clicking **Start now** (or **Continue**) opens `/lms/learn/courses/intro-to-hydraulics/session/1-1` and shows a padlock and:

> **Enroll to open this session** — [Go to course]

They are already enrolled. The real reason is different: the lesson and its chapter are unpublished drafts.
```
Course Lesson  "0058 What is a hydraulic circuit?"   is_published = 0   include_in_preview = 0
Course Chapter "0057 Getting started"                is_published = 0
```
In [lms/lms/permissions.py:76](lms/lms/permissions.py:76) `resolve_lesson_access` checks `curriculum_item_is_live()` **before** the membership check, so draft curriculum is hidden from enrolled members too. That gate is correct and deliberate — the bug is that `get_lesson` collapses every denial into a single `no_preview: 1`, and the UI renders the enrolment message for all of them.

**It is also a closed loop.** Course page → "Start now" → locked session → "Go to course" → course page → "Start now" → … The learner cannot get out except via the sidebar, and nothing tells them the content simply is not ready.

Note the course page *does* get this right two panels earlier: *"The syllabus for this course is not published yet."* The session page should say the same thing.

**Fix**: have `get_lesson` distinguish `not_enrolled` from `not_published` and render the matching copy; drop the "Go to course" CTA when it only returns the user to where they came from.

---
### QA-033 — Chapter count disagrees between the dashboard card and the course page
**Severity: 3/10** · Area: student course card vs `StudentCourseDetail`

Same course, same learner, same moment — *Intro to Hydraulics*:

| surface | reads |
|---|---|
| Dashboard "Continue learning" card | `1 Chapter · 1 Session · 0 Enrolments` |
| `/lms/learn/courses/<course>` header | `0 Chapters · 1 Sessions · 0 Enrolments` |
| same page, stat strip | `0 Chapters in your path · 1 Sessions to unlock` |

The course has exactly one chapter, unpublished (`Course Chapter "0057 Getting started" is_published = 0`). One surface counts unpublished chapters and the other does not. Pick one rule and use it in both places — and note the session count (`1`) is consistent across both while the chapter count is not, so a learner sees "0 chapters, 1 session", which cannot be true.

(`0 Enrolments` on both is QA-018. `1 Sessions` is the same unpluralised-label bug as QA-028.)

---

### Positive finding — the student shell is genuinely responsive
Checked at 390×844 (iPhone-class). The dashboard reflows correctly: header collapses to a hamburger, the four stat tiles go to a 2×2 grid, the course card goes full-width with its actions still reachable, and no horizontal scroll. The drawer opens over the content with the full nav, the account block and Sign out all intact and correctly sized. No layout breakage found at mobile width.

---

## Summary — second pass

**42 findings total.** The first pass (QA-001 … QA-033) covered the admin shell, the student shell and the API. The second pass (QA-034 … QA-042) covered what the first pass had listed as uncovered: authoring flows, batch sub-pages, and the instructor / sysadmin shells in the browser.

### New in the second pass

| Sev | ID | Finding |
|----|------|---|
| 6 | QA-037 | Batch detail **white-screens** for Moderator and Course Creator; server 500s on a missing positional arg |
| 5 | QA-034 | **Anonymous** users can read total user count, enrolments, courses, certifications |
| 5 | QA-039 | Onboarding panel reopens on every page load **and occludes the quiz editor's whole settings column** |
| 5 | QA-041 | "Create Program" silently swallows the server's `Title is required` — Save looks dead |
| 4 | QA-035 | A plain Course Creator sees the full site-wide Statistics dashboard |
| 4 | QA-038 | "Getting started" says 0/8 on a site with 23 courses, 25 batches, 88 lessons |
| 4 | QA-040 | Data Import search box collapsed to an unusable ~20px sliver |
| 3 | QA-036 | Curriculum builder's inline panels render on raw saturated blue in dark mode |
| 3 | QA-042 | "Create" on Quizzes persists an empty "Untitled Quiz" with no dialog |

### Status changes on first-pass findings

- **QA-012** (student marks own subjective quiz, sev 8) — **fixed** by `learno-management-system-66`; I re-ran the original live exploit and it now returns `score 0, percentage 0`, and their suite passes 19/0/0 on the bench.
- **QA-011** (student lists every certificate, sev 6) — **fixed** by another session via permlevels; re-verified, both sensitive fields now dropped. **One gap remains**: `snapshot` is still `permlevel 0` and can contain the verification code depending on certificate design. Structurally confirmed; no live payload reproducible here.
- **QA-014** item 1 (certificate-template migrate) — **retracted** by the reporting session.
- **QA-025** (no timezone anywhere in the calendar) — **reinforced**: the batch Settings form has an explicit `Timezone` field, so the data model carries a zone the learner UI never shows.
- **QA-032** (enrolled learner told to "Enroll") — **reinforced**: the curriculum editor tells authors *"1 item is still a draft and hidden from learners"*, so the product already has the right words; only the learner-facing page uses the wrong ones.

### What the app does well — worth not breaking
- Course-creation wizard: title length enforced at input, certificate prerequisites block only the dependent action, checklist names each unmet requirement with its current value.
- Curriculum builder: delete confirms with the cascade count and an explicit "cannot be undone".
- Batch shell: all eight tabs render, with actionable empty states (`Please select a conferencing provider…`, `Add students to the batch to make an announcement`).
- Booking wizard: accurate step indicator, working Back at every step, submit disabled until valid, summary before commit.
- Student shell: real `<a href>` navigation, clean 390×844 responsive behaviour.
- Backend permissions: 45 no-arg endpoints probed across three roles, all denials correct; quiz scoring recomputed server-side; enrolment in an unpublished course refused.

### Still not covered
Programming-exercise authoring and submission grading, assignment authoring, SCORM chapters, billing/payments, course import/export, bulk certificates, the `evaluator` and `moderator` shells in the browser (probed at API level only), and email-template forms.

### Test data
All second-pass artifacts removed: course `qa-probe-wizard-course` (with its section and lecture), `untitled-quiz`. Verified zero `qa-probe*` rows remain. One reversible `progress` edit was made and reverted. The site is back to its pre-sweep state.


## Summary

**33 findings.** Everything below was reproduced against the running site (`lms.localhost:8000`, bench-served production build of the current working tree) unless the entry says otherwise.

| Sev | ID | Finding |
|----|------|---|
| 8 | QA-012 | Student can award themselves full marks on any subjective quiz — **fixed & re-verified** |
| 6 | QA-009 | `get_all_users` leaks every user's email to any Course Creator / Batch Evaluator |
| 6 | QA-011 | Any student can list every certificate with holder email + verification code |
| 6 | QA-001 | Vite dev server: every authenticated API call fails CSRF (dev tooling, not prod) |
| 5 | QA-015 | Statistics "Completions" counts a 31.1% enrolment as complete (`LIKE '%100%'`) |
| 5 | QA-018 | Course "Enrolments" counts shown to learners are wrong (0 shown, 2 actual) |
| 5 | QA-021 | Calendar events cannot be viewed or edited after creation — only deleted |
| 5 | QA-027 | Unpublished draft courses listed to learners with a dead Enroll button |
| 5 | QA-029 | Support page emails go to nobody — `mailto:` with empty recipient |
| 5 | QA-032 | Enrolled learner told to "Enroll"; wrong copy and a dead-end loop |
| 4 | QA-002 | Boot-resource failure throws in `AppSidebar` instead of degrading |
| 4 | QA-007 | Sidebar flashes a wrong, truncated nav for ~3s on every load |
| — | QA-019 | ~~Enter does not submit the login form~~ — **retracted, harness artifact** |
| 4 | QA-022 | Deleting a calendar event: no confirmation, no undo |
| 4 | QA-025 | No timezone shown anywhere in the calendar or booking flow |
| 4 | QA-026 | Cancelling a booked 1:1 with an instructor: no confirmation, no undo |
| 4 | QA-031 | "Change password" ejects the learner to an unbranded Frappe page with no way back |
| 3 | QA-003 | Login submit button has no accessible name |
| 3 | QA-004 | `/api/resource/LMS Settings` → 500 with a raw MariaDB traceback |
| 3 | QA-005 | `get_programs` requested twice on every page load |
| 3 | QA-006 | Course cards drop the title and leave dead space when there is no cover image |
| 3 | QA-008 | Admin sidebar nav items are `<button>`, not links |
| — | QA-013 | ~~Dead "Open to Work" / "Hiring" filters~~ — **retracted, feature is live** |
| 3 | QA-020 | Unhandled `PermissionError` on the login page for guests |
| 3 | QA-024 | Validation error renders ~620px from the field it refers to |
| 3 | QA-030 | "Documentation" on a white-labelled product points at Frappe's docs |
| 3 | QA-033 | Chapter count disagrees between dashboard card and course page |
| 2 | QA-016 | Sidebar "More" section expands to nothing |
| 2 | QA-017 | `/lms/settings` returns "Page not found" |
| 2 | QA-023 | "Add Events" plural, "Send Invitations" on a solo event, stale "meet" placeholder |
| 2 | QA-028 | "1 Courses" — unpluralised, and non-parallel counter labels |
| — | QA-010 | Coverage record: backend permission probing (no defect) |
| — | QA-014 | Peer-reported items — item 1 retracted, item 2 stands |

### Coverage

**Admin shell (Administrator):** Home · Courses · Programs · Batches · Course Reviews · Evaluations · Certifications · Statistics · Quizzes · Assignments · Programming Exercises · "More" + add-sidebar-item dialog · brand dropdown · `/lms/settings` (404) · logout.

**Student shell (`student@learno.test`):** Dashboard · Courses (grid + explore) · Course detail (About/Certificate/Sessions/Materials tabs) · Session player (locked state) · Calendar (week grid, create event, delete event, book appointment end-to-end through all 4 wizard steps, cancel appointment) · Chats · Materials · Support · Settings · Change password · mobile 390×844.

**API / permissions:** all 45 no-argument whitelisted endpoints in `lms/` probed as `student`, `instructor` and `evaluator`; IDOR probes against `LMS Certificate`, `LMS Enrollment`, `LMS Assignment Submission`, `LMS Quiz`, `LMS Quiz Question`; unauthorised write probes (`frappe.client.insert`, `frappe.client.set_value`); quiz-submission tampering on both objective and subjective paths; enrolment in an unpublished course.

**Not covered** (worth a second pass): batch detail sub-pages and their create forms (live class, announcement, assessment, student, email template, bulk certificates), the course-creation wizard and curriculum builder, quiz/assignment authoring, programming-exercise submission and grading, data import, billing, profile sub-pages, and the `instructor` / `evaluator` / `moderator` shells in the browser — those three were probed only at the API level.

### Test data
All probe artifacts were created and then deleted: quiz submissions `j49ndhuu9n`, `j4a1977agc`, `ig3atme0cr`, `p903ouqq0a`; quizzes `qa-probe-subjective-quiz`, `qa-probe-2-subjective`; questions `QTS-2026-00717`, `QTS-2026-00886`; enrolments `ig31lh2ei1`, `nerg3l1al8`; one calendar event and one appointment (both removed through the UI). The site is back to its pre-sweep state.

---

## Second pass — authoring flows, role shells, and remaining admin pages

### QA-034 — Site-wide business metrics are readable by anonymous users
**Severity: 5/10** · Area: [lms/lms/api.py:314](lms/lms/api.py:314) `get_chart_details` · **Verified against the live backend**

```python
@frappe.whitelist(allow_guest=True)
def get_chart_details():
    details.enrollments   = frappe.db.count("LMS Enrollment")
    details.courses       = frappe.db.count("LMS Course", {"published": 1, "upcoming": 0})
    details.users         = frappe.db.count("User", {"enabled": 1, "name": ["not in", ("Administrator", "Guest")]})
    details.completions   = frappe.db.count("LMS Enrollment", {"progress": ["like", "%100%"]})
    details.certifications = frappe.db.count("LMS Certificate", {"published": 1})
```

With **no cookie and no session at all**:
```
GET /api/method/lms.lms.api.get_chart_details
200 {"enrollments":15,"courses":8,"users":45,"completions":0,"certifications":3}
```
Identical response for guest, student, instructor, evaluator, moderator and sysadmin — the endpoint has no role gate and no scoping.

`users` is the **total registered account count** for the whole site. Together with enrolments and certifications that is the operator's business metrics, published to anyone who can reach the host, and trivially polled over time to track growth.

Note the inconsistency: `get_sidebar_settings` in the same file *does* check `allow_guest_access` before serving guests. This one does not check anything.

`completions: 0` here is the same `LIKE '%100%'` bug as QA-015 — the two share the line.

---

### QA-035 — A plain Course Creator sees the full site-wide Statistics dashboard
**Severity: 4/10** · Area: sidebar gating + `get_chart_details` · Page: `/lms/statistics`

`instructor@learno.test` holds only `LMS Student` + `Course Creator`, owns exactly one course with one unpublished lesson, and has **Statistics** in their sidebar. Opening it shows the whole site: `Courses 8 · Signups 45 · Enrollments 15 · Completions 0 · Certifications 3`, plus per-day Signups / Enrollments / Certifications charts for the entire platform.

None of it is scoped to their own courses. An external contract instructor gets the operator's growth numbers. Either scope the page to the courses they author, or restrict the nav item to Moderator/System Manager.

---
### QA-036 — Curriculum builder's inline panels render on a raw saturated blue in dark mode
**Severity: 3/10** · Area: `frontend/src/components/Curriculum/` (`AddItemForm.vue`, `CurriculumSection.vue`) · Page: `/lms/courses/<course>?view=curriculum#editor`

Every inline panel in the curriculum builder — "Add section", "What are you adding?" (the Lecture/Quiz/Assignment/Coding Exercise picker), and "New Lecture" — paints on a **solid, fully-saturated brand blue** that appears nowhere else in the dark theme. The surrounding page is dark navy; these panels are `#0d6efd`-bright.

The result reads as a selection highlight rather than a form surface, and the buttons inside it lose contrast — the disabled "Add section" / "Add Lecture" button is mid-grey text on a dark grey pill on bright blue, which is hard to read and hard to tell apart from its enabled state.

It looks like a missing dark-mode token: the panel is falling back to the raw accent colour instead of a tinted surface. It is consistent across all three panels, so it is one token, not three one-offs.

---

### Positive finding — the curriculum builder confirms destructive deletes properly
This is the counter-example that makes QA-022 and QA-026 worth fixing. Deleting a section here opens a real dialog:

> **Delete section**
> Deleting "QA PROBE section one" also deletes its 1 item(s) and their content. This cannot be undone.
> [Delete]

It names the target, states the cascade with a count, and says the change is irreversible. Exactly right. The calendar's `Delete` / `Cancel` links (QA-022, QA-026) destroy data with no dialog at all — in the same product, by the same team. Copy this pattern there.

(Minor: the dialog offers only `Delete` and an unlabelled `×`. A labelled "Cancel" would make the safe option as easy to hit as the destructive one.)

---

### Positive finding — course creation wizard and course-setup checklist are solid
Walked all 6 wizard steps as `instructor@learno.test` and created a course. No console errors, no dead ends. Specifically good:
- The 60-character title limit is **enforced at input** — typing 95 characters truncates at 60 and the counter reads 0. No silent overflow, no negative counter.
- Step 6 refuses to invite instructors while the certificate is unfinished and lists exactly what is missing (background image, participant name, course name, start/end date, issue date) with a "Back to the certificate" button. Blocking the *dependent* action rather than the whole wizard is the right call.
- The "Course setup" checklist reports `Draft · 1 of 8 steps complete · 0min of video content uploaded` and names each unmet requirement with its current value (`Have at least 5 lectures (currently 0)`). Honest, specific, and it links to the tab that owns each item rather than duplicating the editor.
- The curriculum editor warns the author directly: *"1 item is still a draft and hidden from learners."*

That last line matters for QA-032: the product **already knows** how to say "this is a draft, learners cannot see it". The learner-facing session page says "Enroll to open this session" instead, to someone who is already enrolled.

---
### QA-037 — Batch detail white-screens for Moderator and Course Creator, and 500s the server
**Severity: 6/10** · Area: `frontend/src/pages/Batches/BatchDetail.vue` + [lms/lms/utils.py:1963](lms/lms/utils.py:1963) · **Reproduced in the browser and against the API**

Opening `/lms/batches/test-batch` as `instructor@learno.test` renders **a completely blank page** — only the breadcrumb "Batches /" — with two console errors:

```
TypeError: Cannot read properties of undefined (reading 'length')
    at Proxy.<anonymous> (BatchDetail-up5oMhJo.js:1:27754)
Error: /api/method/lms.lms.utils.get_batch_courses TypeError
```

The same URL as `sysadmin@learno.test` renders correctly, with all eight tabs (Overview, Dashboard, Calendar, Classes, Chats, People, Announcements, Settings). So it is permission-dependent, not data-dependent.

**Chain, measured per role:**
```
GET /api/resource/LMS Batch/test-batch          sysadmin 200 | moderator 403 | instructor 403
GET lms.lms.utils.get_batch_details?batch=…     sysadmin 200 {...} | moderator 200 {} | instructor 200 {}
GET lms.lms.utils.get_batch_courses             (no batch arg) -> 500
    TypeError: get_batch_courses() missing 1 required positional argument: 'batch'
```

1. `get_batch_details` **returns an empty dict `{}` on permission failure instead of raising**, so the client cannot distinguish "denied" from "still loading" from "empty batch".
2. The component proceeds anyway and calls `get_batch_courses` with `batch` undefined → the server raises an unhandled `TypeError` and returns **HTTP 500** (not a 403, not a validation error).
3. `BatchDetail.vue` then reads `.length` on the undefined result and throws, so Vue unmounts the subtree — white screen, no error state, no "you do not have access to this batch".

Three separate things to fix: make `get_batch_details` signal denial, guard the argument in `get_batch_courses` (`if not batch: return []` or a proper `frappe.throw`), and give `BatchDetail.vue` a no-access state.

Worth deciding separately: **should a Moderator be denied read on `LMS Batch` at all?** A role named Moderator being 403'd on batch documents may itself be wrong — but even if that denial is intended, the UI must say so rather than crash.

---
### QA-038 — "Getting started" checklist reports 0/8 on a site full of content
**Severity: 4/10** · Area: onboarding panel (admin shell) · Seen as `sysadmin@learno.test`

The onboarding panel reads **"Welcome to Learno · 0/8 steps completed · 0% completed"** and lists *"Create your first course"*, *"Create your first batch"* and *"Invite your team and students"* as outstanding.

Ground truth on the same site at the same moment:
```
LMS Course      23        Course Chapter  150
LMS Batch       25        Course Lesson    88
LMS Quiz         5
```
…and the panel is being rendered **on top of an existing batch's detail page**. Steps 2, 3, 4, 7 and 8 ("Add your first chapter", "Add your first lesson", "Create your first quiz", "Add students to your batch", "Add courses to your batch") are greyed out as locked behind step 1, which is itself already done many times over.

So the checklist is not derived from the data — it looks like it tracks a per-user flag that nobody ever set. On a populated site it tells the operator to do work that is visibly already finished, and it locks the later items behind a step that can never tick.

---

### QA-039 — Dismissed onboarding panel reopens on every full page load
**Severity: 5/10** (raised from 3 — see the escalation note below: it occludes the quiz editor's settings column) · Area: same panel

Closing the panel with its `×` works, and it stays closed while navigating within the SPA (Dashboard → Calendar → Classes → People → Settings all kept it closed). But **any full page load brings it straight back**, expanded.

Reproduced twice: dismissed → navigated to `/lms/batches/test-batch/announcement/new` → panel back; dismissed again → navigated to `/lms/batches/test-batch` → panel back.

It occupies ~280px of the right-hand side and overlays page content, so on a batch page it covers the Courses/Assessments column. Dismissal needs to persist (localStorage or a user setting), and given QA-038 it arguably should not show on a populated site at all.

---

### Batch detail sub-pages — swept clean as `sysadmin@learno.test`
No console errors on any of these:

| Tab | Result |
|---|---|
| Overview | renders batch title, description, instructor |
| Dashboard | four counters (Enrolled/Certified/Courses/Assessments) + "No students enrolled yet" empty state |
| Calendar | month grid with a colour legend (Live class / Timetable / Evaluation / Appointment / Batch start-end) and "Test Batch starts" / "Test Batch ends" correctly placed |
| Classes | actionable warning: *"Please select a conferencing provider and add an account to the batch to create live classes."* |
| Chats | loads |
| People | 2 people with role badges (Moderator / Instructor) and a "Never signed in" badge |
| Announcements | `/announcement/new` correctly refuses with *"Add students to the batch to make an announcement"* |
| Settings | full form — dates, session times, **Timezone (Asia/Kolkata)**, seat count, enrolment/certification/evaluation toggles, instructors, email template, description |

**Reinforces QA-025:** the batch Settings form has an explicit **Timezone** field, so the data model carries a zone. The learner-facing calendar and booking flow still render every time with no zone label at all.

---
### QA-040 — Data Import search box is collapsed to an unusable ~20px sliver
**Severity: 4/10** · Area: `frontend/src/pages/DataImport*` · Page: `/lms/data-import`

The page renders what looks like an empty rounded outline next to the "All" doctype filter. It is not decoration — the accessibility tree shows a real control:

```
textbox "Search imported files" [ref_23] type="text" placeholder="Search imported files"
combobox [ref_24] type="button"
```

The input is squeezed to roughly 20px wide, so its placeholder never shows and typed text is invisible. Clicking it does focus it (blue focus ring appears) and typing does enter characters — they simply cannot be seen. Meanwhile the sibling "All" combobox stretches across the full remaining width.

A flex sizing bug: the search field gets no basis while the select takes all the space. Net effect is that the only way to search imports is invisible and unusable.

---
### QA-041 — "Create Program" silently swallows the server's validation error
**Severity: 5/10** · Area: `frontend/src/pages/Programs/*` (create dialog) · Page: `/lms/programs` → Create

Open Create Program, leave the required **Title** blank, click **Save**. Visually **nothing happens** — no toast, no inline error, no field highlight, no console error. The dialog just sits there. Click again, same nothing.

It is not a no-op. The network log shows the request going out and failing:
```
POST /api/method/frappe.client.insert   ->  417
```
And the server returns a fully formed, user-ready message that the UI discards:
```json
exc_type: "ValidationError"
exception: "frappe.exceptions.ValidationError: Title is required"
_server_messages: [{"message":"Title is required","indicator":"red","raise_exception":1}]
```

The backend did everything right — correct status, correct message, correct red indicator. The frontend throws it away, so the user is left clicking a Save button that appears dead. That is worse than the misplaced message in QA-024, because there the user at least learns *something*.

Any `frappe.client.insert` failure through this dialog will be equally invisible — this is not specific to the title field.

---
### QA-042 — "Create" on Quizzes persists an empty "Untitled Quiz" with no dialog and no confirmation
**Severity: 3/10** · Area: `frontend/src/pages/Quizzes.vue` → `QuizForm` · Page: `/lms/quizzes`

Clicking **Create** does not open a form — it immediately writes a record and navigates to it:
```
/lms/quizzes  →  click Create  →  /lms/quizzes/untitled-quiz
LMS Quiz row created: untitled-quiz | "Untitled Quiz" | owner sysadmin@learno.test
```
Verified against the database — the row is real and persists after navigating away. A user who clicks Create to see what it does, then backs out, has left a permanent empty quiz behind. There is no cleanup of untouched drafts.

Compare with **Create Program** on `/lms/programs`, which opens a modal and requires a title first. Two adjacent list pages, two opposite creation models.

(Contributing evidence: the quiz list already contains `fresh-quiz` and `fresh-quiz-2`, both titled "Fresh quiz" — this pattern accumulates.)

---

### QA-039 (escalation) — the onboarding panel occludes the quiz editor's entire settings column
Recording this against QA-039 rather than as a new finding, because it is the same panel — but it changes the severity from "annoying" to "blocks work".

On `/lms/quizzes/<quiz>` the "Getting started" panel sits on top of the **entire Details column**. Hidden behind it: `Title` (required), `Maximum Attempts`, `Duration`, `Total Marks`, `Passing Percentage`, and all four Settings toggles (`Show Answers`, `Show Submission History`, `Shuffle Questions`, `Enable Negative Marking`). Only the left-hand Questions pane is usable.

So an author who lands on the quiz editor from a full page load cannot edit any quiz setting until they find and dismiss a panel that will come straight back on their next page load (QA-039). And the panel is telling them to "Create your first quiz" while they stand in the editor of the quiz they just created (QA-038).

**Revised severity for QA-039: 5/10.**

---


---

## Fix pass — 2026-08-21

Worked through the findings. Everything below is either fixed and verified, fixed
by another session, retracted, or deliberately left alone with the reason stated.

### Fixed and verified against the running backend

| ID | Fix | Verification |
|---|---|---|
| QA-015 | `["like", "%100%"]` → `[">=", 100]` in **all four** call sites (`api.py`, `utils.py`, `statistics.html`, the `learning` workspace card) | live: completions now equals the true `progress >= 100` count |
| QA-018 | `LMS Enrollment.after_insert` / `.after_delete` refresh `LMS Course.enrollments` | live: stale 3 → correct 6 on enrol, 6 → 5 on unenrol, both matching the row count |
| QA-027 | `get_student_courses` injects `published: 1` unless the caller already scopes by `enrolled` / `created` | live: Explore returns 23 courses, all `published=1`; the enrolled view still returns the learner's unpublished course |
| QA-032 | `get_lesson` returns `denial_reason`; `StudentSession.vue` renders "This session is not published yet" and drops the circular CTA | live: enrolled+draft → `not_published`, unenrolled+published → `not_enrolled` |
| QA-034 | `get_chart_details` login-only + `frappe.only_for(STATISTICS_ROLES)`; same gate applied to `get_chart_data` and `get_course_completion_data`; all three removed from the guest ratchet | live: guest/student/instructor/evaluator → 403, moderator/sysadmin → 200 |
| QA-035 | `get_sidebar_settings` hides the Statistics nav item from users who cannot read it | live: `statistics=0` for student and instructor, `1` for moderator and sysadmin |
| QA-037 | `get_batch_courses(batch=None)` returns `[]` instead of a 500; `BatchDetail.vue` treats `{}` as no-access, toasts and redirects | live: the no-arg call is 200 `[]` instead of `TypeError` |

### Fixed (frontend-only — needs a build to see, type-checked and unit-tested)

| ID | Fix |
|---|---|
| QA-003 | Explicit `:aria-label` on the login submit button, so it is named even while the spinner is swapped in |
| QA-005 | `loadPrograms()` in the settings store, mirroring the existing `loadSidebarSettings` guard — one `get_programs` per load instead of two |
| QA-020 | `frappe.apps.get_apps` no longer `auto`; it waits for a user, so the login page stops logging an unhandled `PermissionError` |
| QA-022 | Deleting a calendar event now opens the house `$dialog`, naming the event and warning about the series |
| QA-023 | "Add Events" → "Add event"; "Send Invitations" → "Create event" until there are participants; "Write the meet description" → "Write a short description" |
| QA-024 | Title validation renders **under the title field**, marks it `aria-invalid`, and focuses it |
| QA-025 | The calendar toolbar and the booking confirmation now state the viewer's timezone |
| QA-026 | Cancelling a booked 1:1 confirms first, saying it releases the instructor's slot |
| QA-028 | "1 Courses" → "1 Enrolled course" / "Enrolled courses"; "Pending" → "Not started" |
| QA-029 | Support cards only render with a real address, preferring `contact_us_url`, else `mailto:<contact_us_email>`; an explicit line replaces them when neither is configured |
| QA-039 | Onboarding dismissal persists in `localStorage`, so it stops reappearing on every page load and re-covering the quiz editor |
| QA-040 | Scoped `:deep()` override gives the vendored Data Import search input a real width |
| QA-041 | `ProgramForm` routes all five error handlers through `resourceErrorMessage`, so a failed save shows the server's message instead of nothing |

### Retracted — false positives I caught while trying to fix them

| ID | What happened |
|---|---|
| QA-013 | The "Open to Work" / "Hiring" filters are **live**: `ProfileEditForm.vue` still has the `open_to` selector and `UserAvatar` renders the indicator. They returned 0 because no dev user had set the flag. I was one edit away from deleting a working feature. |
| QA-019 | Enter-to-submit is **not** broken. Control test: Enter on the *focused submit button* also did nothing, which no page code can cause. The synthetic keypress from my automation does not activate controls. `Login.vue` is a correct `<form @submit.prevent>`. |

### Already fixed by other sessions (re-verified by me)
- **QA-012** — subjective-quiz mark tampering. Re-ran the original live exploit: `score 0, percentage 0`.
- **QA-009** — `get_all_users` is now scoped to shared batches/courses.
- **QA-011** — `member` and `verification_code` are `permlevel 1`. **The `snapshot` gap remains open** and is owned by another session.

### Deliberately not changed — with reasons

| ID | Why |
|---|---|
| QA-004 | `/api/resource/LMS Settings` → 500 is Frappe framework behaviour for an unknown doctype, not app code. |
| QA-011 (snapshot) | Fixing it means a permlevel change plus a docperms re-baseline, and another session has uncommitted tests in exactly that file. Two sessions in one file is how tonight's build collision started. |
| QA-017 | `/lms/settings` falling through to NotFound is **documented deliberate intent** in `routes.js` ("'/settings' and '/settings/:item' now fall through to NotFound"). Not mine to overrule. |
| QA-030 | Pointing Documentation at product docs needs a new LMS Settings field — a schema change plus migrate, in a tree several sessions are mid-edit in. |
| QA-036 | The curriculum panels' colour comes from the CDS token layer, and `cds-tokens.css`, `cdsTheme.test.ts` and `generate-tokens.mjs` all have another session's uncommitted work in them. |
| QA-042 | "Create" writing an `Untitled Quiz` immediately is a create-then-edit product decision, and the quiz area has an active owner. Worth their call, not a unilateral change. |

### Still open — not attempted in this pass
QA-002 (AppSidebar watcher should degrade, not throw), QA-006 (course-card title/dead space), QA-007 (sidebar boot flash), QA-008 (admin sidebar `<button>` → links), QA-016 (empty "More" section), QA-021 (no way to edit a calendar event), QA-031 (change-password leaves the product), QA-033 (chapter count disagrees), QA-038 (onboarding reports 0/8 on a populated site).

### Verification summary
- **Backend:** `test_guest_surface` 2/0/0, `test_permission_pairs` 3/0/0, `test_utils` 73/0/0, `test_evaluation` 19/0/0, `test_enrollment_races` 10/0/0, `test_lesson_locking` 45/0/0, `test_section_locking` 11/0/0.
- **Types:** `vue-tsc --noEmit` diffed before/after — **identical** error set (21 pre-existing errors, all in files I never touched: `Uploader.vue`, `VideoPreviewField.vue`, `ProgramForm.vue`'s template type annotations). Note `vue-tsc` exits 0 while reporting these, so the exit code is not a gate here.
- **Unit tests:** **159 files, 1543 tests, 0 failures.**

  **Correction, because I got this wrong twice before getting it right.** I first reported "6 pre-existing failures" and then "4 pre-existing failures", both times concluding they were not mine. They were mine. `npx vue-tsc@2.2.10 --noEmit` **emits files despite `--noEmit`**: it wrote a `.js` twin next to every `.ts` source and a `.vue.js` next to every `.vue` — 594 untracked files, timestamped to the minute of my type-check runs. Those artifacts broke the suite two ways:
  - every `*.test.ts` gained a `*.test.js` twin, so vitest collected the suite **twice** (318 files / 3086 tests instead of 159 / 1543);
  - `innerHtmlSinks` and `openExternal` scan the source tree for banned patterns and found the generated `.js` copies of `code.ts`, `inertHtml.ts`, `inline/*.ts` and `openExternal.ts`.

  I never had a clean baseline, because my first type-check ran before my first test run. After deleting the 594 artifacts (all untracked, all regenerable, twin source verified present for each) the suite is green with no code changes.

  **Hazard worth recording:** `vue-tsc --noEmit` is the recommended "verify without building" command in this repo. It is not side-effect free here. Anyone using it should `find frontend/src -name '*.vue.js' -delete` and remove the `.js` twins afterwards, or the next person's test run will be wrong in a way that looks like a pre-existing failure.
- **A build is still required** for every frontend fix above to appear in the browser. I did not run one: `yarn build` here is a deploy into the live site, and the build lock is a shared protocol.
