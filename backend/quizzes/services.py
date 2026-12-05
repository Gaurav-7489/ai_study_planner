"""Quiz orchestration: choose/generate quizzes, score attempts, trigger adaptation."""
import logging

from django.db import transaction
from rest_framework.exceptions import ValidationError

from planner import planning
from planner.models import PlanSummary, Topic

from . import ai, mastery, rules
from .models import AttemptAnswer, Question, Quiz, QuizAttempt, TopicMastery

log = logging.getLogger(__name__)


def bank_quizzes_for(user, topic):
    return Quiz.objects.filter(owner__isnull=True, is_active=True, topic_key=topic.name.strip().lower(),
                               questions__isnull=False).distinct()


def visible_quizzes(user):
    from django.db.models import Q
    return Quiz.objects.filter(is_active=True).filter(Q(owner=user) | Q(owner__isnull=True))


def _save_private_quiz(user, topic, source, questions):
    title = f"{topic.name} quiz ({'AI' if source == Quiz.Source.AI else 'practice'})"
    quiz = Quiz.objects.create(title=title, topic_key=topic.name, owner=user, topic=topic, source=source, created_by=user)
    Question.objects.bulk_create([Question(quiz=quiz, position=i, text=q["text"], choices=q["choices"],
                                           correct_index=q["correct_index"], explanation=q.get("explanation", ""))
                                  for i, q in enumerate(questions)])
    return quiz


def get_or_create_quiz(user, topic, source="auto"):
    """Return ``(quiz, info)``. ``info`` explains where the questions came from and why.

    * ``bank``  - use the shared question bank if it has a quiz for this topic (default)
    * ``ai``    - ask Anthropic; any failure falls back to rules (``fallback_reason`` says why)
    * ``rules`` - offline rule-based questions from the syllabus
    * ``auto``  - bank if available, else AI if configured, else rules
    """
    info = {"requested": source, "source": None, "fallback_reason": None}
    if source in ("auto", "bank"):
        bank = bank_quizzes_for(user, topic).order_by("id").first()
        if bank:
            info["source"] = "bank"
            return bank, info
        if source == "bank":
            raise ValidationError({"source": ["No question-bank quiz exists for this topic yet. Try 'auto' or 'rules'."]})
    want_ai = source == "ai" or (source == "auto" and ai.is_configured())
    if want_ai:
        try:
            questions = ai.generate_questions(topic)
            info["source"] = "ai"
            return _save_private_quiz(user, topic, Quiz.Source.AI, questions), info
        except ai.AIUnavailable as exc:
            info["fallback_reason"] = exc.reason
            log.warning("AI quiz generation failed for topic %s (%s); using rules", topic.pk, exc.reason)
    elif source == "ai":
        info["fallback_reason"] = "no_key"
    questions = rules.generate_questions(topic)
    info["source"] = "rules"
    return _save_private_quiz(user, topic, Quiz.Source.RULES, questions), info


def study_tip(user, topic):
    row = TopicMastery.objects.filter(user=user, topic=topic).first()
    score = row.mastery if row else None
    if ai.is_configured():
        try:
            return {"tip": ai.generate_tip(topic, score), "source": "ai", "fallback_reason": None}
        except ai.AIUnavailable as exc:
            return {"tip": rules.study_tip(topic, score), "source": "rules", "fallback_reason": exc.reason}
    return {"tip": rules.study_tip(topic, score), "source": "rules", "fallback_reason": "no_key"}


def submit_attempt(user, quiz, topic, answers, today=None):
    """Score server-side, store the attempt, update mastery and (for a low score) re-plan.

    ``answers`` is ``{question_id: selected_index}``; unanswered questions count as wrong.
    """
    questions = list(quiz.questions.all())
    if not questions:
        raise ValidationError({"detail": "This quiz has no questions."})
    by_id = {q.id: q for q in questions}
    for qid, sel in answers.items():
        if qid not in by_id:
            raise ValidationError({"answers": [f"Question {qid} does not belong to this quiz."]})
        if sel is not None and not 0 <= sel < len(by_id[qid].choices):
            raise ValidationError({"answers": [f"Choice {sel} is not valid for question {qid}."]})

    with transaction.atomic():
        planning.lock_user(user)
        correct = sum(1 for q in questions if answers.get(q.id) == q.correct_index)
        total = len(questions)
        row, low = mastery.record_quiz_result(user, topic.id, correct, total)
        attempt = QuizAttempt.objects.create(user=user, quiz=quiz, topic=topic, total_questions=total, correct_count=correct,
                                             score_percent=row.last_score, low_score=low)
        AttemptAnswer.objects.bulk_create([
            AttemptAnswer(attempt=attempt, question=q, question_text=q.text, choices=q.choices, selected_index=answers.get(q.id),
                          correct_index=q.correct_index, explanation=q.explanation, is_correct=answers.get(q.id) == q.correct_index)
            for q in questions])
        # Low score -> boost already applied above; regenerate the remaining plan if the student has one.
        replan = low and PlanSummary.objects.filter(user=user).exists()
        plan = planning._generate_locked(user, today or planning.local_today(user)) if replan else None
    return attempt, row, plan
