# Entity-relationship diagram

This diagram matches the Django models in `backend/*/models.py`. Primary keys are `id` (BigAutoField) unless noted.

```mermaid
erDiagram
    USER ||--o{ SUBJECT : owns
    USER ||--o{ AVAILABILITY : "weekly hours"
    USER ||--o{ BLOCKED_DATE : blocks
    USER ||--o{ STUDY_SESSION : "is scheduled"
    USER ||--o| PLAN_SUMMARY : "latest plan"
    USER ||--o{ QUIZ_ATTEMPT : takes
    USER ||--o{ TOPIC_MASTERY : has
    USER ||--o{ QUIZ : "owns private quizzes"
    USER ||--o{ REMINDER_LOG : "was reminded"
    SUBJECT ||--o{ TOPIC : contains
    SUBJECT ||--o| EXAM : "has one"
    TOPIC ||--o{ STUDY_SESSION : "studied in"
    TOPIC ||--o{ TOPIC_MASTERY : "measured by"
    TOPIC ||--o{ QUIZ_ATTEMPT : "tested by"
    TOPIC ||--o{ QUIZ : "private quiz for"
    QUIZ ||--o{ QUESTION : contains
    QUIZ ||--o{ QUIZ_ATTEMPT : "attempted as"
    QUIZ_ATTEMPT ||--o{ ATTEMPT_ANSWER : records
    QUESTION |o--o{ ATTEMPT_ANSWER : "answered as"
    SUBJECT_TEMPLATE ||--o{ TEMPLATE_TOPIC : contains

    USER {
        string username
        string email "unique, case-insensitive"
        string password "hashed"
        string first_name
        string last_name
        string role "student | admin"
        string timezone "IANA name, default UTC"
        bool reminders_enabled
        bool is_active
        bool is_staff "synced from role"
    }
    SUBJECT {
        int user_id FK
        string name "unique per user, case-insensitive"
        string color "hex"
        text description
    }
    TOPIC {
        int subject_id FK
        string name "unique per subject, case-insensitive"
        smallint difficulty "1-5 (check constraint)"
        int estimated_minutes "5-6000"
        text notes "syllabus notes, feeds offline quizzes"
        int position
    }
    EXAM {
        int subject_id FK "one-to-one"
        date date "indexed"
        string notes
    }
    AVAILABILITY {
        int user_id FK
        smallint weekday "0=Mon..6=Sun, unique per user"
        int minutes "0-1440"
    }
    BLOCKED_DATE {
        int user_id FK
        date date "unique per user"
        string reason
    }
    STUDY_SESSION {
        int user_id FK
        int topic_id FK
        date date "student-local calendar day"
        int minutes "integer minutes, > 0"
        string kind "study | revision"
        string status "planned | completed | skipped"
        string skip_source "user | expired | blank"
        datetime completed_at
    }
    PLAN_SUMMARY {
        int user_id FK "one-to-one"
        datetime generated_at
        int generation_count
        json data "totals, per-subject shortfall, warnings"
    }
    SUBJECT_TEMPLATE {
        string name "unique"
        text description
        string color
        bool is_active
        int created_by_id FK
    }
    TEMPLATE_TOPIC {
        int template_id FK
        string name "unique per template"
        smallint difficulty
        int estimated_minutes
        text notes
        int position
    }
    QUIZ {
        string title
        string topic_key "lower-case topic name, indexed"
        int owner_id FK "NULL = shared question bank"
        int topic_id FK "private quizzes only"
        string source "bank | ai | rules"
        bool is_active
        int created_by_id FK
    }
    QUESTION {
        int quiz_id FK
        string text
        json choices "2-6 strings"
        smallint correct_index "never sent before submission"
        string explanation
        int position
    }
    QUIZ_ATTEMPT {
        int user_id FK
        int quiz_id FK "SET NULL if quiz deleted"
        int topic_id FK
        int total_questions
        int correct_count "<= total (check)"
        decimal score_percent
        bool low_score "score < 60%"
        datetime submitted_at
    }
    ATTEMPT_ANSWER {
        int attempt_id FK
        int question_id FK "SET NULL if question deleted"
        string question_text "snapshot"
        json choices "snapshot"
        smallint selected_index "NULL = unanswered"
        smallint correct_index "snapshot"
        bool is_correct
    }
    TOPIC_MASTERY {
        int user_id FK
        int topic_id FK "unique with user"
        float mastery "0-100, NULL until first quiz"
        smallint priority_boost "0-5"
        int attempts
        decimal last_score
        datetime last_attempt_at
    }
    REMINDER_LOG {
        int user_id FK
        date date "unique with user"
        int task_count
        datetime sent_at
    }
```

## Model notes

| Model (requested name) | Table / class | Purpose |
|---|---|---|
| User / Profile | `accounts.User` | One table holds credentials and the student profile (role, timezone, reminder preference). |
| Subject | `planner.Subject` | A course a student studies. |
| Topic | `planner.Topic` | Syllabus item with difficulty (1-5), estimated minutes and notes. |
| Exam | `planner.Exam` | Exactly one exam date per subject (`OneToOneField`). |
| Availability | `planner.Availability` | Study minutes for each weekday (7 rows per student). |
| StudySession | `planner.StudySession` | A scheduled block: `planned`, `completed` or `skipped` (`skip_source` records whether the student skipped it or it expired). |
| Quiz | `quizzes.Quiz` | Shared question-bank quiz (`owner` NULL) or a private AI/rule-generated quiz for one student. |
| Question | `quizzes.Question` | Multiple-choice question with an answer key kept server-side. |
| QuizAttempt | `quizzes.QuizAttempt` | A scored submission; drives the history and the dashboard trend. |
| TopicMastery | `quizzes.TopicMastery` | Per-student mastery % and scheduling `priority_boost` for a topic. |

### Additional (supporting) models

| Model | Why it exists |
|---|---|
| `planner.BlockedDate` | Individual dates the student cannot study (unique per user and date). |
| `planner.PlanSummary` | Stores the last generation result, including the **shortfall breakdown**, so the UI can show it after a reload. |
| `planner.SubjectTemplate`, `planner.TemplateTopic` | Admin-managed syllabus templates that students can import. |
| `quizzes.AttemptAnswer` | The individual answers of an attempt, with snapshots of the question and key so history survives later edits or deletions. |
| `analytics.ReminderLog` | Makes the reminder command idempotent per student per local date. |

### Constraints and indexes (selected)

* Case-insensitive uniqueness: user email, subject name per user, topic name per subject, template topic name per template.
* Check constraints: topic difficulty 1-5, minutes >= 5, availability weekday 0-6 and minutes <= 1440, session minutes >= 1, mastery boost <= 5, attempt `correct_count <= total_questions`.
* Indexes for common queries: `(user, date)` and `(user, status, date)` on sessions, `(topic, status)` on sessions, `Exam.date`, `(topic_key, is_active)` on quizzes, `(user, -submitted_at)` on attempts, `(user, priority_boost)` on mastery.
