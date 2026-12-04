"""End-to-end smoke tests.

``test_full_flow_in_process`` runs the whole chain (register, admin,
position, upload, background pipeline, moderation, catalog) inside the
test process with a fake LLM and fake storage.

``test_full_flow_against_running_stack`` talks to a real deployment and
is skipped unless these variables are set::

    E2E_BASE_URL=http://localhost:8000
    E2E_ADMIN_EMAIL=...  E2E_ADMIN_PASSWORD=...
"""

import os
import time
import uuid

import httpx
import pytest

from app.api.routes import submissions as submissions_routes
from app.db.base import Difficulty, TaskKind
from app.services.llm.schemas import ParsedBatch, ParsedTask
from app.services.pipeline import process_submission
from tests.conftest import FakeStorage, auth

SAMPLE = b"1. What is the GIL?\nIt is a lock in CPython.\n2. Reverse a list."


class FakeLLM:
    """Returns one confident theory item and one doubtful practice item."""

    def parse_tasks(self, contents, position_title) -> ParsedBatch:
        assert contents and "GIL" in contents[0].text
        return ParsedBatch(
            tasks=[
                ParsedTask(
                    kind=TaskKind.THEORY,
                    title="What is the GIL?",
                    question="What is the Global Interpreter Lock?",
                    answer="A mutex in CPython allowing one thread at a time.",
                    difficulty=Difficulty.MIDDLE,
                    topics=["python"],
                    confidence=0.95,
                ),
                ParsedTask(
                    kind=TaskKind.PRACTICE,
                    title="Reverse a list",
                    question="Write a function that reverses a list.",
                    confidence=0.6,
                    issues=["no solution in the source"],
                ),
            ]
        )


def test_full_flow_in_process(client, session_factory, admin, monkeypatch):
    # Run the pipeline synchronously instead of through Celery.
    def run_now(submission_id: int) -> None:
        with session_factory() as session:
            process_submission(
                session, submission_id, FakeLLM(), FakeStorage()
            )

    monkeypatch.setattr(
        submissions_routes.process_submission_task, "delay", run_now
    )

    # 1. A user registers and logs in.
    client.post(
        "/auth/register",
        json={"email": "e2e@example.com", "password": "password123"},
    )
    token = client.post(
        "/auth/login",
        data={"username": "e2e@example.com", "password": "password123"},
    ).json()["access_token"]
    user_headers = {"Authorization": f"Bearer {token}"}

    # 2. The admin creates a position.
    position = client.post(
        "/positions",
        headers=auth(admin),
        json={"slug": "python-backend", "title": "Python Backend"},
    ).json()

    # 3. The user uploads a file; the pipeline runs.
    created = client.post(
        f"/positions/{position['id']}/submissions",
        headers=user_headers,
        files=[("files", ("questions.txt", SAMPLE, "text/plain"))],
    )
    assert created.status_code == 202

    # 4. Polling shows the submission is done.
    status = client.get(
        f"/submissions/{created.json()['id']}", headers=user_headers
    ).json()
    assert status["status"] == "done", status

    # 5. The confident item is public, the doubtful one waits.
    url = f"/positions/{position['id']}/tasks"
    public = client.get(url).json()
    assert [t["title"] for t in public["items"]] == ["What is the GIL?"]
    queue = client.get("/admin/review-queue", headers=auth(admin)).json()
    assert [t["title"] for t in queue["items"]] == ["Reverse a list"]

    # 6. The admin approves it; it appears in the catalog.
    task_id = queue["items"][0]["id"]
    client.post(
        f"/admin/tasks/{task_id}/approve", headers=auth(admin), json={}
    )
    assert client.get(url).json()["total"] == 2

    # 7. The user adds the missing solution; it returns to moderation.
    solved = client.put(
        f"/tasks/{task_id}/solution",
        headers=user_headers,
        json={"solution": "```python\nlst[::-1]\n```"},
    )
    assert solved.json()["status"] == "needs_review"
    assert client.get(url).json()["total"] == 1


LIVE = all(
    os.environ.get(name)
    for name in ("E2E_BASE_URL", "E2E_ADMIN_EMAIL", "E2E_ADMIN_PASSWORD")
)


@pytest.mark.skipif(not LIVE, reason="E2E_* variables are not set")
def test_full_flow_against_running_stack():
    base = os.environ["E2E_BASE_URL"].rstrip("/")
    suffix = uuid.uuid4().hex[:8]
    with httpx.Client(base_url=base, timeout=30) as http:
        assert http.get("/health").status_code == 200

        admin_token = http.post(
            "/auth/login",
            data={
                "username": os.environ["E2E_ADMIN_EMAIL"],
                "password": os.environ["E2E_ADMIN_PASSWORD"],
            },
        ).json()["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        position = http.post(
            "/positions",
            headers=admin_headers,
            json={"slug": f"e2e-{suffix}", "title": f"E2E {suffix}"},
        ).json()

        email = f"e2e-{suffix}@example.com"
        http.post(
            "/auth/register", json={"email": email, "password": "password123"}
        )
        token = http.post(
            "/auth/login", data={"username": email, "password": "password123"}
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        sub = http.post(
            f"/positions/{position['id']}/submissions",
            headers=headers,
            files=[("files", ("q.txt", SAMPLE, "text/plain"))],
        ).json()
        for _ in range(60):  # up to two minutes
            sub = http.get(f"/submissions/{sub['id']}", headers=headers).json()
            if sub["status"] in {"done", "failed"}:
                break
            time.sleep(2)
        assert sub["status"] == "done", sub

        mine = http.get("/me/tasks", headers=headers).json()
        assert mine["total"] >= 1

        http.delete(f"/positions/{position['id']}", headers=admin_headers)
