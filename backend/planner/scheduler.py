"""Pure study-plan scheduler.

This module has **no Django imports and no I/O**. It receives plain data and
returns plain data, which makes the rules easy to unit test and to reason about.
The database orchestration (loading data, replacing sessions atomically) lives
in :mod:`planner.planning`.

Rules implemented
-----------------
Units
    All durations are integer minutes. All dates are naive ``datetime.date``
    values that the caller has already converted to the *student's* calendar.

Capacity
    ``capacity(day) = 0`` if the day is blocked, else ``weekly_minutes[weekday]``,
    minus minutes already *used* on that day (completed study, plus minutes the
    student explicitly skipped today). Total sessions on a day never exceed it,
    across all subjects.

Eligible days
    A subject can only be studied on days ``today <= day < exam_date``. Nothing
    is ever scheduled on or after the exam date. Subjects without an exam date
    (or whose exam is today / in the past) are not scheduled; they are reported
    with a reason.

Topic workload
    ``required = max(0, estimated + remedial - completed)`` where ``completed``
    counts only *completed study* sessions (revision and skipped time do not
    count) and ``remedial`` is extra review time for weak topics::

        remedial = round5(estimated * 0.20 * min(boost, 3))

Priority score (higher is more important), each component is in [0, 1]::

    urgency    = 1 / (1 + days_left / 7)            days_left = exam_date - today
    difficulty = difficulty / 5
    weakness   = min(1, (100 - mastery) / 100 + 0.15 * boost)   (0 if no mastery yet)
    score      = 40 * urgency + 25 * difficulty + 35 * weakness

Deterministic tie-breaking: ``score`` desc, earlier exam date, higher
difficulty, lower topic id.

Allocation (day by day, earliest day first)
    1. *Revision reservation*: for each subject (earliest exam first) reserve
       ``clamp(20% of the subject's total estimated minutes, 30, 180)`` minutes
       (rounded to 5) on the last available days before its exam, at most
       45 minutes per day at first.
    2. *Study*: walk the days in order. On each day fill the non-reserved
       capacity by repeatedly picking the best topic. A subject is *critical*
       when its remaining work is >= the capacity it has left before its exam;
       critical subjects are picked first (earliest-deadline-first behaviour
       that protects tight exams), then the priority score decides. A topic gets
       at most 90 minutes per day unless there is nothing else to schedule
       (the limit is relaxed so spare capacity is never wasted).
    3. *Shortfall*: study that could not be placed may consume reserved
       revision time (coverage beats revision). Whatever is still missing is
       reported as ``unscheduled`` minutes; revision that could not be kept is
       reported as ``revision_missing``.

Repeatability: for identical input the output is identical (no randomness, all
iteration orders are explicitly sorted).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, List, Optional, Sequence, Set

# ----------------------------------------------------------------- constants
MAX_BLOCK_MIN = 90          # soft per-topic-per-day cap
REVISION_FRACTION_PCT = 20  # of the subject's total estimated minutes
REVISION_MIN = 30
REVISION_MAX = 180
REVISION_DAY_BLOCK = 45     # soft per-subject-per-day cap for revision
REVISION_PIECE = 30         # revision time per topic slot
MAX_HORIZON_DAYS = 366
W_URGENCY, W_DIFFICULTY, W_WEAKNESS = 40, 25, 35
URGENCY_SCALE_DAYS = 7
BOOST_WEAKNESS_STEP = 0.15
REMEDIAL_PCT = 20
REMEDIAL_MAX_LEVELS = 3
MAX_BOOST = 5


# --------------------------------------------------------------------- types
@dataclass(frozen=True)
class TopicInput:
    id: int
    subject_id: int
    name: str
    difficulty: int
    estimated_minutes: int
    completed_minutes: int = 0       # completed *study* minutes only
    mastery: Optional[float] = None  # 0-100, None until a quiz was taken
    boost: int = 0                   # accumulated priority boost (quiz fails, misses)


@dataclass(frozen=True)
class SubjectInput:
    id: int
    name: str
    exam_date: Optional[date]


@dataclass(frozen=True)
class PlanInput:
    today: date
    subjects: Sequence[SubjectInput]
    topics: Sequence[TopicInput]
    weekly_minutes: Sequence[int]            # index 0 = Monday ... 6 = Sunday
    blocked_dates: Set[date] = field(default_factory=set)
    used_minutes: Dict[date, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Block:
    date: date
    topic_id: int
    minutes: int
    kind: str  # "study" | "revision"


@dataclass
class SubjectReport:
    subject_id: int
    name: str
    exam_date: Optional[date]
    required_minutes: int = 0
    scheduled_minutes: int = 0
    unscheduled_minutes: int = 0
    revision_target: int = 0
    revision_scheduled: int = 0
    revision_missing: int = 0
    reason: Optional[str] = None  # None | no_exam_date | exam_passed | insufficient_capacity
    topics: List[dict] = field(default_factory=list)  # per-topic unscheduled breakdown

    def as_dict(self):
        return {
            "subject_id": self.subject_id, "name": self.name,
            "exam_date": self.exam_date.isoformat() if self.exam_date else None,
            "required_minutes": self.required_minutes, "scheduled_minutes": self.scheduled_minutes,
            "unscheduled_minutes": self.unscheduled_minutes, "revision_target": self.revision_target,
            "revision_scheduled": self.revision_scheduled, "revision_missing": self.revision_missing,
            "reason": self.reason, "topics": self.topics,
        }


@dataclass
class PlanResult:
    blocks: List[Block]
    subjects: List[SubjectReport]
    warnings: List[dict]
    total_capacity_minutes: int
    total_scheduled_minutes: int
    total_unscheduled_minutes: int
    total_revision_missing_minutes: int

    @property
    def has_shortfall(self) -> bool:
        return self.total_unscheduled_minutes > 0 or self.total_revision_missing_minutes > 0

    def summary_dict(self):
        return {
            "has_shortfall": self.has_shortfall,
            "total_capacity_minutes": self.total_capacity_minutes,
            "total_scheduled_minutes": self.total_scheduled_minutes,
            "total_unscheduled_minutes": self.total_unscheduled_minutes,
            "total_revision_missing_minutes": self.total_revision_missing_minutes,
            "warnings": self.warnings,
            "subjects": [s.as_dict() for s in self.subjects],
        }


# ------------------------------------------------------------------- helpers
def round5(minutes: int) -> int:
    """Round to the nearest 5 minutes (half rounds up), integer arithmetic only."""
    return ((minutes + 2) // 5) * 5


def remedial_minutes(topic: TopicInput) -> int:
    levels = min(max(topic.boost, 0), REMEDIAL_MAX_LEVELS)
    return round5(topic.estimated_minutes * REMEDIAL_PCT * levels // 100)


def required_minutes(topic: TopicInput) -> int:
    return max(0, topic.estimated_minutes + remedial_minutes(topic) - topic.completed_minutes)


def priority_score(topic: TopicInput, days_left: int) -> float:
    urgency = 1.0 / (1.0 + max(days_left, 0) / URGENCY_SCALE_DAYS)
    difficulty = topic.difficulty / 5.0
    weakness = 0.0
    if topic.mastery is not None:
        weakness = (100.0 - topic.mastery) / 100.0
    weakness = min(1.0, weakness + BOOST_WEAKNESS_STEP * max(topic.boost, 0))
    return W_URGENCY * urgency + W_DIFFICULTY * difficulty + W_WEAKNESS * weakness


def revision_target(subject_total_estimated: int) -> int:
    if subject_total_estimated <= 0:
        return 0
    raw = round5(subject_total_estimated * REVISION_FRACTION_PCT // 100)
    return max(REVISION_MIN, min(REVISION_MAX, raw))


# ------------------------------------------------------------------ the plan
def build_plan(inp: PlanInput) -> PlanResult:
    today = inp.today
    weekly = list(inp.weekly_minutes) + [0] * (7 - len(inp.weekly_minutes))
    subjects = {s.id: s for s in inp.subjects}
    topics_by_subject: Dict[int, List[TopicInput]] = defaultdict(list)
    for t in inp.topics:
        if t.subject_id in subjects:
            topics_by_subject[t.subject_id].append(t)

    reports: Dict[int, SubjectReport] = {}
    warnings: List[dict] = []
    remaining: Dict[int, int] = {}
    for sid in sorted(subjects):
        s = subjects[sid]
        rep = SubjectReport(subject_id=sid, name=s.name, exam_date=s.exam_date)
        for t in sorted(topics_by_subject[sid], key=lambda x: x.id):
            remaining[t.id] = required_minutes(t)
            rep.required_minutes += remaining[t.id]
        reports[sid] = rep

    # Which subjects can be scheduled at all?
    eligible: List[SubjectInput] = []
    for sid in sorted(subjects):
        s = subjects[sid]
        if s.exam_date is None:
            reports[sid].reason = "no_exam_date"
        elif s.exam_date <= today:
            reports[sid].reason = "exam_passed"
        else:
            eligible.append(s)

    if sum(weekly) == 0:
        warnings.append({"code": "no_availability",
                         "message": "No weekly study time is set, so nothing can be scheduled. Add hours in Setup."})
    if not inp.subjects:
        warnings.append({"code": "no_subjects", "message": "Add a subject with topics to generate a plan."})
    elif not eligible:
        warnings.append({"code": "no_exam_dates",
                         "message": "None of your subjects has a future exam date, so there is nothing to schedule."})

    def last_day(s: SubjectInput) -> date:
        return min(s.exam_date - timedelta(days=1), today + timedelta(days=MAX_HORIZON_DAYS))

    # Calendar & capacity ---------------------------------------------------
    cap: Dict[date, int] = {}
    if eligible:
        horizon_end = max(last_day(s) for s in eligible)
        d = today
        while d <= horizon_end:
            base = 0 if d in inp.blocked_dates else weekly[d.weekday()]
            cap[d] = max(0, base - inp.used_minutes.get(d, 0))
            d += timedelta(days=1)
    days = sorted(cap)
    total_capacity = sum(cap.values())

    exam_of = {s.id: s.exam_date for s in eligible}
    last_of = {s.id: last_day(s) for s in eligible}
    eligible_topics = [t for s in eligible for t in sorted(topics_by_subject[s.id], key=lambda x: x.id)]

    # Priority order (static, deterministic) -------------------------------
    def sort_key(t: TopicInput):
        days_left = (exam_of[t.subject_id] - today).days
        return (-priority_score(t, days_left), exam_of[t.subject_id], -t.difficulty, t.id)

    order = {t.id: i for i, t in enumerate(sorted(eligible_topics, key=sort_key))}
    by_id = {t.id: t for t in eligible_topics}

    free = dict(cap)  # capacity not yet assigned to anything
    study: Dict[tuple, int] = defaultdict(int)    # (date, topic_id) -> minutes
    reserved: Dict[date, Dict[int, int]] = defaultdict(dict)  # date -> subject_id -> revision minutes
    rev_need: Dict[int, int] = {}

    # 1) Revision reservation ----------------------------------------------
    for s in sorted(eligible, key=lambda x: (x.exam_date, x.id)):
        total_est = sum(t.estimated_minutes for t in topics_by_subject[s.id])
        need = revision_target(total_est)
        rev_need[s.id] = need
        left = need
        for limit in (REVISION_DAY_BLOCK, None):
            day = last_of[s.id]
            while day >= today and left > 0:
                already = reserved[day].get(s.id, 0)
                room = (limit - already) if limit is not None else free.get(day, 0)
                take = min(free.get(day, 0), left, room)
                if take > 0:
                    reserved[day][s.id] = already + take
                    free[day] -= take
                    left -= take
                day -= timedelta(days=1)
            if left <= 0:
                break

    # 2) Study allocation, day by day --------------------------------------
    for day in days:
        if free[day] <= 0:
            continue
        cands = [t for t in eligible_topics if remaining[t.id] > 0 and exam_of[t.subject_id] > day]
        if not cands:
            continue
        # critical subjects: remaining work >= capacity left before their exam
        critical: Dict[int, bool] = {}
        for s in eligible:
            if last_of[s.id] < day:
                continue
            rem = sum(remaining[t.id] for t in topics_by_subject[s.id])
            cap_left = sum(free[x] for x in days if day <= x <= last_of[s.id])
            critical[s.id] = rem > 0 and rem >= cap_left
        used_today: Dict[int, int] = defaultdict(int)
        for limit in (MAX_BLOCK_MIN, None):
            while free[day] > 0:
                pool = [t for t in cands if remaining[t.id] > 0 and (limit is None or used_today[t.id] < limit)]
                if not pool:
                    break
                t = min(pool, key=lambda x: (0 if critical.get(x.subject_id) else 1, order[x.id]))
                room = (limit - used_today[t.id]) if limit is not None else free[day]
                chunk = min(remaining[t.id], free[day], room)
                study[(day, t.id)] += chunk
                used_today[t.id] += chunk
                remaining[t.id] -= chunk
                free[day] -= chunk

    # 3) Unmet study may take reserved revision time -----------------------
    for t in sorted(eligible_topics, key=lambda x: order[x.id]):
        if remaining[t.id] <= 0:
            continue
        for day in days:
            if day > last_of[t.subject_id] or remaining[t.id] <= 0:
                continue
            for sid in sorted(reserved.get(day, {})):
                take = min(reserved[day][sid], remaining[t.id])
                if take > 0:
                    reserved[day][sid] -= take
                    study[(day, t.id)] += take
                    remaining[t.id] -= take
                if remaining[t.id] <= 0:
                    break

    # Revision blocks: spread over the subject's topics, weakest/hardest first
    revision: Dict[tuple, int] = defaultdict(int)
    for s in sorted(eligible, key=lambda x: (x.exam_date, x.id)):
        subject_topics = sorted(topics_by_subject[s.id], key=lambda t: order[t.id])
        if not subject_topics:
            continue
        pointer = 0
        for day in days:
            minutes = reserved.get(day, {}).get(s.id, 0)
            if minutes <= 0:
                continue
            pieces = max(1, -(-minutes // REVISION_PIECE))
            base, extra = divmod(minutes, pieces)
            for i in range(pieces):
                piece = base + (1 if i < extra else 0)
                if piece > 0:
                    revision[(day, subject_topics[pointer % len(subject_topics)].id)] += piece
                    pointer += 1

    # Assemble blocks -------------------------------------------------------
    blocks = [Block(d, tid, m, "study") for (d, tid), m in study.items() if m > 0]
    blocks += [Block(d, tid, m, "revision") for (d, tid), m in revision.items() if m > 0]
    blocks.sort(key=lambda b: (b.date, b.kind != "study", order.get(b.topic_id, 10**9), b.topic_id))

    # Reports ---------------------------------------------------------------
    scheduled_by_topic: Dict[int, int] = defaultdict(int)
    for (d, tid), m in study.items():
        scheduled_by_topic[tid] += m
    revision_by_subject: Dict[int, int] = defaultdict(int)
    for b in blocks:
        if b.kind == "revision":
            revision_by_subject[by_id[b.topic_id].subject_id] += b.minutes

    for sid, rep in reports.items():
        for t in sorted(topics_by_subject[sid], key=lambda x: x.id):
            req = required_minutes(t)
            if sid in exam_of:
                sched = scheduled_by_topic.get(t.id, 0)
                miss = req - sched
            else:
                sched, miss = 0, req
            rep.scheduled_minutes += sched
            if miss > 0:
                rep.unscheduled_minutes += miss
                rep.topics.append({"topic_id": t.id, "name": t.name, "unscheduled_minutes": miss})
        if sid in exam_of:
            rep.revision_target = rev_need.get(sid, 0)
            rep.revision_scheduled = revision_by_subject.get(sid, 0)
            rep.revision_missing = max(0, rep.revision_target - rep.revision_scheduled)
            if rep.unscheduled_minutes > 0:
                rep.reason = "insufficient_capacity"
            elif rep.revision_missing > 0:
                rep.reason = "insufficient_capacity"

    ordered = sorted(reports.values(), key=lambda r: (r.exam_date or date.max, r.subject_id))
    return PlanResult(
        blocks=blocks, subjects=ordered, warnings=warnings,
        total_capacity_minutes=total_capacity,
        total_scheduled_minutes=sum(r.scheduled_minutes for r in ordered),
        total_unscheduled_minutes=sum(r.unscheduled_minutes for r in ordered),
        total_revision_missing_minutes=sum(r.revision_missing for r in ordered),
    )
