"""Offline, deterministic quiz + tip generation from the student's own syllabus.

Used whenever the AI is not configured or fails. Two question families:

1. **Definition questions** from the topic notes. A line such as
   ``Stack: a last-in first-out structure`` becomes "Which statement best describes 'Stack'?" with
   definitions of the student's *other* topics/terms as distractors.
2. **Study-skills questions** about the topic (always available, so even topics without notes get a quiz).
"""
import hashlib
import random
import re

from planner.models import Topic

DEF_RE = re.compile(r"^\s*[-*•]?\s*([^:–—\-=]{2,60}?)\s*[:–—=]\s*(.{8,200}?)\s*$")
MIN_QUESTIONS = 3


def parse_definitions(notes):
    out = []
    for line in (notes or "").splitlines():
        m = DEF_RE.match(line)
        if m:
            out.append((m.group(1).strip(), m.group(2).strip().rstrip(".")))
    return out


def _rng(*parts):
    seed = int(hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12], 16)
    return random.Random(seed)


def _place(rng, correct, distractors, text, explanation):
    choices = distractors[:3] + [correct]
    rng.shuffle(choices)
    return {"text": text, "choices": choices, "correct_index": choices.index(correct), "explanation": explanation}


GENERIC_DISTRACTORS = [
    "It is unrelated to the syllabus and can be ignored",
    "It only matters for practical lab work, never for exams",
    "It is always memorised word for word without understanding",
    "It has no definition or worked examples",
]


def generate_questions(topic, count=5):
    rng = _rng("rules", topic.id, topic.name)
    own = parse_definitions(topic.notes)
    # distractor pool: definitions from every topic the student has (excluding this term's own definition)
    pool = []
    for other in Topic.objects.filter(subject__user_id=topic.subject.user_id).exclude(pk=topic.pk):
        pool += [d for _, d in parse_definitions(other.notes)]
    questions = []
    for term, definition in own:
        distract = [d for d in pool + [d2 for t2, d2 in own if t2 != term] if d != definition]
        distract = list(dict.fromkeys(distract))
        rng.shuffle(distract)
        distract = (distract + GENERIC_DISTRACTORS)[:3]
        questions.append(_place(rng, definition, distract,
                                f"Which statement best describes “{term}”?", f"{term}: {definition}."))
    subject = topic.subject.name
    other_subjects = list(dict.fromkeys(
        Topic.objects.filter(subject__user_id=topic.subject.user_id).exclude(subject_id=topic.subject_id)
        .values_list("subject__name", flat=True)))
    wrong_subjects = (other_subjects + ["Mathematics", "Geography", "Art History"])
    wrong_subjects = [s for s in wrong_subjects if s != subject][:3]
    questions.append(_place(rng, subject, wrong_subjects, f"In your syllabus, “{topic.name}” belongs to which subject?",
                            f"“{topic.name}” is part of {subject}."))
    strategy = [
        ("What is the most effective way to learn a topic like “%s”?" % topic.name,
         "Explain it in your own words and test yourself with practice questions",
         ["Re-read the notes once and hope it sticks", "Only highlight the textbook", "Skip it until the night before the exam"],
         "Active recall and self-explanation beat passive re-reading."),
        ("You scored below 60%% on “%s”. What should you do next?" % topic.name,
         "Review the mistakes, revise the weak points and retry a quiz soon",
         ["Ignore the result and move on", "Memorise only the answer key", "Stop studying this subject"],
         "Reviewing mistakes quickly turns weak topics into strong ones."),
    ]
    if topic.difficulty >= 4:
        strategy.append(("“%s” is rated %d/5 for difficulty. How should it be scheduled?" % (topic.name, topic.difficulty),
                         "Early, in short focused sessions spread over several days",
                         ["All in one session the day before the exam", "Never, it is too hard", "Only after every easy topic is finished"],
                         "Hard topics benefit from spaced, early study."))
    else:
        strategy.append(("“%s” is rated %d/5 for difficulty. What is a sensible approach?" % (topic.name, topic.difficulty),
                         "Cover it steadily and use the remaining time for revision",
                         ["Skip revision completely", "Spend all your time on it", "Study it only on exam day"],
                         "Easier topics still need a revision pass before the exam."))
    for text, correct, wrong, why in strategy:
        questions.append(_place(rng, correct, wrong, text, why))
    rng.shuffle(questions)
    return questions[:max(count, MIN_QUESTIONS)]


def study_tip(topic, mastery=None):
    if mastery is not None and mastery < 60:
        return (f"Your mastery of “{topic.name}” is {mastery:.0f}%. Re-do the questions you missed, then explain the idea aloud "
                "in two sentences without looking at your notes.")
    if topic.difficulty >= 4:
        return (f"“{topic.name}” is a hard topic: split it into 25-minute blocks over several days and finish each block "
                "with three self-made questions.")
    if topic.notes.strip():
        return f"Turn each line of your notes on “{topic.name}” into a question, cover the answer and test yourself."
    return f"Write a one-paragraph summary of “{topic.name}” from memory, then check it against your notes."
