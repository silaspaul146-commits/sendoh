"""Protection for where money is received.

The usual way to steal a payout: take over someone's SIM, sign in, point their
receiving number at a phone you control, then close the collection. Two rules
make that slow and visible:

- A receiving number the person has never received on before waits a day
  before payouts can go to it. Going back to a number they used before is
  instant, so the real owner can undo a change straight away.
- Every change is announced on all their signed-in devices and in their inbox.
"""
import os
import time

from sqlalchemy import select

from app.core.models import ReceivingDestination

DEFAULT_HOLD = 24 * 3600


def hold_seconds() -> int:
    try:
        return max(0, int(os.getenv('SENDOH_PAYOUT_HOLD_SECONDS', DEFAULT_HOLD)))
    except ValueError:
        return DEFAULT_HOLD


def hold_until(db, destination, now: int | None = None) -> int | None:
    """When payouts to this destination may start, or None if they already can."""
    if destination is None:
        return None
    now = int(time.time()) if now is None else now
    used_before = db.scalar(select(ReceivingDestination.id).where(
        ReceivingDestination.user_id == destination.user_id,
        ReceivingDestination.version < destination.version,
        ReceivingDestination.phone == destination.phone).limit(1))
    first = destination.version == 1
    if first or used_before:
        return None
    until = destination.created_at + hold_seconds()
    return until if until > now else None


def announce_change(db, user_id, old, new):
    """Tell the person, on every device, that their receiving number changed."""
    if old is None or old.phone == new.phone:
        return
    from app.core.audit import audit
    audit(db, user_id, 'RECEIVING_CHANGED', new.id, version=new.version, method=new.method)
    from app.notifications.inbox import notify
    notify(db, user_id, 'RECEIVING_CHANGED', f'receiving-changed:{user_id}:{new.version}')


def changed_title(db, user_id, event_key) -> str:
    version = int(event_key.rsplit(':', 1)[1])
    d = db.scalar(select(ReceivingDestination).where(
        ReceivingDestination.user_id == user_id, ReceivingDestination.version == version))
    ending = d.phone[-3:] if d else '???'
    return (f'Your receiving number changed to one ending {ending}. '
            'Not you? Switch it back in Mobile Money numbers and contact Sendoh.')
