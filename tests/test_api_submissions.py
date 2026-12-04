import io

from docx import Document

from app.db.base import SubmissionStatus
from app.db.models import Submission
from tests.conftest import FakeStorage, auth

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


def upload(client, user, position, files):
    return client.post(
        f"/positions/{position.id}/submissions",
        headers=auth(user),
        files=files,
    )


def docx_bytes() -> bytes:
    buffer = io.BytesIO()
    Document().save(buffer)
    return buffer.getvalue()


def test_upload_stores_files_and_queues_processing(
    client, user, position, pipeline_calls
):
    response = upload(
        client,
        user,
        position,
        [
            ("files", ("q.txt", b"What is GIL?", "text/plain")),
            ("files", ("shot.png", PNG, "application/x-evil")),
            ("files", ("doc.docx", docx_bytes(), "text/plain")),
        ],
    )

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "uploaded"
    assert pipeline_calls == [body["id"]]
    assert len(FakeStorage.objects) == 3


def test_content_type_comes_from_content_not_from_client(
    client, user, position, db
):
    upload(
        client,
        user,
        position,
        [("files", ("shot.png", PNG, "text/html"))],
    )

    stored = db.query(Submission).one().files[0]
    assert stored.content_type == "image/png"


def test_mismatching_content_is_rejected_and_nothing_is_stored(
    client, user, position, pipeline_calls
):
    response = upload(
        client,
        user,
        position,
        [
            ("files", ("ok.txt", b"fine", "text/plain")),
            ("files", ("fake.pdf", b"<html>not a pdf</html>", "")),
        ],
    )

    assert response.status_code == 415
    assert "fake.pdf" in response.json()["detail"]
    assert FakeStorage.objects == {}
    assert pipeline_calls == []


def test_unsupported_extension_returns_415(client, user, position):
    response = upload(
        client, user, position, [("files", ("run.exe", b"MZ..", ""))]
    )
    assert response.status_code == 415


def test_path_in_filename_is_stripped(client, user, position, db):
    upload(
        client,
        user,
        position,
        [("files", ("..\\..\\etc/evil.txt", b"hello", "text/plain"))],
    )
    assert db.query(Submission).one().files[0].filename == "evil.txt"


def test_too_many_files_returns_400(client, user, position):
    files = [("files", (f"{i}.txt", b"x", "text/plain")) for i in range(11)]
    assert upload(client, user, position, files).status_code == 400


def test_oversized_file_returns_413(client, user, position, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    response = upload(
        client, user, position, [("files", ("a.txt", b"data", ""))]
    )
    assert response.status_code == 413


def test_upload_requires_login_and_active_position(
    client, user, position, admin
):
    anonymous = client.post(
        f"/positions/{position.id}/submissions",
        files=[("files", ("a.txt", b"x", ""))],
    )
    assert anonymous.status_code == 401

    client.delete(f"/positions/{position.id}", headers=auth(admin))
    archived = upload(client, user, position, [("files", ("a.txt", b"x", ""))])
    assert archived.status_code == 404


def test_active_submission_limit_returns_429(
    client, user, position, monkeypatch
):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_active_submissions_per_user", 2)
    files = [("files", ("a.txt", b"x", "text/plain"))]

    assert upload(client, user, position, files).status_code == 202
    assert upload(client, user, position, files).status_code == 202
    assert upload(client, user, position, files).status_code == 429


def test_finished_submissions_do_not_count_against_limit(
    client, user, position, db, monkeypatch
):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_active_submissions_per_user", 1)
    files = [("files", ("a.txt", b"x", "text/plain"))]
    first = upload(client, user, position, files).json()
    row = db.get(Submission, first["id"])
    row.status = SubmissionStatus.DONE
    db.commit()

    assert upload(client, user, position, files).status_code == 202


def test_submission_is_visible_to_author_and_admin_only(
    client, user, position, admin, make_user
):
    created = upload(
        client, user, position, [("files", ("a.txt", b"x", "text/plain"))]
    ).json()
    url = f"/submissions/{created['id']}"
    stranger = make_user("stranger@example.com")

    assert client.get(url, headers=auth(user)).status_code == 200
    assert client.get(url, headers=auth(admin)).status_code == 200
    assert client.get(url, headers=auth(stranger)).status_code == 404
    missing = client.get("/submissions/999", headers=auth(user))
    assert missing.status_code == 404


def test_my_submissions_newest_first_and_private(
    client, user, position, make_user
):
    files = [("files", ("a.txt", b"x", "text/plain"))]
    first = upload(client, user, position, files).json()
    second = upload(client, user, position, files).json()
    stranger = make_user("stranger@example.com")

    mine = client.get("/me/submissions", headers=auth(user)).json()
    theirs = client.get("/me/submissions", headers=auth(stranger)).json()

    assert mine["total"] == 2
    assert [s["id"] for s in mine["items"]] == [second["id"], first["id"]]
    assert theirs == {"items": [], "total": 0}
    assert client.get("/me/submissions").status_code == 401
