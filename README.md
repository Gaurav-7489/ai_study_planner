# AI Study Planner

A full-stack web application (BCA final-year project). A student enters subjects, syllabus, exam dates and available study hours; the app generates a daily timetable, tracks progress through study sessions and quizzes, and **automatically adapts the remaining schedule** when a session is missed or a quiz score falls below 60%.

* **Backend:** Django 5.2, Django REST Framework, SimpleJWT (rotating, blacklisted refresh tokens)
* **Database:** SQLite by default; PostgreSQL via environment variables (driver included)
* **Frontend:** React 19 + Vite, React Router, Axios, Tailwind CSS 4, Recharts, Motion (`motion/react`), Lenis
* **Optional AI:** Anthropic API, called **only from the backend**. The full demo works without a key.

```
backend/    Django project (config/) and apps: accounts, planner, quizzes, analytics
frontend/   React + Vite single-page app
docs/       srs.md, er-diagram.md, data-flow-diagrams.md, api-endpoints.md, test-cases.md, user-manual.md
e2e/        Playwright end-to-end script (full-flow.cjs)
```

## Prerequisites

| Tool | Version |
|---|---|
| Python | 3.11 or newer (developed on 3.13) |
| Node.js / npm | 20 or newer (developed on Node 22) |
| PostgreSQL | optional (14+) |
| Playwright | optional, only for `e2e/full-flow.cjs` |

## 1. Backend setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # optional: defaults work for local development
python manage.py migrate
python manage.py seed_demo         # demo student + admin, 4 subjects, quizzes, a generated plan
python manage.py runserver 8000
```

The API is now at <http://localhost:8000/api/> (health check: <http://localhost:8000/api/health/>) and the Django admin at <http://localhost:8000/admin/>.

## 2. Frontend setup

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The dev server proxies `/api` to `http://127.0.0.1:8000` (override with `VITE_BACKEND_URL`; set `VITE_API_URL` to call a different API origin directly).

Other frontend commands:

```bash
npm run lint      # oxlint
npm run build     # production build in frontend/dist
npm run preview   # serve the production build
```

## 3. Demo accounts (development only)

Created by `python manage.py seed_demo` (idempotent; add `--reset` to rebuild the demo student). The command refuses to run when `DJANGO_DEBUG=False`.

| Role | Email | Password |
|---|---|---|
| Student | `demo.student@example.com` | `DemoStudent#2026` |
| Admin | `admin@example.com` | `DemoAdmin#2026` (also works at `/admin/`) |

These credentials are public, for local development only. To create a real admin without the demo data run `python manage.py createsuperuser` (superusers are always admins).

## 4. Tests

```bash
cd backend && source .venv/bin/activate
python manage.py test                    # full backend suite
python manage.py test planner.tests.test_scheduler -v 2   # just the scheduler unit tests
```

End-to-end (requires both servers running, a seeded database and Playwright):

```bash
node e2e/full-flow.cjs
```

The suite lists are described in `docs/test-cases.md`.

## 5. Environment variables (`backend/.env`)

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_DEBUG` | `True` | Development mode. When false, `DJANGO_SECRET_KEY` is mandatory. |
| `DJANGO_SECRET_KEY` | dev-only key in debug | Signing key. **Never commit a real one.** |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Comma separated. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins. |
| `DB_ENGINE` | `sqlite` | `sqlite` or `postgres`. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | see `.env.example` | PostgreSQL connection. |
| `ANTHROPIC_API_KEY` | empty | Enables AI quizzes/tips. Empty = offline mode. |
| `ANTHROPIC_MODEL` | `claude-haiku-4-5` | Model used for generation. |
| `ANTHROPIC_TIMEOUT_SECONDS` | `15` | Provider timeout before falling back to offline rules. |
| `EMAIL_BACKEND` | console backend | Reminder emails print to the terminal by default. |
| `DEFAULT_FROM_EMAIL` | `AI Study Planner <noreply@studyplanner.local>` | Sender. |

## 6. PostgreSQL

```bash
createdb ai_study_planner            # or use your preferred tool
```

In `backend/.env`:

```
DB_ENGINE=postgres
DB_NAME=ai_study_planner
DB_USER=postgres
DB_PASSWORD=your-password
DB_HOST=localhost
DB_PORT=5432
```

Then `python manage.py migrate && python manage.py seed_demo`. `psycopg2-binary` is already in `requirements.txt`. Plan generation takes a row lock on the student (`SELECT ... FOR UPDATE`) so overlapping requests queue up; on SQLite the same guarantee comes from `BEGIN IMMEDIATE`.

## 7. Optional: Anthropic

1. Put your key in `backend/.env`: `ANTHROPIC_API_KEY=...` (optionally `ANTHROPIC_MODEL=...`). Restart the backend.
2. In **Quizzes**, press **AI quiz** on a topic or **Tip**. Questions are validated (shape, 2-6 distinct choices, a valid answer index) before they are saved.
3. If the key is missing, the request times out, the provider errors, or the output is invalid, the app silently falls back to **rule-based questions built from the topic notes**, and tells the student why. Nothing in the browser ever sees the key.

## 8. Scheduling the management commands

Both commands are idempotent and safe to run as often as you like.

| Command | Purpose | Suggested schedule |
|---|---|---|
| `python manage.py process_missed_sessions` | Marks yesterday's untouched sessions missed (per student's local day), boosts topics, re-plans. Also happens automatically when a student opens the planner. | hourly |
| `python manage.py send_reminders` | Emails each student today's tasks (local day); sends once per student per date. `--date YYYY-MM-DD`, `--user`, `--force` available. | hourly (each student gets it when tasks exist for their local day) or once each morning |

Example crontab (Linux/macOS):

```cron
5 * * * *  cd /path/to/backend && .venv/bin/python manage.py process_missed_sessions
10 * * * * cd /path/to/backend && .venv/bin/python manage.py send_reminders
```

On Windows use Task Scheduler with the same commands. In development the email is printed in the terminal that runs the command (console backend).

## 9. Demo walkthrough

1. Start both servers and sign in as `demo.student@example.com`.
2. **Dashboard** is mostly empty (no fake data). Open **Planner**: today's tasks are already generated by the seed.
3. Press **✓ Complete** on one task, **Skip** on another. The notice says the work was carried forward and the timetable re-planned; the skipped topic now has extra priority.
4. **Quizzes → Take quiz** on *Stacks and Queues* (shared bank). Pick wrong answers to score below 60%: the result says "Your plan has been adapted"; the Planner shows more time for that topic. A score of exactly 60% changes nothing.
5. Press **AI quiz** without a key to see the offline fallback notice.
6. **Dashboard** now shows completion %, a 1-day streak, hours by week, quiz trend and topic mastery.
7. **Syllabus & setup:** add a blocked date or shorten availability, return to **Planner** and press **Regenerate plan**; if time is too short an amber **Schedule shortfall** card lists what is missing.
8. Sign out, sign in as `admin@example.com`: **Admin** manages users, subject templates and quiz questions. A student visiting `/admin` is redirected, and `/api/admin/...` returns 403.
9. In the backend terminal run `python manage.py send_reminders --user demo.student@example.com --date YYYY-MM-DD --force` to see the reminder email printed.

## 10. Key design decisions

* **Scheduler** (`backend/planner/scheduler.py`) is a pure function (no ORM): priority formula, revision reservation and shortfall rules are documented in its docstring and in `docs/srs.md`. `backend/planner/planning.py` wraps it in a locked transaction, keeps unchanged future sessions (stable IDs) and never edits completed/skipped history.
* **Student timezone** defines every calendar boundary ("today", missed sessions, reminders, streaks).
* **Answer keys** stay on the server until a quiz is submitted; scoring is server-side with exact integer comparison for the 60% rule.
* **Metrics** (completion %, streak, weekly hours, quiz trend, mastery) are defined in `docs/srs.md` section 5.2.

## 11. Motion and third-party code

Animations (spring navigation indicator, route entrances, calendar selection ring, count-up and progress reveals) are **original implementations** with `motion/react`; Lenis provides smooth scrolling and is disabled under `prefers-reduced-motion`. Dialogs and nested scroll areas use `data-lenis-prevent` to keep native scrolling; touch scrolling is native. The two reference sites (skiper-ui.com and 21st.dev) could not be reached from the build environment, so **no component code from them is used** and nothing needs attribution. If you later reuse code from either, check its license and add attribution here.

## 12. Documentation

* `docs/srs.md` - requirements and metric definitions
* `docs/er-diagram.md` - Mermaid ER diagram matching the models
* `docs/data-flow-diagrams.md` - context and Level 1 DFDs
* `docs/api-endpoints.md` - routes, access rules, examples
* `docs/test-cases.md` - test table with inputs, expected and observed results
* `docs/user-manual.md` - step-by-step guide with screenshot placeholders
