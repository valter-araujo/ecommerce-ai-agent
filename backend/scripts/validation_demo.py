"""The database refuses bad orders: three inserts that break the schema of orders.

Runs as checkout_app, the store's purchase user. Each insert happens inside a transaction that
is always aborted, so nothing is written even if the validator is off (then it says so).
Run: python -m scripts.validation_demo
"""

import sys

from copilot import db
from copilot.config import get_settings
from copilot.proof import schema_refusals


def main() -> None:
    settings = get_settings()
    with db.connect(settings, settings.checkout_user) as client:
        refusals = schema_refusals(client[settings.mongodb_db])
    for refusal in refusals:
        verdict = "REFUSED by MongoDB (Document failed validation)" if refusal.refused else "ACCEPTED: validator is off"
        print(f"\n{refusal.label}\n  {verdict}")
        for rule in refusal.rules:
            print(f"    - {rule}")
    print("\nNothing was written: every insert ran in a transaction that was aborted.")
    sys.exit(0 if all(refusal.refused for refusal in refusals) else 1)


if __name__ == "__main__":
    main()
