"""Turn on the schema validation of the demo (copilot/validation.py). Idempotent.

Counts the documents that would fail first and stops if there are any, so the rule never
blocks the live store by surprise. WARN=1 applies it with validationAction "warn": writes go
through and MongoDB only logs the violation.
Run: python -m scripts.apply_validation [--warn]   (as seed_admin)
"""

import sys

from copilot import db
from copilot.config import get_settings
from copilot.validation import ACTION_ERROR, ACTION_WARN, VALIDATORS, apply_validators, count_failing, current_rules


def main() -> None:
    action = ACTION_WARN if "--warn" in sys.argv[1:] else ACTION_ERROR
    settings = get_settings()
    with db.connect(settings, settings.admin_user) as client:
        database = client[settings.mongodb_db]
        failing = count_failing(database)
        if any(failing.values()):
            sys.exit(f"not applied: documents that would fail {failing}; fix them first (make validation-check)")
        for line in apply_validators(database, action):
            print(line)
        for validator in VALIDATORS:
            rules = current_rules(database, validator.collection)
            print(
                f"server     {validator.collection:<12} level={rules.get('validationLevel')} "
                f"action={rules.get('validationAction')} "
                f"title={rules.get('validator', {}).get('$jsonSchema', {}).get('title')!r}"
            )


if __name__ == "__main__":
    main()
