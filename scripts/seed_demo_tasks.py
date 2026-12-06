"""Insert demo tasks so the UI can be explored without an LLM key.

Run ``python -m scripts.seed`` first (it creates the positions), then:

    python -m scripts.seed_demo_tasks

The script is idempotent and meant for local development only.
"""

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import Difficulty, TaskKind, TaskStatus
from app.db.models import Position, Task
from app.db.session import SessionLocal

T, P = TaskKind.THEORY, TaskKind.PRACTICE
JUNIOR, MIDDLE, SENIOR = (
    Difficulty.JUNIOR,
    Difficulty.MIDDLE,
    Difficulty.SENIOR,
)
PUBLISHED, REVIEW = TaskStatus.PUBLISHED, TaskStatus.NEEDS_REVIEW

# (kind, title, question, answer, solution, language, level, topics, status)
DEMO: dict[str, list[tuple]] = {
    "python-backend": [
        (T, "Что такое GIL?",
         "Что такое Global Interpreter Lock и как он влияет на потоки?",
         "GIL - мьютекс в CPython: в один момент байт-код исполняет "
         "только один поток. CPU-bound код не ускоряется потоками, "
         "для него используют процессы; для I/O потоки и asyncio "
         "работают хорошо.",
         None, None, MIDDLE, ["python", "concurrency"], PUBLISHED),
        (T, "Чем list отличается от tuple?",
         "Чем отличаются list и tuple и когда что использовать?",
         "list изменяемый, tuple неизменяемый и хешируемый (если "
         "элементы хешируемы), поэтому подходит для ключей словаря.",
         None, None, JUNIOR, ["python", "basics"], PUBLISHED),
        (P, "Развернуть список",
         "Напишите функцию, которая разворачивает вложенный список "
         "произвольной глубины в плоский.",
         None,
         "```python\ndef flatten(items):\n    for item in items:\n"
         "        if isinstance(item, list):\n"
         "            yield from flatten(item)\n"
         "        else:\n            yield item\n```",
         "python", MIDDLE, ["python", "recursion"], PUBLISHED),
        (P, "Первый уникальный символ",
         "Найдите индекс первого неповторяющегося символа в строке.",
         None, None, None, JUNIOR, ["python", "strings"], PUBLISHED),
        (P, "LRU-кэш",
         "Реализуйте LRU-кэш с операциями get и put за O(1).",
         None, None, None, SENIOR, ["python", "data-structures"], REVIEW),
    ],
    "frontend": [
        (T, "Что такое замыкание?",
         "Объясните, что такое замыкание в JavaScript.",
         "Функция вместе с лексическим окружением, в котором она "
         "создана: она помнит переменные внешней области даже после "
         "её завершения.",
         None, None, JUNIOR, ["javascript", "scope"], PUBLISHED),
        (T, "Event loop",
         "Как работает цикл событий и чем микрозадачи отличаются от "
         "макрозадач?",
         "Стек вызовов, очередь макрозадач и очередь микрозадач. После "
         "каждой макрозадачи цикл полностью выполняет микрозадачи "
         "(promise, queueMicrotask) и только потом берёт следующую.",
         None, None, SENIOR, ["javascript", "browser"], PUBLISHED),
        (P, "Debounce",
         "Напишите функцию debounce(fn, delay), откладывающую вызов fn.",
         None,
         "```js\nfunction debounce(fn, delay) {\n  let timer;\n"
         "  return (...args) => {\n    clearTimeout(timer);\n"
         "    timer = setTimeout(() => fn(...args), delay);\n  };\n}\n```",
         "javascript", MIDDLE, ["javascript", "performance"], PUBLISHED),
    ],
}


def _fingerprint(question: str) -> str:
    """Return a stable hash of the normalised question text."""
    return hashlib.sha256(question.lower().encode()).hexdigest()


def seed_demo_tasks(session: Session) -> int:
    """Insert missing demo tasks; return how many were created."""
    created = 0
    for slug, items in DEMO.items():
        position = session.scalar(
            select(Position).where(Position.slug == slug)
        )
        if position is None:
            print(f"Position '{slug}' not found, run scripts.seed first")
            continue
        for kind, title, question, answer, solution, lang, level, topics, (
            status
        ) in items:
            fingerprint = _fingerprint(question)
            exists = session.scalar(
                select(Task.id).where(
                    Task.position_id == position.id,
                    Task.fingerprint == fingerprint,
                )
            )
            if exists:
                continue
            session.add(
                Task(
                    position_id=position.id,
                    kind=kind,
                    title=title,
                    question=question,
                    answer=answer,
                    solution=solution,
                    code_language=lang,
                    difficulty=level,
                    topics=topics,
                    status=status,
                    confidence=0.9 if status == PUBLISHED else 0.6,
                    review_note=(
                        None if status == PUBLISHED else "Нужна проверка"
                    ),
                    fingerprint=fingerprint,
                )
            )
            created += 1
    session.commit()
    return created


def main() -> None:
    """Seed demo tasks into the configured database."""
    with SessionLocal() as session:
        print(f"Demo tasks created: {seed_demo_tasks(session)}")


if __name__ == "__main__":
    main()
