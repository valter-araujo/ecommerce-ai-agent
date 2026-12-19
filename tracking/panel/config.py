"""Fixed settings of the panel. No secrets live here and the panel never reads .env."""
import os
import re
import subprocess
from datetime import date
from zoneinfo import ZoneInfo


def github_repo(remote_url: str) -> str:
    """owner/name of a GitHub remote URL (https or ssh), or "" when it is not one."""
    match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", remote_url.strip())
    return match.group(1) if match else ""


def _origin_repo() -> str:
    """owner/name from PANEL_REPO, else from the git remote origin of this checkout."""
    if os.environ.get("PANEL_REPO"):
        return os.environ["PANEL_REPO"]
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        url = subprocess.run(["git", "remote", "get-url", "origin"], check=False, cwd=here,
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return github_repo(url)


REPO = _origin_repo()
MAIN_BRANCH = "main"
TIMEZONE = ZoneInfo("America/Sao_Paulo")
DEMO_DATE = date(2026, 12, 23)
FREEZE_DATE = date(2026, 12, 22)
DRY_RUN_DATE = date(2026, 12, 18)
SPRINT_START = date(2026, 12, 16)  # PRs without a task id merged before this are ignored
PLAN_YEAR = 2026
MIN_PLAUSIBLE_TASKS = 10  # guard against reading the wrong file
GITHUB_TIMEOUT_S = 8
GITHUB_STALE_AFTER_S = 10 * 60
