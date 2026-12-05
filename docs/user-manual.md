# User manual

> Screenshots: every `[Screenshot N: ...]` marker below is a labelled placeholder. Replace it with an image captured from the running app (the end-to-end script writes suggested captures to `e2e/screenshots/`).

## 1. Getting started

### 1.1 Create an account
1. Open the app (`http://localhost:5173`) and choose **Create an account**.
2. Enter your name, email, a password (8+ characters, not too common) and your timezone. The timezone decides when your study day starts and ends.
3. Press **Create account**. You land on **Syllabus & setup**.

`[Screenshot 1: Register screen]`

### 1.2 Sign in and out
* **Sign in** with your email and password. Wrong credentials show "Incorrect email or password."
* **Sign out** is at the bottom of the sidebar. It revokes your session on the server. On a phone, open the menu (☰) first.

`[Screenshot 2: Sign-in screen]`

## 2. Set up your syllabus

Open **Syllabus & setup**. The progress card shows what is still missing (subject, topics, exam date, weekly hours).

### 2.1 Subjects and topics
1. Press **+ New subject**, type a name, pick a colour, **Save subject**. (Or **Import from template** to copy a ready-made syllabus.)
2. In the subject card press **+ Add topic**. Enter a name, a **difficulty** (1 very easy - 5 very hard) and an **estimated time** in minutes.
3. Optional: write lines like `Stack: a last-in first-out structure` in the notes. They become offline quiz questions.
4. Use **Edit** / **Delete** on a topic or subject at any time.

`[Screenshot 3: Subject card with topics and exam date]`

### 2.2 Exam dates
In each subject card choose the **Exam date** and press **Set exam date**. A badge shows the countdown ("In 21 days"). Only one exam date per subject; past dates are rejected.

### 2.3 Weekly availability
Open the **Weekly availability** tab, enter the hours you can study on each weekday (0 for rest days) and **Save availability**.

`[Screenshot 4: Weekly availability]`

### 2.4 Blocked dates
Open **Blocked dates**. Click a day on the calendar to block it (optionally type a reason first); click it again to free it. Blocked days get no sessions.

`[Screenshot 5: Blocked dates calendar]`

## 3. Generate and follow your plan

Open **Planner**.
1. Press **Generate my plan**. The app schedules study and revision before each exam.
2. **Today's tasks** lists today's sessions. Press **✓ Complete** when done, or **Skip** if you cannot. A skip carries the work forward, boosts the topic and re-plans the remaining days; a notice tells you how many sessions changed.
3. The **weekly calendar** shows each day's sessions as colour dots. Use ‹ › to change week and click a day for details.
4. If you left sessions untouched yesterday they are marked **Missed** when you open the planner, and the plan is regenerated automatically.
5. Press **Regenerate plan** after changing availability, blocked dates, topics or exams. Your completed and skipped history is kept.

### 3.1 Schedule shortfall
If you do not have enough time, an amber **Schedule shortfall** card lists, per subject, the minutes needed, scheduled, unscheduled and the revision time that could not be kept. To fix it: add study hours, unblock dates, trim topic estimates or move an exam, then regenerate.

`[Screenshot 6: Planner with today's tasks and weekly calendar]`
`[Screenshot 7: Schedule shortfall card]`

## 4. Quizzes

1. Open **Quizzes**, find a topic and press **Take quiz** (shared question bank, or offline questions built from your notes). **AI quiz** asks the AI for questions; if AI is unavailable you are told and offline questions are used.
2. Answer and press **Submit answers** (unanswered questions count as wrong).
3. The result page shows your score, the correct answers and explanations. **Below 60%** boosts the topic and re-plans your timetable; **60% or above** leaves it unchanged.
4. **Tip** shows a short study tip. **Attempt history** lets you review past attempts.

`[Screenshot 8: Quiz in progress]`
`[Screenshot 9: Result with "Your plan has been adapted"]`

## 5. Dashboard

The **Dashboard** shows:
* **Syllabus completed** - share of estimated study time you have completed.
* **Current streak** - consecutive days with at least one completed session.
* **Completed study hours by week**, **Quiz score trend** (dashed line = 60%) and **Topic mastery**.
* **Upcoming exams** with countdown badges.

Empty charts explain what to do to fill them.

`[Screenshot 10: Dashboard]`

## 6. Profile and reminders
**Profile** lets you change your name, email and timezone and turn the daily task email on or off. (Administrators schedule `send_reminders`; in development the email prints in the backend terminal.)

## 7. Administrator guide

Sign in with an admin account (see the README for the demo admin). The **Admin** item appears in the sidebar.

* **Users** - search by email, change a user's **Role** or **Deactivate/Activate** them. You cannot demote or deactivate yourself.
* **Subject templates** - **+ New template**, add topics (name, difficulty, minutes) and tick *Visible to students*. Students import templates from Setup.
* **Quizzes & questions** - create a quiz for a topic name (case-insensitive match with students' topics), select it, then **+ Add question** with 2-6 choices, mark the correct one and add an explanation. Invalid questions (duplicate choices, no correct answer) are rejected with a message.
* The Django admin site at `http://localhost:8000/admin/` offers the same resources.

`[Screenshot 11: Admin users]`
`[Screenshot 12: Admin quiz question editor]`

## 8. Troubleshooting
| Symptom | Fix |
|---|---|
| "Cannot reach the server" | Start the backend: `python manage.py runserver`. |
| "Nothing can be scheduled" warning | Add weekly hours and future exam dates in Setup. |
| A subject is missing from the plan | It has no future exam date (see the shortfall card). |
| AI quiz says offline questions were used | `ANTHROPIC_API_KEY` is not set or the provider failed; this is expected offline. |
