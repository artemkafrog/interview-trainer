from app.db.base import TaskKind, TaskStatus
from app.services.extraction.extractors import extract
from app.services.llm.schemas import ParsedTask
from app.services.pipeline import decide_status, make_fingerprint


def test_fingerprint_ignores_case_and_punctuation():
    assert make_fingerprint("What is GIL?") == make_fingerprint("what is gil")


def test_code_file_is_fenced():
    result = extract("a.py", b"print(1)")
    assert result.text.startswith("```python")


def test_low_confidence_goes_to_review():
    parsed = ParsedTask(
        kind=TaskKind.THEORY,
        title="t",
        question="q",
        answer="a",
        confidence=0.5,
    )
    assert decide_status(parsed) == TaskStatus.NEEDS_REVIEW
