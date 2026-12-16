"""Secrets live in one file each, readable only by the owner, and beat leftovers in .env."""

import stat

import pytest

from copilot.config import Settings
from scripts.manage_secrets import migrate_from_env, save_secret, secret_status


def mode_of(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_saved_secret_is_readable_only_by_owner(tmp_path):
    folder = tmp_path / "secrets"
    save_secret(folder, "openai_api_key", "sk-test-value\n")

    assert (folder / "openai_api_key").read_text() == "sk-test-value\n"
    assert mode_of(folder / "openai_api_key") == 0o600
    assert mode_of(folder) == 0o700


@pytest.mark.parametrize("name, value", [("not_a_secret", "x"), ("openai_api_key", "  \n")])
def test_unknown_name_or_empty_value_is_refused(tmp_path, name, value):
    with pytest.raises(ValueError):
        save_secret(tmp_path / "secrets", name, value)
    assert not (tmp_path / "secrets" / name).exists()


def test_migrate_moves_secrets_and_keeps_plain_settings(tmp_path):
    env_file, folder = tmp_path / ".env", tmp_path / "secrets"
    env_file.write_text(
        "MONGODB_DB=retail_demo\n"
        "MONGODB_URI=mongodb+srv://app:pw@host/?retryWrites=true\n"
        "MONGODB_URI_ADMIN=\n"
        "OPENAI_API_KEY='sk-test'\n"
    )

    moved = migrate_from_env(env_file, folder)

    assert moved == ["mongodb_uri", "openai_api_key"]
    assert env_file.read_text() == "MONGODB_DB=retail_demo\n"
    assert (folder / "mongodb_uri").read_text().strip() == "mongodb+srv://app:pw@host/?retryWrites=true"
    assert (folder / "openai_api_key").read_text().strip() == "sk-test"


def test_status_flags_a_file_others_can_read(tmp_path):
    folder = tmp_path / "secrets"
    save_secret(folder, "mongodb_uri", "mongodb://x")
    (folder / "mongodb_uri").chmod(0o644)

    status = secret_status(folder)

    assert status["mongodb_uri"] == "too open (mode 644)"
    assert status["openai_api_key"] == "missing"


def test_secret_file_beats_env_file_and_empty_lines_are_ignored(tmp_path, monkeypatch):
    for name in ("MONGODB_URI", "MONGODB_URI_RETAIL_RO", "OPENAI_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    env_file, folder = tmp_path / ".env", tmp_path / "secrets"
    env_file.write_text("MONGODB_URI=from-env-file\nMONGODB_URI_RETAIL_RO=\nLLM_MODEL=gpt-test\n")
    save_secret(folder, "mongodb_uri", "from-secret-file")
    save_secret(folder, "mongodb_uri_retail_ro", "retail-secret")

    settings = Settings(_env_file=env_file, _secrets_dir=folder)

    assert settings.mongodb_uri.get_secret_value() == "from-secret-file"
    assert settings.mongodb_uri_retail_ro.get_secret_value() == "retail-secret"
    assert settings.llm_model == "gpt-test"
