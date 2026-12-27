"""Fraud limits, checked before any money moves.

- A daily cap on what one account sends (contributions and person payments,
  counted as charged, over the last 24 hours).
- A lower cap during an account's first days: a stolen or brand-new account
  can't drain much before anyone notices.
- A pause when an account pays many people it hasn't paid before within an
  hour, the shape of a takeover or a scam in progress.

Every refusal is recorded in the audit log. Nothing here holds money: a
refused payment never starts, so nothing has to be returned.

All limits can be changed with environment variables, so they can be tuned
without a release.
"""
import os
import time

from sqlalchemy import func, select

from app.core.audit import refuse
from app.core.models import PersonExecution, PersonOrder, PersonQuote, ProviderPayment, User

DAY = 86400


def _int(name, default):
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def limits():
    return dict(
        daily=_int('SENDOH_DAILY_LIMIT', 500_000),
        new_daily=_int('SENDOH_NEW_ACCOUNT_DAILY_LIMIT', 100_000),
        new_days=_int('SENDOH_NEW_ACCOUNT_DAYS', 7),
        new_people_per_hour=_int('SENDOH_MAX_NEW_PEOPLE_PER_HOUR', 5),
    )


def is_new(user: User, now: int, days: int) -> bool:
    return user.created_at is not None and now - user.created_at < days * DAY


def spent(db, user_id: str, since: int) -> int:
    """What the account has sent since `since`, as charged. Failed payments don't count."""
    contributions = db.scalar(select(func.coalesce(func.sum(
        func.coalesce(ProviderPayment.charged_amount, ProviderPayment.amount)), 0)).where(
        ProviderPayment.payer_id == user_id, ProviderPayment.created_at > since,
        ProviderPayment.status.in_(('PENDING', 'SUCCEEDED')))) or 0
    person = sum(int((amounts or {}).get('total_debit', 0)) for amounts in db.scalars(
        select(PersonQuote.amounts)
        .join(PersonOrder, PersonOrder.quote_id == PersonQuote.id)
        .join(PersonExecution, PersonExecution.order_id == PersonOrder.id)
        .where(PersonOrder.payer_id == user_id, PersonExecution.created_at > since,
               PersonExecution.state != 'FAILED')))
    return int(contributions) + person


def _recipients(db, user_id, since=None, before=None):
    query = (select(PersonOrder.beneficiary_id)
             .join(PersonExecution, PersonExecution.order_id == PersonOrder.id)
             .where(PersonOrder.payer_id == user_id))
    if since is not None:
        query = query.where(PersonExecution.created_at > since)
    if before is not None:
        query = query.where(PersonExecution.created_at <= before)
    return set(db.scalars(query.distinct()))


def check_outgoing(db, user: User, amount: int, kind: str, recipient_id: str | None = None):
    """Refuse (and record) a payment that breaks a limit. Call before anything is written."""
    now = int(time.time())
    rules = limits()
    new = is_new(user, now, rules['new_days'])
    cap = rules['new_daily'] if new else rules['daily']
    already = spent(db, user.id, now - DAY)
    if already + amount > cap:
        left = max(cap - already, 0)
        message = (f'New accounts can send up to {cap:,} FCFA a day during their first week. '
                   if new else f'You can send up to {cap:,} FCFA a day. ')
        message += (f'You can still send {left:,} FCFA today. ' if left else 'Try again tomorrow. ')
        refuse(db, user.id, 'LIMIT_REACHED', 429, message + 'No money has moved.',
               amount=amount, kind=kind, rule='NEW_ACCOUNT_DAILY' if new else 'DAILY', cap=cap)
    if recipient_id:
        hour_ago = now - 3600
        before = _recipients(db, user.id, before=hour_ago)
        recent_new = _recipients(db, user.id, since=hour_ago) - before
        if recipient_id not in before and recipient_id not in recent_new \
                and len(recent_new) >= rules['new_people_per_hour']:
            refuse(db, user.id, 'PAYMENT_PAUSED', 409,
                   'For your safety, Sendoh paused this payment: you’ve paid several new people '
                   'in a short time. Try again in an hour, or contact Sendoh if this was you. '
                   'No money has moved.',
                   amount=amount, kind=kind, rule='MANY_NEW_PEOPLE', recipient=recipient_id)
