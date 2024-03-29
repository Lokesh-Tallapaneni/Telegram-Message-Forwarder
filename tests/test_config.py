import pytest

from forwarder import config, lock
from forwarder.config import Settings, parse_credentials

HASH = "0123456789abcdef" * 2


def test_settings_survive_a_restart(tmp_path):
    path = tmp_path / "settings.json"
    Settings(api_id=12, api_hash=HASH, sources=[-1001], keep_author=True).save(path)
    assert Settings.load(path) == Settings(12, HASH, [-1001], [], True)


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"api_id": "x"}', '{"sources": 5}'])
def test_broken_settings_file_does_not_stop_the_app(tmp_path, content):
    path = tmp_path / "settings.json"
    path.write_text(content)
    assert Settings.load(path) == Settings()


def test_missing_settings_have_no_credentials(tmp_path):
    assert not Settings.load(tmp_path / "nothing.json").has_credentials


def test_credentials_are_cleaned_up():
    assert parse_credentials(" 12345 ", f" {HASH.upper()} ") == (12345, HASH)


@pytest.mark.parametrize("api_id, api_hash", [
    ("", HASH), ("YOUR_API_ID", HASH), ("0", HASH), ("12", ""), ("12", "abc"),
])
def test_bad_credentials_are_refused(api_id, api_hash):
    with pytest.raises(ValueError):
        parse_credentials(api_id, api_hash)


def test_files_live_outside_the_app_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(config.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert config.data_dir() == tmp_path / config.APP_NAME


def test_second_copy_of_the_app_is_refused(tmp_path):
    first = lock.acquire(tmp_path / "app.lock")
    with pytest.raises(lock.AlreadyRunning):
        lock.acquire(tmp_path / "app.lock")
    first.close()
    lock.acquire(tmp_path / "app.lock").close()
