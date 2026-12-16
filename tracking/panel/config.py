"""Fixed settings of the panel. No secrets live here and the panel never reads .env."""
from datetime import date
from zoneinfo import ZoneInfo

REPO = "valter-araujo/ecommerce-ai-agent"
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
