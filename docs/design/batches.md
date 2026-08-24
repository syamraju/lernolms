[← docs](../api/README.md)

# The Batch

*Definition, not yet implementation. Every "today" statement below is a
reading of the code at `feat/student-calendar`; every "new" statement is a
commitment this document is making.*

---

## 1. What a batch is

A **batch is a cohort with a boundary**. It is the only object in this LMS that
owns all five of these at once:

| It owns | Today, in code |
|---|---|
| a **curriculum** — an ordered set of courses | `Batch Course` child table on `LMS Batch` |
| a **roster** — the students in it | `LMS Batch Enrollment` |
| a **staff list** — who runs it | `LMS Batch.instructors` (partial) |
| a **schedule** — when things happen | `LMS Batch Timetable` + `LMS Live Class` |
| a **conversation** — where people talk | `Discussions` on `LMS Batch` (one flat thread) |

A course is content. A program is an ordered set of courses. Neither has a
roster, a clock, or a room. **The batch is where people, content and time meet**,
and that is why moderation, chat and calendar all hang off it rather than off a
course.

Everything below follows from one rule:

> **The batch is the unit of scope.** A moderator's reach, a chat channel's
> audience, and a calendar's contents are all answered by "which batch?" —
> never by "which role?" alone.

---

## 2. Who is attached to a batch, and how

Three of the four attachments are **derived**, not stored. That is deliberate:
adding a course to a batch's curriculum must pull that course's instructor and
evaluator into the batch automatically, or the two lists drift and the chat
permissions drift with them.

| Relation | Source | Stored or derived |
|---|---|---|
| **Moderator** | `LMS Batch.moderators` (**new** child table `Batch Moderator`) | **Stored.** Creator is auto-appended on insert. |
| **Instructor** | `Course Instructor` rows on every course in `Batch Course`, ∪ the existing `LMS Batch.instructors` table | **Derived**, recomputed per read |
| **Evaluator** | `LMS Course.evaluator` (Link → `Course Evaluator`) for every course in `Batch Course` | **Derived**, recomputed per read |
| **Student** | `LMS Batch Enrollment.member` | **Stored** |

`LMS Batch.instructors` survives because a batch with no courses — a seminar or
live-class-only cohort — derives nothing and still needs someone to run it.
Derived ∪ direct, never derived-instead-of.

### The moderator relation is many-to-many, in both directions

**One moderator runs one or more batches. One batch has one or more moderators.**
Neither side is capped, and the model has to answer both questions cheaply:

| Question | Query |
|---|---|
| Who moderates this batch? | `Batch Moderator` rows where `parent = <batch>` |
| Which batches does this user moderate? | `Batch Moderator` rows where `moderator = <user>` |

The second one is the hot path — it runs inside
`LMS Batch.get_permission_query_conditions`, so **every batch list read a
moderator performs**. Frappe indexes a child table on `parent`, not on arbitrary
fields, so `Batch Moderator.moderator` carries `search_index: 1`. Without it the
reverse lookup is a full scan of every moderator row on the site, on every page
of the batch list.

Co-moderation on a single batch is therefore normal, not an edge case.

### Moderator authority

**Every moderator on a batch has equal rights. The creator cannot be removed.**

| | |
|---|---|
| Moderator A adds moderator C | ✓ — no other moderator's consent needed |
| Moderator A removes moderator B | ✓ — equal rights cuts both ways |
| Moderator B removes themselves | ✓ |
| Anyone removes the creator | ✗ |
| The creator removes themselves | ✗ |
| System Manager removes the creator | ✓ — the escape hatch, see below |

The creator is `LMS Batch.owner` — Frappe's own field, already set on insert, so
nothing new records it. `LMS Batch.validate` asserts that a `Batch Moderator` row
for `owner` is still present and throws if it is not. **Server-side, in `validate`,
not in the form**: the child table is reachable through `frappe.client.set_value`
and a plain doc save, so a UI-only guard is not a guard.

This buys a real invariant, and it is worth naming because the rest of the
document leans on it:

> **Every batch has at least one moderator, always.** No batch can be orphaned
> into a state where nobody can administer it.

Two consequences to be honest about:

* **A departed creator is an immovable, inactive moderator.** If they leave the
  organisation, the batch keeps a moderator who cannot act and cannot be removed
  by peers. That is why System Manager is exempt from the rule — they can
  reassign ownership. Without that exemption the invariant becomes a trap.
* **Backfill sets who this is, permanently.** On existing batches `owner` is
  whoever happened to insert the row — on seeded or imported cohorts that is
  frequently `Administrator`, which would pin an unremovable system account onto
  every one of them. §11.1 has to decide this deliberately rather than inherit it.

A moderator holding several batches also changes what the *cross-batch* surfaces
have to do. These are not per-batch views and cannot be built by opening one
batch at a time:

* **Batches list** — scoped to the union of their batches, not to one.
* **Chats** — a sidebar grouped by batch, with unread counts rolling up per
  batch. A moderator with six cohorts cannot poll six tabs to find the one with
  a question waiting.
* **Calendar** — an aggregate "my schedule" across every batch they moderate,
  with per-batch colour. The per-batch calendar in §9 is a filter of this, not a
  separate thing. Two live classes at the same hour in two different cohorts is
  the collision this exists to surface.
* **People** — the union of rosters, deduplicated. A student enrolled in two of
  their batches is one person, listed once, showing both batches.

### Programs

You said instructors and evaluators are defined on programs and courses. Today
`LMS Program` carries only `program_courses` and `program_members` — **no
instructor and no evaluator fields**. A program is an ordered set of courses, so:

> **A program's staff is the union of its courses' staff.** No new fields.

If a person must be attached to a *program* without being attached to any single
course in it, that is a real gap and `LMS Program` needs its own `instructors`
table and `evaluator` link. Flagging it rather than inventing it — say the word
and it goes in.

### The evaluator shape is a constraint, not a choice

`LMS Course.evaluator` is a **single-valued Link**. One course, one evaluator.
`Course Evaluator` is a standalone doctype keyed on the user, with no course
back-reference — `lms/raven_provider.py` already documents this ("NOT linked to a
course, so no course/batch scope is possible"). So a batch derives *at most one
evaluator per course*, and a batch-wide evaluator list is the set of those.
Multi-evaluator courses would need `LMS Course.evaluator` to become a child
table. Out of scope here.

---

## 3. Scope: what a moderator can see

**This is a behaviour change.** Today `LMS Batch.get_permission_query_conditions`
returns an unrestricted query for anyone holding `Moderator`, so every moderator
sees every batch, and `lms.lms.api.get_members` (`frappe.only_for(["Moderator"])`)
lets every moderator enumerate every user on the site.

New rule:

| Actor | Batches | Users |
|---|---|---|
| **System Manager** (super admin) | all | all — Settings › Members, unchanged |
| **Moderator** | only batches they created or are listed on in `LMS Batch.moderators` | only users attached to *those* batches |
| **Instructor / Evaluator** | batches whose curriculum includes a course they staff | roster of those batches, read-only |
| **Student** | batches they are enrolled in | nobody |
| **Guest** | published batches (unchanged) | nobody |

Consequences worth stating out loud:

* `get_permission_query_conditions` and `has_permission` on `LMS Batch` narrow
  for `Moderator`. `Batch Evaluator` narrows with them.
* `lms.lms.api.get_members` **tightens to System Manager**. Moderators get a new,
  batch-scoped `get_batch_users(batch)` instead. Without this, batch scoping is
  theatre — a moderator locked out of a batch could still list its students
  through Settings.
* A student enrolled in two batches with different moderators is visible to
  **both** — including for password re-issue (§7), since the rule is "enrolled in
  a batch you moderate", and they are. That is intended: either moderator is
  legitimately responsible for that student's access to their own cohort.
* Existing sites: every current moderator is presently able to see every batch.
  A migration patch must decide what they own. See §11.

---

## 4. The batch surface

Tabs today: Overview · Dashboard · Classes · Announcements · Discussions · Settings.

Tabs after this work:

| Tab | State | Who sees it |
|---|---|---|
| Overview | unchanged | enrolled + staff |
| Dashboard | unchanged | enrolled + staff |
| **Calendar** | **new** | enrolled + staff |
| Classes | unchanged | enrolled + staff |
| **Chats** | **new** | enrolled + staff |
| **People** | **new** | batch moderators only |
| Announcements | unchanged | enrolled + staff |
| Discussions | **absorbed into Chats** | — |
| Settings | unchanged | batch moderators only |

Discussions does not survive as its own tab. It is one flat thread on
`LMS Batch`; Chats is a channel tree on the same batch. Two inboxes for the same
cohort is the thing to avoid — the existing thread migrates in as the
`# general` channel (§11).

---

## 5. Joining a batch — four doors

All four end at one row: `LMS Batch Enrollment`. Its controller already enforces
duplicates, seats, payment and self-enrollment under a row lock
(`validate_duplicate_members` takes `for_update` on the batch). **None of the new
paths may bypass that controller** — they all insert through it.

### Door 1 — moderator adds an existing user
Today's `BatchStudentForm.vue`: a `Link` picker over `User`, one at a time.
Kept, but folded into the new invite dialog as the "existing user" case.

### Door 2 — moderator invites by email
New. A textarea of emails, pasted from wherever the moderator has them.
Addresses that have no `User` become new accounts (§6).

### Door 3 — invite link
New, and the one you asked for last: enrollment through a URL pasted into a
WhatsApp/Telegram/Discord group.

A link is a row in a new doctype `LMS Batch Invite Link`:

| Field | Why |
|---|---|
| `batch` | what it joins |
| `key_hash` | **SHA-256 of the token.** The raw token is shown once, at creation, and never stored — a leaked database must not yield working invite links |
| `expires_on` | a link in a group chat outlives the cohort otherwise |
| `max_uses`, `uses` | a link posted publicly is a seat leak without a cap |
| `is_active` | revoke, because "delete the message" does not work in a group |
| `created_by` | who is answerable for it |
| `role_on_join` | `Student` only, for now. A link must never confer staff |

URL shape: `/lms/batches/join/<token>`.

Flow: visitor opens link → not signed in? sign up or log in (existing flow, the
token is preserved across it) → server validates the token → inserts
`LMS Batch Enrollment` for `frappe.session.user` → lands on the batch.

The validations, in order, all server-side: link active · not expired ·
`uses < max_uses` · batch published · seats available (already in the enrollment
controller) · not already enrolled. The `uses` increment and the enrollment
insert happen in **one transaction under the batch row lock**, or a link with
`max_uses: 30` posted in a busy group over-enrolls.

`allow_self_enrollment` on `LMS Batch` stays what it is — the *open door*, checked
by `LMSBatchEnrollment.validate_self_enrollment`. A valid invite token is a
**per-request grant** that satisfies that check for the token holder only. A batch
does not have to be open to self-enrollment for its invite links to work, and
turning links off does not force the batch open.

### Door 4 — paid self-enrollment
Unchanged. `paid_batch` + `LMS Payment` already short-circuits the
self-enrollment gate.

### The confirmation popup

Doors 1 and 2 never write on the first click. The dialog is a **two-call
sequence**, because "will this create accounts?" is a question the moderator
must be able to answer before it happens, not after:

1. `preview_invitations(batch, emails)` → per-address verdict, **no writes**:

   | Verdict | Meaning |
   |---|---|
   | `existing` | user exists → will be enrolled and emailed |
   | `new` | no user → **account will be created, temporary password mailed** |
   | `already_enrolled` | no-op |
   | `invalid` | not an email address |
   | `no_seats` | roster would exceed `seat_count` |

2. The popup renders exactly that, counted:
   > *3 existing users will be invited · **2 new accounts will be created** and
   > emailed a temporary password · 1 is already enrolled · 1 address is invalid.*

   Confirm / Cancel.

3. `send_invitations(batch, emails)` performs it and returns **per-address
   results**, so a partial failure names the addresses that failed. A blanket
   `toast.success` over a batch operation that half-worked is worse than no
   toast. Over ~25 addresses it enqueues and the dialog reports progress.

---

## 6. New accounts and first login

When an invite creates a user:

1. `lms.lms.utils.create_user(email, roles=["LMS Student"])` — existing helper,
   already sets `send_welcome_email = False`, which is what lets us send our own.
2. Generate a temporary password: `frappe.generate_hash(length=12)`.
3. `frappe.utils.password.update_password(email, temp)` — **not** `doc.new_password`,
   which runs the site password policy and will reject a generated string on a
   strict site. `lms/lms/dev_fixtures.py:150` already documents this exact trap.
4. Set **`User.must_reset_password = 1`** (new custom field, via
   `lms/fixtures/custom_field.json`).
5. Mail the temp password with a new template `batch_invitation_new_account`.
   Existing users get `batch_invitation` — no password in it.

**Forcing the change on first login.** `hooks.py:280` already registers
`on_login = "lms.lms.user.on_login"`, and that function currently only sets the
home page. It grows one branch: if `must_reset_password` is set, the home page
becomes the set-password screen and every other route bounces back to it until
the flag clears. Clearing it is the *only* side effect of that screen succeeding.

Why a flag and not Frappe's `reset_password_key` link: you asked for a temporary
password the user logs in *with*, then is forced to replace. The reset-key flow
mails a link instead and never involves a password — a different product. The
flag is the smaller change and matches the ask.

The temp password is written to the mail and nowhere else. It is not returned by
any endpoint, not logged, and not shown to the moderator who triggered it.

---

## 7. Password re-issue

A batch moderator can get a stuck student back in. They **cannot set a password**
and never learn one.

`reissue_password(batch, user)` refuses unless all of:

* caller is System Manager, **or** a moderator listed on *that* batch;
* the target's roles are **exactly** `{LMS Student}` — a target holding
  `Moderator`, `Course Creator`, `Batch Evaluator` or `System Manager` is refused
  with a message saying so;
* the target has an `LMS Batch Enrollment` for that batch.

That second condition is the whole point. Without it, "moderator resets a
password" is a path from moderator to System Manager, and the fact that the
moderator never sees the password does not help — they control the mailbox test
only until the account they reset happens to be an admin's.

On success: new temp password → `update_password` → `must_reset_password = 1` →
mailed to the user. Returns nothing.

Audited, because a credential change that leaves no trace is not
reviewable: a `Comment` on the `User` naming the actor and the batch, plus a
`frappe.logger("lms.credentials")` line. `Version` will not capture it — passwords
are not tracked fields.

---

## 8. Chats

Native doctypes. Not Raven: `lms/raven_provider.py` bridges cohorts into Raven
channels, but `raven_integration` is an optional out-of-tree app that may not be
installed, and its channels are workspace-scoped rather than nested under a
batch. The Raven provider is **untouched** by this work — both can coexist.

### Shape

```
LMS Batch "March Cohort"
├── # announcements          staff post, everyone reads
├── # general                everyone            ← the migrated Discussions thread
│   ├── # python-basics      auto-created per course in the curriculum
│   └── # sql-fundamentals
└── # staff-room             moderators + instructors + evaluators
```

**Depth is capped at two.** A channel whose parent already has a parent is
rejected in `validate`. You asked for channels and sub-channels; unbounded
nesting makes every permission check and every unread rollup a recursive walk
for no product gain.

### Doctypes

**`LMS Chat Channel`** — `batch` (reqd) · `parent_channel` (nullable; set = it is
a sub-channel) · `title` · `description` · `channel_type` (Announcement /
Discussion / Course / Help) · `course` (set when `channel_type = Course`) ·
`audience` · `post_permission` (Everyone / Staff only) · `is_archived`.

**`LMS Chat Message`** — `channel` · `sender` · `content` · `reply_to` (threading
*within* a channel) · `attachment` · `edited_at` · `is_deleted` (soft — a
moderator deleting a message must not vaporise the replies under it).

**`LMS Chat Read State`** — `channel` · `user` · `last_read_at`. Created lazily on
first open. This carries unread badges **only**; it is not the access list.

### Access is derived, never synced

One function, `lms/lms/chat.py::can_access_channel(channel, user)`:

| Actor | Sees |
|---|---|
| System Manager | everything |
| moderator **of that batch** | every channel of that batch |
| instructor / evaluator derived onto that batch | `audience` ∈ {Everyone, Staff} |
| student enrolled in that batch | `audience` ∈ {Everyone, Students} |
| anyone else | nothing |

Nothing is written when a student enrols or a course is added — membership *is*
the roster query. A sync table would be a second source of truth that goes stale
the moment an enrollment is deleted directly, and stale chat membership means a
removed student keeps reading.

`is_archived` makes a channel read-only for everyone but a batch moderator.

### Seeding

On batch insert: `# announcements`, `# general`, `# staff-room`.
On `Batch Course` insert: a `Course` sub-channel under `# general`.
On `Batch Course` delete: the sub-channel is **archived, not deleted** —
dropping a course from a curriculum must not destroy the discussion that
happened in it.

### The admin view

Batch › Chats renders the tree with, per channel: audience, member count, message
count, last message and its author, unread count. That is the literal answer to
*"the admin can know what channels and sub-channels are there and what
discussion is going on"* — the tree is the answer to the first half, the last-message
column to the second.

---

## 9. Calendar

No new storage. Every source already exists; there is no batch-level *view* of
them, only the timetable grid buried in Settings.

`get_batch_calendar(batch, start, end)` unions, each row tagged with `kind` so
the grid colours and routes on it — the same contract
`lms.lms.student_api.get_calendar_events` already uses:

| `kind` | Source |
|---|---|
| `timetable` | `LMS Batch Timetable` child rows (lesson / quiz / assignment, with `milestone`) |
| `live_class` | `LMS Live Class` on `batch_name` |
| `evaluation` | `LMS Certificate Request` for batch members |
| `batch_start` / `batch_end` | the batch's own dates |
| `appointment` | `LMS Appointment` for staff of this batch |

Views: month · week · agenda. `MiniMonth.vue` in `pages/Student/components/`
generalises if it is lifted out of the `.learno` scope; if it does not come
cleanly, the admin calendar gets its own grid rather than a shared component
bent to two designs.

Read-only for students and derived staff. A batch moderator can create a live
class or timetable entry from the calendar — the same actions the Classes and
Settings tabs already expose, reached from where the schedule is visible.

---

## 10. Doctype changes, in full

**New**

| Doctype | Kind |
|---|---|
| `Batch Moderator` | child of `LMS Batch`; `moderator` field carries `search_index` (§2) |
| `LMS Batch Invite Link` | standalone |
| `LMS Chat Channel` | standalone |
| `LMS Chat Message` | standalone |
| `LMS Chat Read State` | standalone |

**Modified**

| Doctype | Change |
|---|---|
| `LMS Batch` | `+ moderators` (Table → `Batch Moderator`) |
| `User` | `+ must_reset_password` (Check) — custom field, in `lms/fixtures/custom_field.json` |

**No change**: `LMS Course`, `LMS Program`, `Course Instructor`, `Course Evaluator`,
`LMS Batch Enrollment`, `LMS Batch Timetable`, `LMS Live Class`. All derived
relations read what is already there.

---

## 11. Migration

Four patches, and the first is the one that needs your answer.

1. **Batch ownership backfill.** Every existing `LMS Batch` gets a `moderators`
   row. From `owner`? From `LMS Batch.instructors`? Or every current Moderator
   onto every batch, preserving today's behaviour and letting you narrow by hand?
   Getting this wrong locks people out of live cohorts. **Open question — §13.**
2. **Discussions → `# general`.** Seed the three default channels for every
   existing batch, then move existing `Discussion Topic` / `Discussion Reply`
   rows on `LMS Batch` into `LMS Chat Message` on that batch's `# general`,
   preserving author and timestamp. Course sub-channels seeded from existing
   `Batch Course` rows.
3. **`must_reset_password` custom field** — fixture, applies on migrate.
4. **`get_members` narrowing.** Ships *with* `get_batch_users`, never before it,
   or moderators lose user visibility in the window between the two.

---

## 12. Permission matrix

| Action | Super admin | Batch moderator | Instructor / Evaluator | Student |
|---|---|---|---|---|
| See a batch | all | own | staffed | enrolled |
| Edit batch settings | ✓ | own | — | — |
| Add / remove a moderator | ✓ | own | — | — |
| Remove the batch creator | ✓ | ✗ | — | — |
| Add / invite students | ✓ | own | — | — |
| Create invite link | ✓ | own | — | — |
| See roster (People) | ✓ | own | read-only | — |
| Re-issue student password | ✓ | own, student-role targets only | — | — |
| See site-wide user list | ✓ | — | — | — |
| Read `# staff-room` | ✓ | own | ✓ | — |
| Post in `# announcements` | ✓ | own | ✓ | — |
| Post in `# general` | ✓ | own | ✓ | ✓ |
| Archive / delete a channel | ✓ | own | — | — |
| Delete any message | ✓ | own | own message | own message |
| See batch calendar | ✓ | own | staffed | enrolled |
| Add a calendar entry | ✓ | own | — | — |

---

## 13. Open questions

1. **Ownership backfill** (§11.1) — what does an existing moderator own? Now
   load-bearing in a second way: whoever ends up as each batch's creator becomes
   an **unremovable** moderator on it (§2), and on imported batches `owner` is
   often `Administrator`.
2. **Program-level staff** (§2) — is a person ever attached to a program without
   being attached to one of its courses? If yes, `LMS Program` needs its own
   `instructors` / `evaluator` fields.
3. **Invite-link defaults** — expiry and `max_uses` for a freshly created link.
   A link pasted into a community group with no cap is a seat leak; a suggested
   default of 30 days / 100 uses is a guess until you say otherwise.
4. **Direct messages** — this defines *channels*. 1:1 chat between a student and
   an instructor is a different feature with a different privacy story, and is
   not in here.

## 14. Explicitly out of scope

Real-time delivery (v1 polls; websockets are a later swap behind the same
endpoints) · message search · reactions · file-sharing beyond a single
attachment per message · voice/video in chat · unbounded channel nesting ·
Raven bidirectional sync.
