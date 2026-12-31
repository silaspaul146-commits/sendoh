"""Close a contribution flagged REVERSED_AFTER_PAYOUT, once a person has dealt with it.

The provider reversed a contribution after the round's money was sent. Someone
settles it outside Sendoh (with the payer, the organizer or MeSomb), then runs:

  python -m app.payments.review <payment id> "what was done"

This clears only the flag. The payment's status, amounts and history stay as
they are, and the audit log records who closed it and why (that log can't be
edited). Other review flags clear themselves when the provider's record agrees.
"""
import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import load_settings
from app.core.models import ProviderPayment
from app.payments.mesomb_payments import REVERSED_AFTER_PAYOUT


def resolve(db, payment_id: str, note: str) -> str:
    note = note.strip()
    if len(note) < 5:
        raise ValueError('Say what was done, in a few words.')
    p = db.get(ProviderPayment, payment_id)
    if p is None:
        raise ValueError('No such payment.')
    if p.review_reason != REVERSED_AFTER_PAYOUT:
        raise ValueError(f'Nothing to resolve: this payment is flagged {p.review_reason or "nothing"}.')
    p.review_reason = None
    audit(db, None, 'REVIEW_RESOLVED', p.id, p.amount, previous=REVERSED_AFTER_PAYOUT,
          status=p.status, note=note[:300])
    db.commit()
    return 'Resolved. The audit log has the note.'


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with Session(create_engine(load_settings().database_url)) as db:
        try:
            print(resolve(db, sys.argv[1], sys.argv[2]))
        except ValueError as error:
            sys.exit(str(error))
