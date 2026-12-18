"""Keep secrets in secrets/, one value per file, readable only by you (mode 400).

Never prints a secret value, only names and lengths.

  python -m scripts.manage_secrets set openai_api_key   # value from stdin (pbpaste) or a hidden prompt
  python -m scripts.manage_secrets status               # which secrets exist, and their permissions
  python -m scripts.manage_secrets migrate              # old format (URIs in .env or secrets/) -> passwords
  python -m scripts.manage_secrets access-codes         # create the missing access codes (random)
  python -m scripts.manage_secrets access-codes --rotate  # replace both codes (old links stop working)
  python -m scripts.manage_secrets agent-link           # projector address with the agent code (pipe it to pbcopy)
  python -m scripts.manage_secrets customer-link        # phone address with the customer code, same as the QR
  python -m scripts.manage_secrets store-link           # the store (/loja) with the customer code
  python -m scripts.manage_secrets whatsapp-verify-token  # create it if missing, print it (pipe it to pbcopy)
"""

import getpass
import os
import secrets
import stat
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

from copilot.config import ALL_SECRET_NAMES, REPO_ROOT, SECRETS_DIR, get_settings, read_secret, secret_path
from copilot.roles import ACCESS_CODE_SECRET, Role

DIR_MODE = 0o700
FILE_MODE = 0o400
ENV_FILE = REPO_ROOT / ".env"

# Old format (PR 11 and before): a whole connection string per user, in .env or secrets/.
# old name -> (password secret, .env setting for a non-default user name, default user name)
LEGACY_URIS = {
    "mongodb_uri": ("mongodb_copilot_app_password", "MONGODB_APP_USER", "copilot_app"),
    "mongodb_uri_retail_ro": ("mongodb_retail_ro_password", "MONGODB_RETAIL_USER", "retail_ro"),
    "mongodb_uri_admin": ("mongodb_seed_admin_password", "MONGODB_ADMIN_USER", "seed_admin"),
}
LEGACY_ENV_SECRETS = set(LEGACY_URIS) | {"openai_api_key"}
WHATSAPP_VERIFY_TOKEN = "meta_webhook_verify_token"
ACCESS_CODE_BYTES = 12  # 16 URL-safe characters: short enough for a QR Code, too long to guess


def save_secret(folder: Path, name: str, value: str) -> None:
    if name not in ALL_SECRET_NAMES:
        raise ValueError(f"unknown secret '{name}'; expected one of: {', '.join(ALL_SECRET_NAMES)}")
    value = value.strip()
    if not value or any(character.isspace() for character in value):
        raise ValueError(f"'{name}' is empty or contains spaces; nothing saved")
    folder.mkdir(mode=DIR_MODE, exist_ok=True)
    folder.chmod(DIR_MODE)
    write_private(folder / name, value + "\n", FILE_MODE)


def create_access_codes(folder: Path = SECRETS_DIR, rotate: bool = False) -> list[str]:
    """Random code for each role that has none yet; an existing code is kept (the QR stays valid).

    rotate=True replaces both codes, e.g. after one showed up in a screenshot; old links stop working.
    """
    created = []
    for name in ACCESS_CODE_SECRET.values():
        if rotate or not (folder / name).is_file():
            save_secret(folder, name, secrets.token_urlsafe(ACCESS_CODE_BYTES))
            created.append(name)
    return created


def whatsapp_verify_token(folder: Path = SECRETS_DIR) -> str:
    """The token Meta sends back once to check the webhook; random, created on first use and then kept."""
    if not (folder / WHATSAPP_VERIFY_TOKEN).is_file():
        save_secret(folder, WHATSAPP_VERIFY_TOKEN, secrets.token_urlsafe(ACCESS_CODE_BYTES))
    return (folder / WHATSAPP_VERIFY_TOKEN).read_text(encoding="utf-8").strip()


def agent_link() -> str:
    return f"{mode_link(Role.AGENT)}&mode=agent"


def customer_link() -> str:
    """The address the QR Code holds: customer mode, the one a visitor's phone opens."""
    return mode_link(Role.CUSTOMER)


def store_link() -> str:
    """The store window, entered as a customer (the persona picker comes first)."""
    return mode_link(Role.CUSTOMER, page="/loja")


def mode_link(role: str, page: str = "/") -> str:
    code = read_secret(ACCESS_CODE_SECRET[role])
    if code is None:
        raise ValueError(f"no {role} access code; run make access-codes")
    return f"{get_settings().public_url}{page}?code={code.get_secret_value()}"


def write_private(path: Path, text: str, mode: int) -> None:
    """Write a temporary file created with `mode`, then rename it over `path` (atomic)."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(temporary, path)


def secret_status() -> dict[str, str]:
    """For each secret: 'ok', 'missing' or 'too open (mode 644)'."""
    return {name: file_status(secret_path(name)) for name in ALL_SECRET_NAMES}


def file_status(path: Path) -> str:
    if not path.is_file():
        return "missing"
    mode = stat.S_IMODE(path.stat().st_mode)
    return "ok" if mode & 0o077 == 0 else f"too open (mode {mode:o})"


def legacy_secrets_left(env_file: Path = ENV_FILE, folder: Path = SECRETS_DIR) -> list[str]:
    """Old-format secrets still present: lines in .env or files in secrets/."""
    in_env = [name for name, value in read_env(env_file) if name in LEGACY_ENV_SECRETS and value]
    in_folder = [f"secrets/{name}" for name in LEGACY_URIS if (folder / name).is_file()]
    return in_env + in_folder


def migrate(env_file: Path = ENV_FILE, folder: Path = SECRETS_DIR) -> list[str]:
    """Turn every old-format secret into the new files and remove the old copies.

    From each connection string only the password becomes a secret; the
    cluster address goes to MONGODB_HOST in .env, without credentials.
    """
    saved, settings = [], {}
    for old_name, value in legacy_values(env_file, folder):
        if old_name == "openai_api_key":
            save_secret(folder, old_name, value)
            saved.append(old_name)
            continue
        password_name, user_setting, default_user = LEGACY_URIS[old_name]
        host, username, password = split_connection_string(value)
        save_secret(folder, password_name, password)
        saved.append(password_name)
        settings["MONGODB_HOST"] = host
        if username != default_user:
            settings[user_setting] = username
    rewrite_env(env_file, settings)
    for old_name in LEGACY_URIS:
        (folder / old_name).unlink(missing_ok=True)
    return saved


def legacy_values(env_file: Path, folder: Path) -> list[tuple[str, str]]:
    from_env = [(name, value) for name, value in read_env(env_file) if name in LEGACY_ENV_SECRETS and value]
    from_folder = [
        (name, (folder / name).read_text(encoding="utf-8").strip()) for name in LEGACY_URIS if (folder / name).is_file()
    ]
    return from_env + from_folder


def split_connection_string(uri: str) -> tuple[str, str, str]:
    """mongodb+srv://user:pass@host/?opts -> ("mongodb+srv://host/?opts", "user", "pass")."""
    parts = urlsplit(uri)
    credentials, separator, hosts = parts.netloc.rpartition("@")
    username, _, password = credentials.partition(":")
    if not separator or not password:
        raise ValueError("an old connection string has no user and password; save the password with make secret")
    host = urlunsplit((parts.scheme, hosts, parts.path, parts.query, parts.fragment))
    return host, unquote(username), unquote(password)


def rewrite_env(env_file: Path, settings: dict[str, str]) -> None:
    """Drop old secret lines from .env and set the given plain settings."""
    if not env_file.is_file():
        return
    kept = [
        line
        for line in env_file.read_text(encoding="utf-8").splitlines(keepends=True)
        if parse_env_line(line)[0] not in LEGACY_ENV_SECRETS | {key.lower() for key in settings}
    ]
    if kept and not kept[-1].endswith("\n"):
        kept[-1] += "\n"
    kept += [f"{key}={value}\n" for key, value in settings.items()]
    write_private(env_file, "".join(kept), 0o600)


def read_env(env_file: Path) -> list[tuple[str, str]]:
    if not env_file.is_file():
        return []
    pairs = map(parse_env_line, env_file.read_text(encoding="utf-8").splitlines())
    return [(name, value) for name, value in pairs if name]


def parse_env_line(line: str) -> tuple[str | None, str]:
    if "=" not in line or line.lstrip().startswith("#"):
        return None, ""
    key, value = line.split("=", 1)
    return key.strip().lower(), value.strip().strip("'\"")


def read_value_from_user(name: str) -> str:
    if sys.stdin.isatty():
        return getpass.getpass(f"{name}: ")
    return sys.stdin.read()


def main(argv: list[str]) -> int:
    command = argv[0] if argv else ""
    if command == "set" and len(argv) == 2:
        value = read_value_from_user(argv[1])
        save_secret(SECRETS_DIR, argv[1], value)
        print(f"saved {argv[1]} ({len(value.strip())} characters) in {SECRETS_DIR}")
    elif command == "migrate":
        saved = migrate()
        print(f"saved in {SECRETS_DIR}: {', '.join(saved) or 'nothing to migrate'}")
        print("old connection strings removed; the cluster address is MONGODB_HOST in .env")
    elif command == "access-codes":
        created = create_access_codes(rotate=argv[1:] == ["--rotate"])
        print(f"created in {SECRETS_DIR}: {', '.join(created) or 'nothing (both codes exist)'}")
    elif command == "agent-link":
        sys.stdout.write(agent_link())
    elif command == "customer-link":
        sys.stdout.write(customer_link())
    elif command == "store-link":
        sys.stdout.write(store_link())
    elif command == "whatsapp-verify-token":
        sys.stdout.write(whatsapp_verify_token())
    elif command == "status":
        for name, state in secret_status().items():
            print(f"{name:<30} {state}")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ValueError as error:
        print(f"error: {error}")
        sys.exit(1)
