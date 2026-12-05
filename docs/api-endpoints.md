# API reference

Base URL (development): `http://localhost:8000/api/` (the Vite dev server proxies `/api` so the browser uses `http://localhost:5173/api/`).

* **Auth:** `Authorization: Bearer <access token>` (SimpleJWT). Access tokens live 30 minutes, refresh tokens 7 days and are **rotated and blacklisted** on every refresh and on logout.
* **Access rules:** `Public` = no token, `Auth` = any signed-in user (all data is scoped to that user: other students' rows return **404**, other students' IDs in a body return **400**), `Admin` = `role == "admin"` (students get **403**).
* **Pagination:** every list endpoint returns `{count, next, previous, results}`. Default page size 20; use `?page=2` and `?page_size=` (max 200).
* **Errors:** every error has `detail` (readable summary). Validation errors (400) also have `errors` keyed by field:

```json
{
  "detail": "Validation failed. subject: This subject does not exist or is not yours.",
  "errors": { "subject": ["This subject does not exist or is not yours."] }
}
```

| Status | Meaning |
|---|---|
| 400 | Validation failed (see `errors`) |
| 401 | Missing / invalid / expired token, or bad login |
| 403 | Authenticated but not allowed (admin only, or a refresh token that is not yours) |
| 404 | Not found *or belongs to another student* |
| 409 | State conflict (completing a skipped session, skipping a completed one) |

## Health and authentication

| Method | Route | Access | Description |
|---|---|---|---|
| GET | `/health/` | Public | `{"status":"ok","database":"sqlite"}`; fails if the database is unreachable. |
| POST | `/auth/register/` | Public | Creates a **student** (a supplied `role` is ignored). Returns tokens + user. |
| POST | `/auth/login/` | Public | `{email, password}` -> `{access, refresh, user}`. |
| POST | `/auth/refresh/` | Public | `{refresh}` -> `{access, refresh}` (rotated; the old refresh token is blacklisted). |
| POST | `/auth/logout/` | Auth | `{refresh}` -> 204. Blacklists the token; repeating it is harmless; 403 if the token belongs to someone else. |
| GET / PATCH | `/auth/profile/` | Auth | Read / update `first_name`, `last_name`, `email`, `timezone` (IANA), `reminders_enabled`. `role` is read-only. |

```http
POST /api/auth/register/
{"email": "nia@example.com", "password": "Str0ng-pass-123", "first_name": "Nia", "timezone": "Asia/Kolkata", "role": "admin"}

201 Created
{"refresh": "...", "access": "...",
 "user": {"id": 14, "email": "nia@example.com", "role": "student", "timezone": "Asia/Kolkata", "...": "..."}}
```

```http
POST /api/auth/login/            {"email": "demo.student@example.com", "password": "DemoStudent#2026"}
200  {"refresh": "...", "access": "...", "user": {"id": 14, "role": "student", "timezone": "Asia/Kolkata", "...": "..."}}
401  {"detail": "Incorrect email or password."}
```

## Admin: users

| Method | Route | Access | Description |
|---|---|---|---|
| GET | `/admin/users/?role=&search=` | Admin | Paginated user list. |
| GET | `/admin/users/{id}/` | Admin | One user. |
| PATCH | `/admin/users/{id}/` | Admin | Change `role` (`student`/`admin`) or `is_active`. An admin cannot demote or deactivate themselves (400). |

## Syllabus, exams, availability (Auth, owner-scoped)

| Method | Route | Description |
|---|---|---|
| GET, POST | `/subjects/` | List / create. Fields: `name` (unique per student, case-insensitive), `color`, `description`. Response embeds `topics`, `exam`, `total_minutes`. |
| GET, PUT, PATCH, DELETE | `/subjects/{id}/` | Delete cascades to topics, exam and sessions. |
| POST | `/subjects/import-template/` | `{template: id}` creates a subject with topics from an active template. |
| GET, POST | `/topics/?subject=` | `subject` (must be yours), `name`, `difficulty` 1-5, `estimated_minutes` 5-6000, `notes`. |
| GET, PUT, PATCH, DELETE | `/topics/{id}/` | A topic cannot be moved to another subject. |
| GET, POST | `/exams/` | `{subject, date}`. One exam per subject (400 if it exists); a past date is rejected using the student's local date. Response includes `days_remaining`. |
| GET, PUT, PATCH, DELETE | `/exams/{id}/` | |
| GET, POST | `/availability/` | One row per weekday (`weekday` 0=Mon..6=Sun, `minutes` 0-1440). |
| PUT | `/availability/bulk/` | Body is a list `[{"weekday":0,"minutes":120}, ...]` (no duplicate weekdays); upserts and returns all rows. |
| GET, POST | `/blocked-dates/?date_from=&date_to=` | `{date, reason}`; unique per student. |
| GET, PATCH, DELETE | `/blocked-dates/{id}/` | |
| GET | `/templates/` | Active subject templates with topics (read-only). |

```http
POST /api/exams/   {"subject": 999999, "date": "2030-01-01"}
400  {"detail": "Validation failed. subject: This subject does not exist or is not yours.",
      "errors": {"subject": ["This subject does not exist or is not yours."]}}
```

```http
POST /api/exams/   {"subject": 17, "date": "2027-01-16"}
201  {"id": 17, "subject": 17, "date": "2027-01-16", "notes": "", "days_remaining": 42}
```

## Planner

| Method | Route | Description |
|---|---|---|
| POST | `/plan/generate/` | Regenerate all **future planned** sessions atomically. History (completed/skipped) is untouched. Idempotent: repeating it returns `"changed": false` and keeps session IDs. |
| GET | `/plan/summary/` | Last generation result (`generated_at`, `generation_count`, `summary`). `summary` is `null` before the first plan. |
| GET | `/plan/today/` | Today's tasks in the student's timezone. **Also reconciles missed sessions** (marks yesterday's untouched sessions missed, boosts topics, regenerates). |
| GET | `/sessions/?date=&date_from=&date_to=&status=&kind=&topic=` | Paginated sessions (use `page_size=200` for a week). |
| POST | `/sessions/{id}/complete/` | Idempotent for a completed session. 400 for a future date, 409 if the session was skipped/missed. |
| POST | `/sessions/{id}/skip/` | Marks skipped, boosts the topic once, regenerates the remaining plan. Repeating returns `"replanned": false` and does not boost again. 409 if completed. |

```http
POST /api/plan/generate/
200 {
  "has_shortfall": true,
  "total_capacity_minutes": 300, "total_scheduled_minutes": 300,
  "total_unscheduled_minutes": 400, "total_revision_missing_minutes": 140,
  "warnings": [],
  "subjects": [{
    "subject_id": 14, "name": "Big", "exam_date": "2026-12-08",
    "required_minutes": 400, "scheduled_minutes": 180, "unscheduled_minutes": 220,
    "revision_target": 80, "revision_scheduled": 0, "revision_missing": 80,
    "reason": "insufficient_capacity",
    "topics": [{"topic_id": 41, "name": "Big topic", "unscheduled_minutes": 220}]}],
  "generated_for": "2026-12-05", "sessions_created": 5, "sessions_kept": 0, "sessions_removed": 0, "changed": true,
  "generated_at": "2026-12-05T06:35:00.801758+00:00"
}
```

```http
GET /api/plan/today/
200 {"date": "2026-12-05", "timezone": "Asia/Kolkata",
     "reconciled": {"missed_sessions": 0, "replanned": false},
     "sessions": [{"id": 98, "topic": 42, "topic_name": "Graphs and Traversals", "subject_name": "Data Structures",
                   "date": "2026-12-05", "minutes": 90, "kind": "study", "status": "planned", "skip_source": "", "completed_at": null}],
     "planned_minutes": 180, "completed_minutes": 0, "has_plan": true, "summary": {"...": "..."}}
```

```http
POST /api/sessions/98/skip/
200 {"session": {"id": 98, "status": "skipped", "skip_source": "user", "...": "..."}, "replanned": true,
     "plan": {"sessions_created": 9, "sessions_removed": 6, "changed": true, "...": "..."}}
POST /api/sessions/98/complete/   (after skipping)
409 {"detail": "This session was skipped or missed, so it can no longer be completed. Generate a new plan to reschedule it."}
```

## Quizzes and mastery (Auth)

| Method | Route | Description |
|---|---|---|
| GET | `/quizzes/?topic=` | Quizzes available for a topic of yours (shared bank quizzes with the same topic name + your private ones). **No answer keys.** |
| GET | `/quizzes/{id}/` | Quiz with `questions: [{id, text, choices}]`. |
| POST | `/topics/{id}/quiz/` | `{source: "auto"\|"bank"\|"ai"\|"rules"}`. Returns `{quiz, generation: {requested, source, fallback_reason}}`. `fallback_reason` is `no_key`, `timeout`, `provider_error` or `invalid_output` when AI was requested but rules were used. |
| GET | `/topics/{id}/tip/` | `{tip, source, fallback_reason}` - AI tip when configured, else an offline tip. |
| POST | `/quizzes/{id}/submit/` | `{topic, answers: [{question, selected}]}`. Scored on the server. Unanswered = wrong. Returns the attempt **with** answer key and explanations, the updated mastery and an `adaptation` block. |
| GET | `/attempts/?topic=` | Own attempt history (newest first). |
| GET | `/attempts/{id}/` | Attempt with per-question review. |
| GET | `/mastery/` | Own topic mastery rows. |

```http
POST /api/quizzes/12/submit/
{"topic": 40, "answers": [{"question": 61, "selected": 0}, {"question": 62, "selected": 2}, {"question": 63, "selected": null}]}

201 {"attempt": {"id": 7, "correct_count": 1, "total_questions": 3, "score_percent": 33.33, "low_score": true,
                 "answers": [{"question_text": "...", "choices": ["..."], "selected_index": 0, "correct_index": 0,
                              "explanation": "...", "is_correct": true}]},
     "mastery": {"mastery": 33.3, "priority_boost": 1},
     "adaptation": {"low_score": true, "threshold_percent": 60, "replanned": true,
                    "plan": {"sessions_created": 6, "sessions_removed": 4, "sessions_kept": 20, "changed": true, "has_shortfall": false},
                    "message": "Score below 60%: this topic was boosted and your remaining timetable was re-planned."}}
```

A score of exactly 60% returns `"low_score": false, "replanned": false`.

## Dashboard

| Method | Route | Description |
|---|---|---|
| GET | `/dashboard/?weeks=8` | `completion_percent`, `covered_minutes`, `streak_days`, `total_completed_hours`, `weekly_hours[]`, `quiz_trend[]`, `average_quiz_score`, `mastery[]`, `upcoming_exams[]`, `today_tasks`. Empty accounts get zeros / empty lists (and `null` percentages), never errors. |

## Admin: templates and question bank

| Method | Route | Access | Description |
|---|---|---|---|
| GET, POST | `/admin/templates/` | Admin | Template with nested `topics: [{name, difficulty, estimated_minutes, notes}]`. |
| GET, PUT, PATCH, DELETE | `/admin/templates/{id}/` | Admin | Supplying `topics` replaces them all. |
| GET, POST | `/admin/quizzes/` | Admin | Shared quizzes: `{title, topic_key, is_active}`. `topic_key` is lower-cased and matched to student topic names. |
| GET, PUT, PATCH, DELETE | `/admin/quizzes/{id}/` | Admin | |
| GET, POST | `/admin/questions/?quiz=` | Admin | `{quiz, text, choices[2-6], correct_index, explanation}`; duplicate choices and out-of-range `correct_index` are rejected. Responses **include** `correct_index`. |
| GET, PUT, PATCH, DELETE | `/admin/questions/{id}/` | Admin | |

Students calling any `/admin/...` route receive `403 {"detail": "Administrator access is required for this action."}`; anonymous callers receive 401.
