"""How many documents do not match the schema of copilot/validation.py. Read-only (retail_ro).

Uses the query the MongoDB docs give for it, find({$nor: [{$jsonSchema: ...}]}), which works
whether or not the validator is on. Exit code 1 when any document fails.
Run: python -m scripts.validation_check
"""

import json
import sys

from copilot import db
from copilot.config import get_settings
from copilot.validation import VALIDATORS, count_failing


def main() -> None:
    settings = get_settings()
    with db.connect(settings, settings.retail_user) as client:
        database = client[settings.mongodb_db]
        failing = count_failing(database)
        for validator in VALIDATORS:
            total = database[validator.collection].estimated_document_count()
            print(f"{validator.collection:<12} {failing[validator.collection]} of ~{total} documents fail the schema")
            print(f"  Atlas Data Explorer filter: {json.dumps(validator.failing_filter())[:120]}...")
    sys.exit(1 if any(failing.values()) else 0)


if __name__ == "__main__":
    main()
