# Data flow diagrams

## Context diagram (Level 0)

```mermaid
flowchart LR
    S([Student])
    A([Administrator])
    AI([Anthropic API<br/>optional])
    M([Email service<br/>console in development])
    SYS[[AI Study Planner<br/>React + Django REST]]

    S -- "register, login, syllabus, exam dates,<br/>availability, task actions, quiz answers" --> SYS
    SYS -- "timetable, shortfall report, quiz questions,<br/>results, dashboard metrics" --> S
    A -- "users and roles, subject templates,<br/>quiz questions" --> SYS
    SYS -- "management views and confirmations" --> A
    SYS -- "quiz / tip prompt (backend only)" --> AI
    AI -- "generated questions or tip<br/>(validated before use)" --> SYS
    SYS -- "daily task reminder" --> M
    M -- "delivery to student inbox" --> S
```

## Level 1 DFD

```mermaid
flowchart TB
    S([Student])
    A([Administrator])
    AI([Anthropic API])
    M([Email service])

    P1(1.0 Authenticate<br/>and manage profile)
    P2(2.0 Manage syllabus,<br/>exams, availability)
    P3(3.0 Generate and<br/>adapt timetable)
    P4(4.0 Run quizzes and<br/>score attempts)
    P5(5.0 Reconcile missed<br/>sessions)
    P6(6.0 Compute dashboard<br/>and send reminders)
    P7(7.0 Administer users,<br/>templates, questions)

    D1[(D1 Users and tokens)]
    D2[(D2 Subjects, topics, exams,<br/>availability, blocked dates)]
    D3[(D3 Study sessions<br/>and plan summary)]
    D4[(D4 Quizzes, questions,<br/>attempts, answers)]
    D5[(D5 Topic mastery<br/>and priority boost)]
    D6[(D6 Subject templates)]
    D7[(D7 Reminder log)]

    S -->|credentials| P1
    P1 <--> D1
    P1 -->|JWT pair, profile| S

    S -->|subjects, topics, exam dates,<br/>weekly hours, blocked dates| P2
    P2 <--> D2
    D6 -->|template topics| P2

    S -->|generate plan, complete or skip| P3
    D2 -->|syllabus, exams, capacity| P3
    D5 -->|mastery, priority boost| P3
    P3 <-->|replace future planned sessions<br/>atomically| D3
    P3 -->|timetable, shortfall breakdown| S
    P3 -->|boost on skip| D5

    S -->|start quiz, submit answers| P4
    D4 <--> P4
    P4 <-->|prompt / validated questions| AI
    P4 -->|mastery update;<br/>score below 60% boosts topic| D5
    P4 -->|re-plan request on low score| P3
    P4 -->|score, answer key after submission| S

    D3 -->|planned sessions from past local days| P5
    P5 -->|mark missed, boost topic| D5
    P5 -->|regenerate remaining plan| P3
    S -->|opens planner| P5

    D3 --> P6
    D4 --> P6
    D2 --> P6
    P6 -->|progress metrics| S
    P6 <--> D7
    P6 -->|task email| M
    M --> S

    A -->|role changes, templates, questions| P7
    P7 <--> D1
    P7 <--> D6
    P7 <--> D4
```

## Key flows

1. **Plan generation (3.0).** Load syllabus, exams, availability, blocked dates, completed minutes and mastery. The pure scheduler returns session blocks plus a shortfall report. In one transaction (holding a lock on the student's row) unchanged future sessions are kept, other future planned sessions are deleted, new ones are created and `PlanSummary` is saved. Completed and skipped sessions are never touched.
2. **Low quiz score (4.0 -> 5.0 -> 3.0).** Server-side scoring; if `correct * 100 < 60 * total`, the topic's boost is raised and the remaining plan is regenerated in the same transaction. Exactly 60% does not trigger it.
3. **Missed sessions (5.0).** Planned sessions dated before the student's local today become `skipped` (`skip_source=expired`), their topics are boosted once, and the plan is regenerated. It runs when the planner opens and from `process_missed_sessions`; a second run finds nothing to do.
