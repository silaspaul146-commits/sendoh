"""The audit log: an append-only record of sensitive actions.

Each entry says who acted, what they did, on what, and for how much. It never
holds phone numbers, codes, tokens or names: ids and amounts are enough to
reconstruct what happened with the rest of the database.

Entries are written in the same transaction as the action, so an action and
its record commit or roll back together. A refusal (a limit, a pause) is
recorded on its own after the request's changes are rolled back.
"""
import time

from fastapi import HTTPException

from app.core.models import AuditEvent

ACTIONS = {
    'SIGN_IN', 'SIGN_OUT', 'SIGNED_OUT_PHONE', 'SIGNED_OUT_OTHER_PHONES',
    'SIGN_IN_NUMBER_CHANGED', 'MONEY_NUMBER_ADDED', 'MONEY_NUMBER_REMOVED',
    'RECEIVING_CHANGED', 'ACCOUNT_DELETED',
    'CONTRIBUTION_STARTED', 'PERSON_PAYMENT_STARTED', 'SETTLEMENT_STARTED',
    'REQUEST_SENT', 'CASH_RECORDED',
    'LIMIT_REACHED', 'PAYMENT_PAUSED',
    'DASHBOARD_VIEWED', 'REVIEW_RESOLVED',
}


def audit(db, actor_id, action, subject_id=None, amount=None, **detail):
    if action not in ACTIONS:
        raise ValueError(f'Unknown audit action {action}')
    db.add(AuditEvent(at=int(time.time()), actor_id=actor_id, action=action,
                      subject_id=subject_id, amount=amount, detail=detail or None))


def refuse(db, actor_id, action, status, message, amount=None, **detail):
    """Undo the request's changes, record the refusal, and stop with `message`."""
    db.rollback()
    audit(db, actor_id, action, amount=amount, **detail)
    db.commit()
    raise HTTPException(status, message)
