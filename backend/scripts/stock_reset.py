"""The demo reset from the laptop (make stock-reset); the projector's button does the same.

What it removes and restores: see copilot/demo_reset.py.
Run: python -m scripts.stock_reset   (as seed_admin)
"""

from copilot import db
from copilot.config import get_settings
from copilot.demo_reset import reset_demo


def main() -> None:
    settings = get_settings()
    with db.connect(settings, settings.admin_user) as client:
        for name, value in reset_demo(client[settings.mongodb_db]).view().items():
            print(f"{name:<22} {value:>10}")


if __name__ == "__main__":
    main()
