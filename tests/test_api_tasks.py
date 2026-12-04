from app.db.base import Difficulty, TaskKind, TaskStatus
from tests.conftest import auth


def titles(response) -> list[str]:
    return [item["title"] for item in response.json()["items"]]


def test_list_returns_page_of_published_tasks_only(
    client, position, make_task
):
    make_task(title="visible")
    make_task(title="hidden", status=TaskStatus.NEEDS_REVIEW)
    make_task(title="rejected", status=TaskStatus.REJECTED)

    response = client.get(f"/positions/{position.id}/tasks")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert titles(response) == ["visible"]


def test_pagination_limit_offset_and_total(client, position, make_task):
    for _ in range(5):
        make_task()

    response = client.get(
        f"/positions/{position.id}/tasks", params={"limit": 2, "offset": 4}
    )

    body = response.json()
    assert body["total"] == 5
    assert len(body["items"]) == 1
    assert client.get(
        f"/positions/{position.id}/tasks", params={"limit": 0}
    ).status_code == 422


def test_filters_by_kind_and_difficulty(client, position, make_task):
    make_task(title="theory-junior", difficulty=Difficulty.JUNIOR)
    make_task(title="practice", kind=TaskKind.PRACTICE)
    url = f"/positions/{position.id}/tasks"

    assert titles(client.get(url, params={"kind": "practice"})) == ["practice"]
    assert titles(client.get(url, params={"difficulty": "junior"})) == [
        "theory-junior"
    ]


def test_filter_by_topic_matches_whole_element(client, position, make_task):
    make_task(title="a", topics=["asyncio", "python"])
    make_task(title="b", topics=["asyncio-extras"])
    make_task(title="c", topics=["Привет"])
    url = f"/positions/{position.id}/tasks"

    assert titles(client.get(url, params={"topic": "asyncio"})) == ["a"]
    assert titles(client.get(url, params={"topic": "ASYNCIO"})) == ["a"]
    # Exact case: SQLite folds case for ASCII only (PostgreSQL does both).
    assert titles(client.get(url, params={"topic": "Привет"})) == ["c"]


def test_text_search_in_title_and_question(client, position, make_task):
    make_task(title="Decorators", question="What is a closure?")
    make_task(title="GIL", question="Explain the global lock")
    url = f"/positions/{position.id}/tasks"

    assert titles(client.get(url, params={"q": "decor"})) == ["Decorators"]
    assert titles(client.get(url, params={"q": "GLOBAL"})) == ["GIL"]
    assert titles(client.get(url, params={"q": "nothing"})) == []


def test_search_treats_wildcards_literally(client, position, make_task):
    make_task(title="100% coverage")
    make_task(title="plain")
    url = f"/positions/{position.id}/tasks"

    assert titles(client.get(url, params={"q": "%"})) == ["100% coverage"]
    assert titles(client.get(url, params={"q": "_"})) == []


def test_unknown_position_returns_404(client):
    assert client.get("/positions/999/tasks").status_code == 404


def test_get_task_hides_unpublished(client, make_task):
    task = make_task(status=TaskStatus.NEEDS_REVIEW)
    assert client.get(f"/tasks/{task.id}").status_code == 404


def test_publish_flow_from_review_to_catalog(
    client, position, admin, make_task
):
    task = make_task(title="doubtful", status=TaskStatus.NEEDS_REVIEW)
    url = f"/positions/{position.id}/tasks"
    assert client.get(url).json()["total"] == 0

    queue = client.get("/admin/review-queue", headers=auth(admin)).json()
    assert queue["total"] == 1
    assert queue["items"][0]["id"] == task.id

    edit = client.patch(
        f"/admin/tasks/{task.id}",
        headers=auth(admin),
        json={"title": "fixed title"},
    )
    assert edit.json()["title"] == "fixed title"
    approved = client.post(
        f"/admin/tasks/{task.id}/approve",
        headers=auth(admin),
        json={"note": "ok"},
    )
    assert approved.json()["status"] == "published"

    assert titles(client.get(url)) == ["fixed title"]
    assert client.get("/admin/review-queue", headers=auth(admin)).json()[
        "total"
    ] == 0


def test_reject_removes_task_from_queue(client, admin, make_task):
    task = make_task(status=TaskStatus.NEEDS_REVIEW)

    response = client.post(
        f"/admin/tasks/{task.id}/reject",
        headers=auth(admin),
        json={"note": "spam"},
    )

    assert response.json()["status"] == "rejected"
    assert response.json()["review_note"] == "spam"
    queue = client.get("/admin/review-queue", headers=auth(admin)).json()
    assert queue["total"] == 0


def test_review_queue_is_sorted_and_paginated(client, admin, make_task):
    make_task(title="mid", status=TaskStatus.NEEDS_REVIEW, confidence=0.5)
    make_task(title="low", status=TaskStatus.NEEDS_REVIEW, confidence=0.1)
    make_task(title="high", status=TaskStatus.NEEDS_REVIEW, confidence=0.8)

    first = client.get(
        "/admin/review-queue", headers=auth(admin), params={"limit": 2}
    ).json()

    assert first["total"] == 3
    assert [t["title"] for t in first["items"]] == ["low", "mid"]


def test_admin_edit_null_does_not_break_required_fields(
    client, admin, make_task
):
    task = make_task(title="keep", solution="old", kind=TaskKind.PRACTICE)

    response = client.patch(
        f"/admin/tasks/{task.id}",
        headers=auth(admin),
        json={"title": None, "solution": None},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "keep"
    assert response.json()["solution"] is None


def test_edit_unknown_task_returns_404(client, admin):
    response = client.patch(
        "/admin/tasks/999", headers=auth(admin), json={"title": "x"}
    )
    assert response.status_code == 404


def test_add_solution_flow(client, user, position, make_task):
    task = make_task(kind=TaskKind.PRACTICE, answer=None, solution=None)
    url = f"/positions/{position.id}/tasks"

    response = client.put(
        f"/tasks/{task.id}/solution",
        headers=auth(user),
        json={
            "solution": "```python\nprint(1)\n```",
            "code_language": "python",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "needs_review"
    assert response.json()["code_language"] == "python"
    # Hidden from the catalog until a moderator approves it.
    assert client.get(url).json()["total"] == 0
    # A second attempt on the now unpublished task is not possible.
    again = client.put(
        f"/tasks/{task.id}/solution",
        headers=auth(user),
        json={"solution": "other"},
    )
    assert again.status_code == 404


def test_add_solution_conflicts_when_solution_exists(
    client, user, make_task
):
    task = make_task(kind=TaskKind.PRACTICE, solution="already here")
    response = client.put(
        f"/tasks/{task.id}/solution",
        headers=auth(user),
        json={"solution": "mine"},
    )
    assert response.status_code == 409


def test_add_solution_rejects_theory_blank_and_anonymous(
    client, user, make_task
):
    theory = make_task()
    practice = make_task(kind=TaskKind.PRACTICE, solution=None)
    body = {"solution": "text"}

    assert client.put(
        f"/tasks/{theory.id}/solution", headers=auth(user), json=body
    ).status_code == 404
    assert client.put(
        f"/tasks/{practice.id}/solution",
        headers=auth(user),
        json={"solution": "   "},
    ).status_code == 422
    assert client.put(
        f"/tasks/{practice.id}/solution", json=body
    ).status_code == 401


def test_my_tasks_lists_all_statuses_of_the_author(
    client, user, make_user, make_task
):
    other = make_user("other@example.com")
    make_task(title="mine-pub", author_id=user.id)
    make_task(
        title="mine-review", author_id=user.id, status=TaskStatus.NEEDS_REVIEW
    )
    make_task(title="not-mine", author_id=other.id)

    everything = client.get("/me/tasks", headers=auth(user))
    review_only = client.get(
        "/me/tasks", headers=auth(user), params={"status": "needs_review"}
    )

    assert everything.json()["total"] == 2
    assert set(titles(everything)) == {"mine-pub", "mine-review"}
    assert titles(review_only) == ["mine-review"]
    assert client.get("/me/tasks").status_code == 401


def test_admin_stats_counts(client, admin, user, make_task):
    make_task()
    make_task(kind=TaskKind.PRACTICE, status=TaskStatus.NEEDS_REVIEW)

    stats = client.get("/admin/stats", headers=auth(admin)).json()

    assert stats["tasks_by_status"] == {"published": 1, "needs_review": 1}
    assert stats["tasks_by_kind"] == {"theory": 1, "practice": 1}
    assert stats["users_total"] == 2
    assert stats["submissions_by_status"] == {}


def test_admin_can_change_role_but_not_own(client, admin, user):
    promoted = client.post(
        f"/admin/users/{user.id}/role",
        headers=auth(admin),
        json={"role": "admin"},
    )
    assert promoted.json()["role"] == "admin"

    own = client.post(
        f"/admin/users/{admin.id}/role",
        headers=auth(admin),
        json={"role": "user"},
    )
    assert own.status_code == 400
    missing = client.post(
        "/admin/users/999/role", headers=auth(admin), json={"role": "user"}
    )
    assert missing.status_code == 404
    invalid = client.post(
        f"/admin/users/{user.id}/role",
        headers=auth(admin),
        json={"role": "root"},
    )
    assert invalid.status_code == 422
