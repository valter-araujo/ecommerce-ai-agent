"""Secrets: one value per file, owner-only, never part of a connection string."""

import stat

import pytest

from copilot import db
from copilot.config import (
    METRICS_SECRET_NAMES,
    VOYAGE_SECRET_NAMES,
    SecretFileError,
    Settings,
    get_settings,
    read_secret,
)
from scripts.manage_secrets import migrate, save_secret, secret_status, split_connection_string


@pytest.fixture
def secrets_folder(tmp_path, monkeypatch):
    folder = tmp_path / "secrets"
    for name in (
        "mongodb_copilot_app_password",
        "mongodb_retail_ro_password",
        "mongodb_seed_admin_password",
        "openai_api_key",
    ):
        monkeypatch.setenv(f"{name.upper()}_FILE", str(folder / name))
    return folder


def mode_of(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_saved_secret_is_read_only_for_its_owner(secrets_folder):
    save_secret(secrets_folder, "openai_api_key", "sk-test-value\n")

    assert (secrets_folder / "openai_api_key").read_text() == "sk-test-value\n"
    assert mode_of(secrets_folder / "openai_api_key") == 0o400
    assert mode_of(secrets_folder) == 0o700
    assert read_secret("openai_api_key").get_secret_value() == "sk-test-value"


@pytest.mark.parametrize("name", METRICS_SECRET_NAMES)
def test_metrics_collector_secrets_are_saved_but_never_given_to_the_api(secrets_folder, name):
    save_secret(secrets_folder, name, "value-for-the-collector")
    assert mode_of(secrets_folder / name) == 0o400
    assert name not in Settings.model_fields


@pytest.mark.parametrize("name", VOYAGE_SECRET_NAMES)
def test_voyage_keys_are_saved_and_reach_the_api(secrets_folder, monkeypatch, name):
    monkeypatch.setenv(f"{name.upper()}_FILE", str(secrets_folder / name))
    save_secret(secrets_folder, name, "al-test-key")
    assert mode_of(secrets_folder / name) == 0o400
    assert getattr(get_settings(), name).get_secret_value() == "al-test-key"


def test_saving_again_replaces_a_read_only_file(secrets_folder):
    save_secret(secrets_folder, "openai_api_key", "first")
    save_secret(secrets_folder, "openai_api_key", "second")
    assert read_secret("openai_api_key").get_secret_value() == "second"


@pytest.mark.parametrize(
    "name, value", [("not_a_secret", "x"), ("openai_api_key", "  \n"), ("openai_api_key", "two words")]
)
def test_unknown_name_empty_or_spaced_value_is_refused(secrets_folder, name, value):
    with pytest.raises(ValueError):
        save_secret(secrets_folder, name, value)
    assert not (secrets_folder / name).exists()


def test_a_file_others_can_read_is_refused_and_flagged(secrets_folder):
    save_secret(secrets_folder, "mongodb_copilot_app_password", "pw")
    (secrets_folder / "mongodb_copilot_app_password").chmod(0o644)

    with pytest.raises(SecretFileError):
        read_secret("mongodb_copilot_app_password")
    assert secret_status()["mongodb_copilot_app_password"] == "too open (mode 644)"
    assert secret_status()["openai_api_key"] == "missing"


def test_connection_string_splits_into_host_user_and_decoded_password():
    host, user, password = split_connection_string("mongodb+srv://copilot_app:p%40ss%2Fw@c0.x.mongodb.net/?w=majority")
    assert (host, user, password) == ("mongodb+srv://c0.x.mongodb.net/?w=majority", "copilot_app", "p@ss/w")


def test_migrate_keeps_only_passwords_from_env_and_old_secret_files(secrets_folder, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "MONGODB_DB=retail_demo\n"
        "MONGODB_URI=mongodb+srv://copilot_app:app-pw@c0.x.mongodb.net/?w=majority\n"
        "MONGODB_URI_ADMIN=\n"
        "OPENAI_API_KEY='sk-test'\n"
    )
    secrets_folder.mkdir()
    (secrets_folder / "mongodb_uri_retail_ro").write_text("mongodb+srv://reader:ro-pw@c0.x.mongodb.net/?w=majority\n")

    saved = migrate(env_file, secrets_folder)

    assert sorted(saved) == ["mongodb_copilot_app_password", "mongodb_retail_ro_password", "openai_api_key"]
    assert read_secret("mongodb_copilot_app_password").get_secret_value() == "app-pw"
    assert read_secret("mongodb_retail_ro_password").get_secret_value() == "ro-pw"
    assert not (secrets_folder / "mongodb_uri_retail_ro").exists()
    assert env_file.read_text() == (
        "MONGODB_DB=retail_demo\nMONGODB_HOST=mongodb+srv://c0.x.mongodb.net/?w=majority\nMONGODB_RETAIL_USER=reader\n"
    )


def test_driver_gets_user_and_password_as_separate_arguments(monkeypatch):
    received = {}
    monkeypatch.setattr(db, "MongoClient", lambda **arguments: received.update(arguments))
    settings = Settings(
        _env_file=None, mongodb_host="mongodb+srv://c0.x.mongodb.net/", mongodb_copilot_app_password="p@ss:w/rd"
    )

    db.connect(settings, settings.app_user)

    assert received["host"] == "mongodb+srv://c0.x.mongodb.net/"
    assert (received["username"], received["password"]) == ("copilot_app", "p@ss:w/rd")
    assert "p@ss" not in received["host"]


def test_missing_password_names_the_command_to_fix_it():
    settings = Settings(_env_file=None, mongodb_host="mongodb://localhost")
    with pytest.raises(RuntimeError, match="make secret NAME=mongodb_retail_ro_password"):
        db.connect(settings, settings.retail_user)


def test_access_codes_are_created_once_and_kept(tmp_path):
    from scripts.manage_secrets import create_access_codes

    assert sorted(create_access_codes(tmp_path)) == ["access_code_agent", "access_code_customer"]
    first = (tmp_path / "access_code_customer").read_text()
    assert create_access_codes(tmp_path) == []
    assert (tmp_path / "access_code_customer").read_text() == first
    assert oct((tmp_path / "access_code_agent").stat().st_mode & 0o777) == "0o400"


def test_rotate_replaces_both_codes(tmp_path):
    from scripts.manage_secrets import create_access_codes

    create_access_codes(tmp_path)
    before = {name: (tmp_path / name).read_text() for name in ("access_code_agent", "access_code_customer")}
    assert sorted(create_access_codes(tmp_path, rotate=True)) == sorted(before)
    for name, old in before.items():
        assert (tmp_path / name).read_text() != old
        assert oct((tmp_path / name).stat().st_mode & 0o777) == "0o400"


def test_each_mode_link_carries_its_own_code(tmp_path, monkeypatch):
    from scripts.manage_secrets import agent_link, create_access_codes, customer_link, store_link

    create_access_codes(tmp_path)
    for name in ("access_code_agent", "access_code_customer"):
        monkeypatch.setenv(f"{name.upper()}_FILE", str(tmp_path / name))
    agent_code = (tmp_path / "access_code_agent").read_text().strip()
    customer_code = (tmp_path / "access_code_customer").read_text().strip()
    assert agent_link().endswith(f"/?code={agent_code}&mode=agent")
    assert customer_link().endswith(f"/?code={customer_code}")
    assert store_link().endswith(f"/loja?code={customer_code}")


def test_whatsapp_verify_token_is_created_once_and_kept(tmp_path):
    from scripts.manage_secrets import whatsapp_verify_token

    first = whatsapp_verify_token(tmp_path)
    assert len(first) >= 16 and whatsapp_verify_token(tmp_path) == first
    assert stat.S_IMODE((tmp_path / "meta_webhook_verify_token").stat().st_mode) == 0o400
