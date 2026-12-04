from app.db.base import TaskStatus
from tests.conftest import auth


def test_create_position_admin_only_and_unique_slug(client, admin):
    body = {"slug": "qa-engineer", "title": "QA", "description": "d"}

    created = client.post("/positions", headers=auth(admin), json=body)
    duplicate = client.post("/positions", headers=auth(admin), json=body)

    assert created.status_code == 201
    assert created.json()["tasks_count"] == 0
    assert created.json()["is_active"] is True
    assert duplicate.status_code == 409


def test_create_position_validates_input(client, admin):
    bad_slug = {"slug": "Bad Slug!", "title": "T"}
    blank_title = {"slug": "ok", "title": "   "}

    assert client.post(
        "/positions", headers=auth(admin), json=bad_slug
    ).status_code == 422
    assert client.post(
        "/positions", headers=auth(admin), json=blank_title
    ).status_code == 422


def test_list_counts_only_published_tasks(client, position, make_task):
    make_task()
    make_task()
    make_task(status=TaskStatus.NEEDS_REVIEW)

    listed = client.get("/positions").json()
    single = client.get(f"/positions/{position.id}").json()

    assert listed[0]["tasks_count"] == 2
    assert single["tasks_count"] == 2


def test_position_without_tasks_is_listed_with_zero(client, position):
    assert client.get("/positions").json()[0]["tasks_count"] == 0


def test_patch_updates_fields_but_not_slug(client, admin, position):
    response = client.patch(
        f"/positions/{position.id}",
        headers=auth(admin),
        json={"title": "New title", "slug": "hacked"},
    )

    assert response.status_code == 200
    assert response.json()["title"] == "New title"
    assert response.json()["slug"] == "python"


def test_delete_archives_and_patch_restores(client, admin, position):
    deleted = client.delete(f"/positions/{position.id}", headers=auth(admin))
    assert deleted.status_code == 204
    assert client.get("/positions").json() == []
    assert client.get(f"/positions/{position.id}").status_code == 404
    assert client.get(f"/positions/{position.id}/tasks").status_code == 404

    restored = client.patch(
        f"/positions/{position.id}",
        headers=auth(admin),
        json={"is_active": True},
    )

    assert restored.status_code == 200
    assert len(client.get("/positions").json()) == 1


def test_patch_and_delete_unknown_position_return_404(client, admin):
    assert client.patch(
        "/positions/999", headers=auth(admin), json={"title": "x"}
    ).status_code == 404
    assert client.delete(
        "/positions/999", headers=auth(admin)
    ).status_code == 404
