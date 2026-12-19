"""All or nothing, on the real cart code: the second line runs out, the first comes back.

A two-line cart where the second line asks one unit more than the warehouse has. Inside the
transaction the first line's unit is taken; the second fails, MongoDB aborts, and the unit is
back. No order is written. Runs as checkout_app, the user of the store's purchase.
Run: python -m scripts.acid_demo [REGION]   (default LATAM)
"""

import sys

from copilot import db
from copilot.checkout import OFFER_WAREHOUSE
from copilot.config import get_settings
from copilot.proof import rollback_proof

DEFAULT_REGION = "LATAM"


def main() -> None:
    region = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_REGION
    if region not in OFFER_WAREHOUSE:
        sys.exit(f"usage: python -m scripts.acid_demo [{'|'.join(OFFER_WAREHOUSE)}]")
    settings = get_settings()
    with db.connect(settings, settings.checkout_user) as client:
        proof = rollback_proof(client[settings.mongodb_db], region)
    first, second = proof.first, proof.second
    print(f"cart in {region}, one transaction:")
    print(f"  line 1  {first.sku} @ {first.warehouse}: 1 unit   (available {proof.before})")
    print(f"  line 2  {second.sku} @ {second.warehouse}: {proof.asked_of_second} units (available {second.available})")
    print(f"\ninside the transaction, after line 1: {proof.inside} available")
    print("line 2 has too few units -> the transaction is aborted")
    print(f"after the abort, line 1: {proof.after} available   (before: {proof.before})")
    print(f"order written: {'yes' if proof.committed else 'no'}")
    sys.exit(0 if not proof.committed and proof.after == proof.before else 1)


if __name__ == "__main__":
    main()
