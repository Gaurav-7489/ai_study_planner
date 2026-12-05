# Test Cases

Results below were produced by actually running the suites on 2026-12-05 against a freshly migrated and seeded SQLite database, with `ANTHROPIC_API_KEY` unset (rule-based fallbacks).

| Suite | Command | Result |
|---|---|---|
| Backend (Django `TestCase`, 96 tests) | `cd backend && python manage.py test` | Ran 96 tests, OK (0 failures, 0 errors) |
| Browser end-to-end (Playwright + Chromium, 46 checks) | `node e2e/full-flow.cjs` (both servers running, seeded DB) | 46 PASS, 0 FAIL |
| Frontend static analysis | `cd frontend && npm run lint` | clean |
| Frontend production build | `cd frontend && npm run build` | succeeds |

Each backend test is self-contained (own users and data). "Expected" is the behaviour asserted by the test, summarised from its name; see the test source in `backend/*/tests*` for exact inputs and assertions.

## 1. Backend automated tests

Key boundary cases covered: a quiz score of exactly 60% does **not** trigger re-planning while 59.99% does; weekly capacity is never exceeded; a repeated plan generation is a no-op; a student cannot read or modify another student's records (404); students receive 403 on admin endpoints; answer keys are not exposed before submission; the AI layer falls back to rules on `no_key`, `timeout`, `provider_error` and `invalid_output`.

| ID | Area | Test | Expected behaviour | Observed |
|---|---|---|---|---|
| BE-001 | Accounts & auth | `AuthFlowTests.test_login_success_and_failure` | Login success and failure | Pass |
| BE-002 | Accounts & auth | `AuthFlowTests.test_logout_rejects_garbage_and_foreign_tokens` | Logout rejects garbage and foreign tokens | Pass |
| BE-003 | Accounts & auth | `AuthFlowTests.test_logout_revokes_refresh_token` | Logout revokes refresh token | Pass |
| BE-004 | Accounts & auth | `AuthFlowTests.test_profile_requires_auth_and_ignores_role_changes` | Profile requires auth and ignores role changes | Pass |
| BE-005 | Accounts & auth | `AuthFlowTests.test_refresh_rotates_and_old_token_is_blacklisted` | Refresh rotates and old token is blacklisted | Pass |
| BE-006 | Accounts & auth | `AuthFlowTests.test_register_creates_student_even_if_role_is_requested` | Register creates student even if role is requested | Pass |
| BE-007 | Accounts & auth | `AuthFlowTests.test_register_rejects_duplicate_email_case_insensitively` | Register rejects duplicate email case insensitively | Pass |
| BE-008 | Accounts & auth | `AuthFlowTests.test_register_rejects_weak_password_and_bad_timezone` | Register rejects weak password and bad timezone | Pass |
| BE-009 | Accounts & auth | `HealthTests.test_health_is_public` | Health is public | Pass |
| BE-010 | Accounts & auth | `RoleTests.test_admin_can_change_role_and_list_users` | Admin can change role and list users | Pass |
| BE-011 | Accounts & auth | `RoleTests.test_admin_cannot_demote_self` | Admin cannot demote self | Pass |
| BE-012 | Accounts & auth | `RoleTests.test_admin_flag_syncs_staff` | Admin flag syncs staff | Pass |
| BE-013 | Accounts & auth | `RoleTests.test_anonymous_gets_401` | Anonymous gets 401 | Pass |
| BE-014 | Accounts & auth | `RoleTests.test_deactivated_user_cannot_login` | Deactivated user cannot login | Pass |
| BE-015 | Accounts & auth | `RoleTests.test_student_cannot_use_admin_endpoints` | Student cannot use admin endpoints | Pass |
| BE-016 | Dashboard & reminders | `DashboardTests.test_completion_streak_weekly_hours` | Completion streak weekly hours | Pass |
| BE-017 | Dashboard & reminders | `DashboardTests.test_dashboard_only_counts_own_data` | Dashboard only counts own data | Pass |
| BE-018 | Dashboard & reminders | `DashboardTests.test_empty_account_returns_well_formed_empty_metrics` | Empty account returns well formed empty metrics | Pass |
| BE-019 | Dashboard & reminders | `DashboardTests.test_quiz_trend_and_mastery_come_from_real_rows` | Quiz trend and mastery come from real rows | Pass |
| BE-020 | Dashboard & reminders | `DashboardTests.test_streak_survives_until_end_of_today_and_breaks_after_a_gap` | Streak survives until end of today and breaks after a gap | Pass |
| BE-021 | Dashboard & reminders | `DashboardTests.test_streak_uses_student_timezone` | Streak uses student timezone | Pass |
| BE-022 | Dashboard & reminders | `ReminderCommandTests.test_only_planned_tasks_are_listed` | Only planned tasks are listed | Pass |
| BE-023 | Dashboard & reminders | `ReminderCommandTests.test_sends_tasks_for_local_day_once` | Sends tasks for local day once | Pass |
| BE-024 | Dashboard & reminders | `ReminderCommandTests.test_skips_disabled_and_students_without_tasks` | Skips disabled and students without tasks | Pass |
| BE-025 | Dashboard & reminders | `ReminderCommandTests.test_uses_each_students_local_day` | Uses each students local day | Pass |
| BE-026 | Dashboard & reminders | `SeedDemoTests.test_refuses_outside_development` | Refuses outside development | Pass |
| BE-027 | Dashboard & reminders | `SeedDemoTests.test_seed_is_idempotent_and_complete` | Seed is idempotent and complete | Pass |
| BE-028 | Plan generation & sessions | `DateBoundaryTests.test_local_day_uses_student_timezone` | Local day uses student timezone | Pass |
| BE-029 | Plan generation & sessions | `DateBoundaryTests.test_midnight_rollover_marks_yesterdays_planned_sessions_missed` | Midnight rollover marks yesterdays planned sessions missed | Pass |
| BE-030 | Plan generation & sessions | `GenerationTests.test_blocked_date_added_then_regenerate_moves_sessions` | Blocked date added then regenerate moves sessions | Pass |
| BE-031 | Plan generation & sessions | `GenerationTests.test_generate_creates_future_sessions_and_summary` | Generate creates future sessions and summary | Pass |
| BE-032 | Plan generation & sessions | `GenerationTests.test_history_preserved_and_completed_minutes_reduce_remaining_work` | History preserved and completed minutes reduce remaining work | Pass |
| BE-033 | Plan generation & sessions | `GenerationTests.test_repeat_generation_keeps_session_ids_and_reports_no_change` | Repeat generation keeps session ids and reports no change | Pass |
| BE-034 | Plan generation & sessions | `GenerationTests.test_revision_completion_does_not_count_as_study` | Revision completion does not count as study | Pass |
| BE-035 | Plan generation & sessions | `GenerationTests.test_shortfall_is_persisted_and_visible_via_api` | Shortfall is persisted and visible via api | Pass |
| BE-036 | Plan generation & sessions | `OverlappingRequestTests.test_parallel_generation_is_safe` | Parallel generation is safe | Pass |
| BE-037 | Plan generation & sessions | `SessionActionTests.test_complete_is_idempotent_and_blocks_future` | Complete is idempotent and blocks future | Pass |
| BE-038 | Plan generation & sessions | `SessionActionTests.test_completed_session_cannot_be_skipped_and_skipped_cannot_be_completed` | Completed session cannot be skipped and skipped cannot be completed | Pass |
| BE-039 | Plan generation & sessions | `SessionActionTests.test_other_students_cannot_act_on_session` | Other students cannot act on session | Pass |
| BE-040 | Plan generation & sessions | `SessionActionTests.test_session_api_complete_and_skip_with_real_clock` | Session api complete and skip with real clock | Pass |
| BE-041 | Scheduler (pure) | `SchedulerTests.test_blocked_dates_get_no_sessions` | Blocked dates get no sessions | Pass |
| BE-042 | Scheduler (pure) | `SchedulerTests.test_completed_study_is_subtracted_but_revision_is_not_counted` | Completed study is subtracted but revision is not counted | Pass |
| BE-043 | Scheduler (pure) | `SchedulerTests.test_conflicting_deadlines_protect_the_tight_exam` | Conflicting deadlines protect the tight exam | Pass |
| BE-044 | Scheduler (pure) | `SchedulerTests.test_daily_limit_never_exceeded_across_subjects` | Daily limit never exceeded across subjects | Pass |
| BE-045 | Scheduler (pure) | `SchedulerTests.test_date_boundaries_exam_today_tomorrow_and_past` | Date boundaries exam today tomorrow and past | Pass |
| BE-046 | Scheduler (pure) | `SchedulerTests.test_helpers` | Helpers | Pass |
| BE-047 | Scheduler (pure) | `SchedulerTests.test_nothing_scheduled_on_or_after_exam_date` | Nothing scheduled on or after exam date | Pass |
| BE-048 | Scheduler (pure) | `SchedulerTests.test_per_topic_daily_cap_is_relaxed_when_capacity_would_be_wasted` | Per topic daily cap is relaxed when capacity would be wasted | Pass |
| BE-049 | Scheduler (pure) | `SchedulerTests.test_repeat_generation_is_deterministic` | Repeat generation is deterministic | Pass |
| BE-050 | Scheduler (pure) | `SchedulerTests.test_revision_reserved_just_before_exam_when_capacity_permits` | Revision reserved just before exam when capacity permits | Pass |
| BE-051 | Scheduler (pure) | `SchedulerTests.test_study_beats_revision_when_demand_exceeds_capacity` | Study beats revision when demand exceeds capacity | Pass |
| BE-052 | Scheduler (pure) | `SchedulerTests.test_subject_without_exam_is_reported_not_scheduled` | Subject without exam is reported not scheduled | Pass |
| BE-053 | Scheduler (pure) | `SchedulerTests.test_ties_break_by_topic_id` | Ties break by topic id | Pass |
| BE-054 | Scheduler (pure) | `SchedulerTests.test_too_few_days_reports_exact_unscheduled_minutes` | Too few days reports exact unscheduled minutes | Pass |
| BE-055 | Scheduler (pure) | `SchedulerTests.test_used_minutes_today_reduce_capacity` | Used minutes today reduce capacity | Pass |
| BE-056 | Scheduler (pure) | `SchedulerTests.test_weak_topic_is_prioritised_over_equal_topic` | Weak topic is prioritised over equal topic | Pass |
| BE-057 | Scheduler (pure) | `SchedulerTests.test_zero_availability_schedules_nothing_and_warns` | Zero availability schedules nothing and warns | Pass |
| BE-058 | Setup API & ownership | `AdminTemplateTests.test_admin_template_crud_with_topics` | Admin template crud with topics | Pass |
| BE-059 | Setup API & ownership | `AvailabilityTests.test_blocked_dates_unique_and_filterable` | Blocked dates unique and filterable | Pass |
| BE-060 | Setup API & ownership | `AvailabilityTests.test_bulk_upsert_and_validation` | Bulk upsert and validation | Pass |
| BE-061 | Setup API & ownership | `CrossStudentIsolationTests.test_anonymous_blocked` | Anonymous blocked | Pass |
| BE-062 | Setup API & ownership | `CrossStudentIsolationTests.test_detail_update_delete_are_404` | Detail update delete are 404 | Pass |
| BE-063 | Setup API & ownership | `CrossStudentIsolationTests.test_lists_are_scoped` | Lists are scoped | Pass |
| BE-064 | Setup API & ownership | `CrossStudentIsolationTests.test_related_ids_are_validated` | Related ids are validated | Pass |
| BE-065 | Setup API & ownership | `CrossStudentIsolationTests.test_student_cannot_touch_admin_templates` | Student cannot touch admin templates | Pass |
| BE-066 | Setup API & ownership | `SyllabusCrudTests.test_duplicate_subject_name_and_second_exam_rejected` | Duplicate subject name and second exam rejected | Pass |
| BE-067 | Setup API & ownership | `SyllabusCrudTests.test_exam_in_past_rejected_and_countdown_uses_student_timezone` | Exam in past rejected and countdown uses student timezone | Pass |
| BE-068 | Setup API & ownership | `SyllabusCrudTests.test_pagination_shape` | Pagination shape | Pass |
| BE-069 | Setup API & ownership | `SyllabusCrudTests.test_subject_topic_exam_crud` | Subject topic exam crud | Pass |
| BE-070 | Setup API & ownership | `SyllabusCrudTests.test_template_import` | Template import | Pass |
| BE-071 | Setup API & ownership | `SyllabusCrudTests.test_topic_validation` | Topic validation | Pass |
| BE-072 | Quizzes & adaptation | `AdminQuizManagementTests.test_admin_can_author_quiz_and_questions_with_validation` | Admin can author quiz and questions with validation | Pass |
| BE-073 | Quizzes & adaptation | `AdminQuizManagementTests.test_student_cannot_reach_admin_quiz_endpoints` | Student cannot reach admin quiz endpoints | Pass |
| BE-074 | Quizzes & adaptation | `AiFallbackTests.test_end_to_end_via_api_without_key` | End to end via api without key | Pass |
| BE-075 | Quizzes & adaptation | `AiFallbackTests.test_invalid_model_output_is_rejected_then_falls_back` | Invalid model output is rejected then falls back | Pass |
| BE-076 | Quizzes & adaptation | `AiFallbackTests.test_missing_key_falls_back_to_rules` | Missing key falls back to rules | Pass |
| BE-077 | Quizzes & adaptation | `AiFallbackTests.test_provider_failure_falls_back_to_rules` | Provider failure falls back to rules | Pass |
| BE-078 | Quizzes & adaptation | `AiFallbackTests.test_rules_quiz_is_deterministic_and_has_valid_answer_keys` | Rules quiz is deterministic and has valid answer keys | Pass |
| BE-079 | Quizzes & adaptation | `AiFallbackTests.test_timeout_falls_back` | Timeout falls back | Pass |
| BE-080 | Quizzes & adaptation | `AiFallbackTests.test_valid_ai_output_is_validated_and_saved` | Valid ai output is validated and saved | Pass |
| BE-081 | Quizzes & adaptation | `AiFallbackTests.test_validate_questions_drops_bad_items_but_keeps_good` | Validate questions drops bad items but keeps good | Pass |
| BE-082 | Quizzes & adaptation | `LowScoreAdaptationTests.test_below_60_boosts_topic_and_regenerates_remaining_plan` | Below 60 boosts topic and regenerates remaining plan | Pass |
| BE-083 | Quizzes & adaptation | `LowScoreAdaptationTests.test_exactly_60_percent_does_not_trigger` | Exactly 60 percent does not trigger | Pass |
| BE-084 | Quizzes & adaptation | `LowScoreAdaptationTests.test_strong_score_releases_a_boost_level` | Strong score releases a boost level | Pass |
| BE-085 | Quizzes & adaptation | `LowScoreAdaptationTests.test_threshold_helper_boundaries` | Threshold helper boundaries | Pass |
| BE-086 | Quizzes & adaptation | `MissedSessionTests.test_completed_sessions_are_never_marked_missed` | Completed sessions are never marked missed | Pass |
| BE-087 | Quizzes & adaptation | `MissedSessionTests.test_duplicate_skip_does_not_boost_twice` | Duplicate skip does not boost twice | Pass |
| BE-088 | Quizzes & adaptation | `MissedSessionTests.test_expired_sessions_become_missed_boosted_and_replanned` | Expired sessions become missed boosted and replanned | Pass |
| BE-089 | Quizzes & adaptation | `MissedSessionTests.test_explicit_skip_boosts_carries_forward_and_replans` | Explicit skip boosts carries forward and replans | Pass |
| BE-090 | Quizzes & adaptation | `MissedSessionTests.test_management_command_is_idempotent_and_handles_all_students` | Management command is idempotent and handles all students | Pass |
| BE-091 | Quizzes & adaptation | `MissedSessionTests.test_planner_page_open_reconciles_without_scheduler` | Planner page open reconciles without scheduler | Pass |
| BE-092 | Quizzes & adaptation | `MissedSessionTests.test_reconcile_twice_is_idempotent` | Reconcile twice is idempotent | Pass |
| BE-093 | Quizzes & adaptation | `QuizApiTests.test_answer_key_hidden_until_submission` | Answer key hidden until submission | Pass |
| BE-094 | Quizzes & adaptation | `QuizApiTests.test_invalid_submissions_rejected` | Invalid submissions rejected | Pass |
| BE-095 | Quizzes & adaptation | `QuizApiTests.test_other_students_cannot_use_my_topic_or_private_quiz_or_attempts` | Other students cannot use my topic or private quiz or attempts | Pass |
| BE-096 | Quizzes & adaptation | `QuizApiTests.test_submit_scores_server_side_and_reveals_answers` | Submit scores server side and reveals answers | Pass |

## 2. End-to-end browser checks

Run order follows the user journey: register, set up, plan, complete, skip, quiz below 60%, dashboard, access control, admin, responsive layout, motion, keyboard.

| ID | Check (expected) | Observed |
|---|---|---|
| E2E-001 | logout clears client auth state | Pass |
| E2E-002 | sign in works | Pass |
| E2E-003 | setup flow: subjects, topics, exam dates, availability | Pass |
| E2E-004 | plan generated and fits capacity | Pass |
| E2E-005 | repeat generation is a no-op | Pass |
| E2E-006 | today has at least 2 tasks | Pass |
| E2E-007 | complete a task | Pass |
| E2E-008 | skip a task carries work forward and re-plans | Pass |
| E2E-009 | answer key is not exposed in the quiz page | Pass |
| E2E-010 | quiz scored 33% (2/6) and flagged as low | Pass |
| E2E-011 | remaining timetable adapted after low score | Pass |
| E2E-012 | dashboard: completion > 0, streak 1, one low quiz score, mastery recorded | Pass |
| E2E-013 | dashboard UI shows the streak and quiz average | Pass |
| E2E-014 | student: Admin link hidden | Pass |
| E2E-015 | student: /admin route redirects to dashboard | Pass |
| E2E-016 | student: admin API returns 403 | Pass |
| E2E-017 | other student: cannot read my subject (404) | Pass |
| E2E-018 | other student: cannot read my quiz attempt (404) | Pass |
| E2E-019 | other student: cannot skip my session (404) | Pass |
| E2E-020 | admin: sees users list in React admin | Pass |
| E2E-021 | admin: can change a role (and API enforces it) | Pass |
| E2E-022 | admin: can add a quiz question | Pass |
| E2E-023 | desktop (1280px) /: no horizontal overflow | Pass |
| E2E-024 | desktop (1280px) /setup: no horizontal overflow | Pass |
| E2E-025 | desktop (1280px) /planner: no horizontal overflow | Pass |
| E2E-026 | desktop (1280px) /quizzes: no horizontal overflow | Pass |
| E2E-027 | desktop (1280px) /profile: no horizontal overflow | Pass |
| E2E-028 | tablet (768px) /: no horizontal overflow | Pass |
| E2E-029 | tablet (768px) /setup: no horizontal overflow | Pass |
| E2E-030 | tablet (768px) /planner: no horizontal overflow | Pass |
| E2E-031 | tablet (768px) /quizzes: no horizontal overflow | Pass |
| E2E-032 | tablet (768px) /profile: no horizontal overflow | Pass |
| E2E-033 | mobile (390px) /: no horizontal overflow | Pass |
| E2E-034 | mobile (390px) /setup: no horizontal overflow | Pass |
| E2E-035 | mobile (390px) /planner: no horizontal overflow | Pass |
| E2E-036 | mobile (390px) /quizzes: no horizontal overflow | Pass |
| E2E-037 | mobile (390px) /profile: no horizontal overflow | Pass |
| E2E-038 | mobile: touch scrolling is not cancelled by smooth-scroll | Pass |
| E2E-039 | mobile: dashboard scrolls | Pass |
| E2E-040 | mobile: menu opens and closes with Escape | Pass |
| E2E-041 | smooth scrolling (Lenis) active by default | Pass |
| E2E-042 | prefers-reduced-motion disables Lenis | Pass |
| E2E-043 | keyboard: skip link receives focus first | Pass |
| E2E-044 | keyboard: sidebar links are focusable | Pass |
| E2E-045 | nested scroll areas opt out of Lenis (data-lenis-prevent) | Pass |
| E2E-046 | no uncaught page errors during the run | Pass |

## 3. Manual / scripted demonstrations

| Case | Input | Expected | Observed |
|---|---|---|---|
| Reminder command | `python manage.py send_reminders --user demo.student@example.com --force` | Email printed to the console backend listing today's tasks | Printed "Your study plan for 05 Dec" with 2 tasks, total 3h 00m; "Reminders sent: 1" |
| Touch scrolling | Dispatch a cancelable `touchmove` on a 390px viewport | Not default-prevented; page taller than viewport | Not prevented, `touch-action: auto`; wheel scrolling moved the dashboard. Headless Chromium ignores CDP touch gestures even on a plain page, so a real-device swipe was not exercised. |
| Live Anthropic call | n/a | n/a | Not run: no API key in this environment. |
| PostgreSQL | n/a | n/a | Not run: no PostgreSQL server in this environment. |
