from app.core.config import Settings
from app.services import storage as storage_module


def test_default_settings_use_local_storage_dir():
    settings = Settings(_env_file=None)
    assert settings.storage_backend == "local"
    assert settings.local_storage_dir == "/data/uploads"


def test_local_storage_roundtrip(tmp_path, monkeypatch):
    settings = Settings(
        _env_file=None,
        storage_backend="local",
        local_storage_dir=str(tmp_path / "files"),
    )
    monkeypatch.setattr(storage_module, "get_settings", lambda: settings)
    store = storage_module.Storage()

    store.ensure_bucket()
    key = store.put("a.txt", b"hello", "text/plain")

    assert store.get(key) == b"hello"
    assert (tmp_path / "files" / key).read_bytes() == b"hello"
