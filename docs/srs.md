# Software Requirements Specification: AI Study Planner

## 1. Introduction

### 1.1 Purpose
This document specifies the requirements of **AI Study Planner**, a web application that builds a daily study timetable from a student's subjects, syllabus, exam dates and available time, and adapts that timetable when the student misses a session or scores poorly on a quiz.

### 1.2 Scope
Two roles use the system: **students** (plan, study, take quizzes, track progress) and **administrators** (manage users, syllabus templates and the shared quiz question bank). An optional integration with the Anthropic API can supply quiz questions and study tips; the whole product works without it.

### 1.3 Definitions
| Term | Meaning |
|---|---|
| Session | A scheduled block of study or revision time (`planned`, `completed`, `skipped`). |
| Local day | A calendar day in the student's own timezone. |
| Missed session | A `planned` session dated before the student's local today, or one the student skipped. |
| Boost | A per-topic priority level (0-5) raised by low quiz scores and misses. |
| Shortfall | Study or revision minutes that could not be scheduled before an exam. |

### 1.4 Technology
Django + Django REST Framework + SimpleJWT (SQLite by default, PostgreSQL-ready); React + Vite + React Router + Axios + Tailwind CSS + Recharts + Motion + Lenis; optional Anthropic API called only from the backend.

## 2. Overall description

* **Users:** students (self-registered) and administrators (created by an admin, `seed_demo`, or `createsuperuser`).
* **Operating environment:** any modern evergreen browser; Python 3.11+ and Node 20+ on the server/dev machine.
* **Constraints:** public registration can never create an admin; AI keys never leave the backend; all durations are integer minutes.
* **Assumptions:** the student sets a valid IANA timezone (the browser's is pre-filled at registration).

## 3. Functional requirements

### 3.1 Accounts and access
| ID | Requirement |
|---|---|
| FR-1 | A visitor can register with email, password (validated by Django's password validators) and optional name/timezone. Registration always creates a student. |
| FR-2 | A user can sign in with email + password and receives an access/refresh JWT pair. |
| FR-3 | The client refreshes the access token transparently; refresh tokens rotate and the old one is blacklisted. |
| FR-4 | Logout revokes the refresh token on the server and clears client authentication state. |
| FR-5 | A user can view and edit their profile (name, email, timezone, reminder preference) but not their role. |
| FR-6 | Only an administrator can change another user's role or active status, and cannot demote or deactivate themselves. |
| FR-7 | Unauthenticated requests to protected routes return 401; students calling admin routes receive 403. Front-end routes are guarded accordingly. |

### 3.2 Syllabus, exams, availability
| ID | Requirement |
|---|---|
| FR-8 | A student can create, view, edit and delete subjects and their topics. A topic has a name, difficulty 1-5, estimated duration in minutes (5-6000) and optional notes. |
| FR-9 | A student can set at most one exam date per subject; past dates are rejected; a countdown is shown using the student's local date. |
| FR-10 | A student can set available study minutes for each weekday and block individual dates. |
| FR-11 | A student can import a subject (with topics) from an administrator-published template. |
| FR-12 | Every read, write and related-ID reference is limited to the signed-in student's own records. |

### 3.3 Planner and timetable
| ID | Requirement |
|---|---|
| FR-13 | The scheduler allocates each topic's remaining time across available dates strictly before its subject's exam date, excluding blocked dates, respecting time already used today and never exceeding a day's total capacity across subjects. |
| FR-14 | Topics are prioritised by exam proximity, difficulty and weakness using a documented formula with deterministic tie-breaking (see 5.1). |
| FR-15 | Revision time is reserved before each exam when capacity permits. |
| FR-16 | When demand exceeds capacity, the response and UI show unscheduled minutes (per subject and topic) and missing revision time. |
| FR-17 | Regeneration preserves completed and skipped history, replaces only future planned sessions atomically, and is safe to repeat and to run concurrently. |
| FR-18 | Only completed *study* sessions count toward covered topic minutes. |
| FR-19 | The UI shows today's tasks with complete and skip actions, a weekly calendar, and a plan generation action. |

### 3.4 Quizzes and adaptation
| ID | Requirement |
|---|---|
| FR-20 | Administrators author multiple-choice quizzes and questions; students take quizzes by topic. |
| FR-21 | Scoring happens on the server; answer keys are never returned before submission. |
| FR-22 | Attempt history, per-question review and topic mastery are stored. |
| FR-23 | A score strictly below 60% raises the topic's boost and regenerates the remaining plan; exactly 60% does not. |
| FR-24 | An explicit skip, or an untouched session from a previous local day, is a missed session: unfinished study is carried forward, the topic is boosted once, and the remaining plan is regenerated. |
| FR-25 | Missed sessions are processed when the planner is opened and by an idempotent management command. |
| FR-26 | Quiz questions and study tips may come from Anthropic. Output is validated before saving. Missing credentials, timeouts, provider errors and invalid output fall back to rule-based questions built from the syllabus; a seeded question bank supports the offline demo. |

### 3.5 Dashboard, reminders, administration
| ID | Requirement |
|---|---|
| FR-27 | A dashboard shows completion %, current streak, completed hours per week, quiz score trend and topic mastery, with empty states. |
| FR-28 | A management command emails each student the tasks of their local day (console backend in development) and does not send twice for the same date. |
| FR-29 | Django admin and a React admin area allow administrators to manage users, subject templates and quiz questions. |
| FR-30 | An idempotent `seed_demo` command creates demo accounts and data for development only. |

## 4. Non-functional requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-1 | Security | Passwords hashed (Django PBKDF2); JWT access tokens expire in 30 minutes; refresh tokens rotate and are blacklisted; secrets come from environment variables; the Anthropic key is only used server-side. |
| NFR-2 | Security | Object-level authorisation on every endpoint; other students' resources are indistinguishable from missing ones (404). |
| NFR-3 | Integrity | Database constraints enforce uniqueness, difficulty 1-5, weekday 0-6 and other invariants; plan generation is transactional and serialised per student. |
| NFR-4 | Reliability | The full demo works without internet or an AI key; AI failures never break quiz creation. |
| NFR-5 | Performance | Plan generation for a typical syllabus (tens of topics, a year horizon) completes in well under a second; list endpoints are paginated. |
| NFR-6 | Usability | Responsive layout from 360 px phones to desktops; loading, empty and error states on every data screen; actionable validation messages. |
| NFR-7 | Accessibility | Keyboard-operable navigation, calendars and dialogs with visible focus; labelled form fields; colour contrast of at least WCAG AA for text; charts have text alternatives. |
| NFR-8 | Motion | Animations respect `prefers-reduced-motion`; native scrolling is preserved in dialogs, forms and nested scroll areas; touch scrolling is native. |
| NFR-9 | Maintainability | Backend organised by domain (`accounts`, `planner`, `quizzes`, `analytics`); the scheduler is a pure, unit-tested module with no database access. |
| NFR-10 | Portability | SQLite for development; PostgreSQL via environment variables; Python and Node dependencies pinned by `requirements.txt` and `package-lock.json`. |
| NFR-11 | Time handling | All durations are integer minutes; every calendar boundary uses the student's IANA timezone. |

## 5. Algorithms and metric definitions

### 5.1 Scheduling rules
* **Capacity** of a day = 0 if blocked, else the weekday's minutes, minus completed minutes already on that day, minus minutes the student skipped today.
* **Eligible days** for a subject: `today <= day < exam date`. Subjects without a future exam date are not scheduled and are reported (`no_exam_date`, `exam_passed`).
* **Topic workload** = `estimated + remedial - completed study minutes` (not below 0), where `remedial = round5(estimated x 20% x min(boost, 3))`.
* **Priority score** = `40 x urgency + 25 x difficulty + 35 x weakness`, with `urgency = 1 / (1 + days_left / 7)`, `difficulty = difficulty / 5` and `weakness = min(1, (100 - mastery) / 100 + 0.15 x boost)` (0 before the first quiz). Ties: earlier exam, higher difficulty, lower topic id.
* **Revision reserve** per subject = 20% of its total estimated minutes, between 30 and 180 minutes (rounded to 5), placed on the last days before the exam (at most 45 minutes per day first). If study cannot otherwise fit, reserved revision is released to study and reported as missing.
* **Allocation** goes day by day, filling free capacity with the best topic; subjects whose remaining work is at least their remaining capacity are *critical* and go first. A topic gets at most 90 minutes a day unless nothing else is left to schedule.

### 5.2 Dashboard metrics
| Metric | Definition |
|---|---|
| Completion % | Sum over topics of `min(completed study minutes, estimated minutes)` divided by total estimated minutes, x 100. `null` with no topics. |
| Current streak | Number of consecutive local days, ending today (or yesterday if nothing is completed yet today), with at least one completed session (by `completed_at` in the student's timezone). |
| Weekly hours | Completed session minutes per Monday-start week for the last N weeks (default 8), in hours. Includes revision time because it is real study effort. |
| Quiz score trend | Score % of the student's last 20 attempts, oldest first. |
| Average quiz score | Mean of those scores; `null` with no attempts. |
| Topic mastery | `0.6 x latest score + 0.4 x previous mastery` (the first attempt sets it); topics never quizzed show no value rather than 0. |

### 5.3 Adaptation rules
* Low score: `correct x 100 < 60 x total` (integer comparison, so 3 of 5 is **not** low). Effects: boost +1 (max 5) and plan regeneration.
* Strong score: `correct x 100 >= 80 x total` releases one boost level.
* Missed session (skip or expired): topic boost +1 once per processing run; the missed minutes return to the unscheduled pool and are rescheduled by the regeneration.

## 6. External interfaces
* **REST API:** see `docs/api-endpoints.md`.
* **Anthropic Messages API:** called from `backend/quizzes/ai.py` with `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` and a timeout (`ANTHROPIC_TIMEOUT_SECONDS`).
* **Email:** Django `EMAIL_BACKEND` (console by default).
