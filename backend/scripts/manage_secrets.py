"""Keep secrets in secrets/, one file per secret, readable only by you.

Never prints a secret value, only names and lengths.

  python -m scripts.manage_secrets set openai_api_key   # value from stdin (pbpaste) or a hidden prompt
  python -m scripts.manage_secrets migrate              # move secrets out of .env into secrets/
  python -m scripts.manage_secrets status               # which secrets exist, and their permissions
"""

import getpass
import os
import stat
import sys
from pathlib import Path

from copilot.config import REPO_ROOT, SECRET_NAMES, secrets_dir

DIR_MODE = 0o700
FILE_MODE = 0o600


def save_secret(folder: Path, name: str, value: str) -> None:
    if name not in SECRET_NAMES:
        raise ValueError(f"unknown secret '{name}'; expected one of: {', '.join(SECRET_NAMES)}")
    value = value.strip()
    if not value:
        raise ValueError(f"empty value for '{name}'; nothing saved")
    folder.mkdir(mode=DIR_MODE, exist_ok=True)
    folder.chmod(DIR_MODE)
    write_private(folder / name, value + "\n")


def write_private(path: Path, text: str) -> None:
    """Write through a temporary file created with owner-only permissions, then rename."""
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(temporary, path)


def migrate_from_env(env_file: Path, folder: Path) -> list[str]:
    """Move each filled secret line of .env into its file and remove that line from .env."""
    if not env_file.is_file():
        raise ValueError(f"{env_file} not found")
    kept_lines, moved = [], []
    for line in env_file.read_text(encoding="utf-8").splitlines(keepends=True):
        name, value = parse_env_line(line)
        if name in SECRET_NAMES:
            if value:
                save_secret(folder, name, value)
                moved.append(name)
            continue
        kept_lines.append(line)
    write_private(env_file, "".join(kept_lines))
    return moved


def parse_env_line(line: str) -> tuple[str | None, str]:
    if "=" not in line or line.lstrip().startswith("#"):
        return None, ""
    key, value = line.split("=", 1)
    return key.strip().lower(), value.strip().strip("'\"")


def secret_status(folder: Path) -> dict[str, str]:
    """For each secret: 'ok', 'missing' or 'too open (mode 644)'."""
    return {name: file_status(folder / name) for name in SECRET_NAMES}


def file_status(path: Path) -> str:
    if not path.is_file():
        return "missing"
    mode = stat.S_IMODE(path.stat().st_mode)
    return "ok" if mode & 0o077 == 0 else f"too open (mode {mode:o})"


def read_value_from_user(name: str) -> str:
    if sys.stdin.isatty():
        return getpass.getpass(f"{name}: ")
    return sys.stdin.read()


def main(argv: list[str]) -> int:
    command = argv[0] if argv else ""
    folder = secrets_dir()
    if command == "set" and len(argv) == 2:
        value = read_value_from_user(argv[1])
        save_secret(folder, argv[1], value)
        print(f"saved {argv[1]} ({len(value.strip())} characters) in {folder}")
    elif command == "migrate":
        moved = migrate_from_env(REPO_ROOT / ".env", folder)
        print(f"moved to {folder}: {', '.join(moved) or 'nothing'}; those lines were removed from .env")
    elif command == "status":
        for name, state in secret_status(folder).items():
            print(f"{name:<24} {state}")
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
