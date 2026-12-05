"""Optional Anthropic integration (backend only).

Every public function either returns validated data or raises :class:`AIUnavailable`
with a short machine-readable ``reason`` so callers can fall back to rules:

* ``no_key``         - ANTHROPIC_API_KEY is not configured (the normal offline demo)
* ``timeout``        - the provider did not answer within ANTHROPIC_TIMEOUT_SECONDS
* ``provider_error`` - network / HTTP / SDK error
* ``invalid_output`` - the model answered, but not with usable, valid questions
"""
import json
import logging
import re

from django.conf import settings

log = logging.getLogger(__name__)


class AIUnavailable(Exception):
    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason, self.detail = reason, detail


def is_configured():
    return bool(settings.ANTHROPIC_API_KEY)


def _client():
    if not is_configured():
        raise AIUnavailable("no_key", "ANTHROPIC_API_KEY is not set")
    import anthropic
    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=settings.ANTHROPIC_TIMEOUT_SECONDS, max_retries=0)


def _complete(prompt, max_tokens=1500):
    import anthropic
    client = _client()
    try:
        msg = client.messages.create(model=settings.ANTHROPIC_MODEL, max_tokens=max_tokens,
                                     messages=[{"role": "user", "content": prompt}])
    except anthropic.APITimeoutError as exc:
        raise AIUnavailable("timeout", str(exc))
    except Exception as exc:  # APIError, connection problems, anything else from the SDK
        raise AIUnavailable("provider_error", exc.__class__.__name__)
    return "".join(getattr(b, "text", "") for b in msg.content).strip()


def validate_questions(raw, expected_min=3, max_questions=10):
    """Return a list of clean question dicts or raise AIUnavailable('invalid_output')."""
    if isinstance(raw, dict):
        raw = raw.get("questions")
    if not isinstance(raw, list):
        raise AIUnavailable("invalid_output", "expected a JSON list of questions")
    clean = []
    for item in raw[:max_questions]:
        if not isinstance(item, dict):
            continue
        text, choices, idx = item.get("text"), item.get("choices"), item.get("correct_index")
        if not isinstance(text, str) or not 5 <= len(text.strip()) <= 500:
            continue
        if not isinstance(choices, list) or not 2 <= len(choices) <= 6 or not all(isinstance(c, str) and c.strip() for c in choices):
            continue
        choices = [c.strip()[:200] for c in choices]
        if len({c.lower() for c in choices}) != len(choices):
            continue
        if isinstance(idx, bool) or not isinstance(idx, int) or not 0 <= idx < len(choices):
            continue
        explanation = item.get("explanation") if isinstance(item.get("explanation"), str) else ""
        clean.append({"text": text.strip(), "choices": choices, "correct_index": idx, "explanation": explanation.strip()[:500]})
    if len(clean) < expected_min:
        raise AIUnavailable("invalid_output", f"only {len(clean)} valid questions")
    return clean


def generate_questions(topic, count=5):
    """Ask the model for ``count`` multiple-choice questions about a topic, validated before use."""
    prompt = (
        f"Write {count} multiple-choice quiz questions for a student studying the topic \"{topic.name}\" "
        f"in the subject \"{topic.subject.name}\" (difficulty {topic.difficulty}/5).\n"
        + (f"Syllabus notes:\n{topic.notes[:1500]}\n" if topic.notes else "")
        + "Reply with ONLY a JSON array. Each item: {\"text\": str, \"choices\": [4 distinct strings], "
          "\"correct_index\": int 0-3, \"explanation\": short str}. Exactly one choice must be correct."
    )
    text = _complete(prompt, max_tokens=2000)
    match = re.search(r"\[.*\]", text, re.S)
    try:
        raw = json.loads(match.group(0) if match else text)
    except (ValueError, TypeError):
        raise AIUnavailable("invalid_output", "response was not valid JSON")
    return validate_questions(raw)


def generate_tip(topic, mastery=None):
    """One short, practical study tip. Raises AIUnavailable when the provider cannot answer."""
    weak = f" The student's mastery is {mastery:.0f}%." if mastery is not None else ""
    text = _complete(
        f"Give one concise, practical study tip (max 2 sentences, no markdown) for learning \"{topic.name}\" "
        f"({topic.subject.name}, difficulty {topic.difficulty}/5).{weak}", max_tokens=200)
    text = text.strip().strip('"')
    if not 10 <= len(text) <= 400:
        raise AIUnavailable("invalid_output", "tip had an unusable length")
    return text
