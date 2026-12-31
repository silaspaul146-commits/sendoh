"""Alerts for the people running Sendoh: money that may be stuck.

Every few minutes the server looks at the same "needs attention" counts as the
dashboard. When one is above zero, each admin account (SENDOH_ADMIN_USERNAMES)
gets a notification and a push, at most once every six hours per problem, so a
problem that lasts is repeated but never floods the phone. Tapping it opens the
dashboard. The alert names no person, number or amount: only how many.
"""
import asyncio
import logging
import time
from contextlib import asynccontextmanager

from sqlalchemy import func, select

from app.admin.dashboard import admin_usernames, money_waiting
from app.core.models import User
from app.notifications.inbox import notify

log = logging.getLogger('sendoh.alerts')

KIND = 'ADMIN_ALERT'
REPEAT_AFTER = 6 * 3600
CHECK_EVERY = 300

# (one, many, resolved), per dashboard count.
TITLES = {
    'contributions_flagged': ('A contribution doesn’t match the provider’s record',
                              '{n} contributions don’t match the provider’s record',
                              'Contributions that didn’t match are resolved'),
    'pending_contributions': ('A contribution has been pending for over an hour',
                              '{n} contributions have been pending for over an hour',
                              'Pending contributions have cleared'),
    'payouts_in_review': ('A payout needs your review', '{n} payouts need your review',
                          'Payouts in review have cleared'),
    'payouts_sending': ('A payout has been sending for over an hour',
                        '{n} payouts have been sending for over an hour',
                        'Payouts sending have cleared'),
    'person_payments_in_review': ('A person payment needs your review',
                                  '{n} person payments need your review',
                                  'Person payments in review have cleared'),
}


def admins(db) -> list[str]:
    names = admin_usernames()
    if not names:
        return []
    return list(db.scalars(select(User.id).where(func.lower(User.username).in_(names))))


def check(db, now: int | None = None) -> int:
    """Raise alerts for whatever is waiting now. Returns how many problems were found."""
    now = now or int(time.time())
    waiting = {k: v for k, v in money_waiting(db, now).items() if v and k in TITLES}
    if not waiting:
        return 0
    window = now // REPEAT_AFTER
    for user_id in admins(db):
        for key in waiting:
            notify(db, user_id, KIND, f'admin-alert:{key}:{window}:{user_id}')
    db.commit()
    return len(waiting)


def title(db, event_key: str) -> str:
    """Live wording: the count as it is now, or that it cleared."""
    key = event_key.split(':')[1]
    one, many, cleared = TITLES.get(key, ('Something needs your attention',) * 2 + ('Cleared',))
    n = money_waiting(db).get(key, 0)
    return cleared if n == 0 else one if n == 1 else many.format(n=n)


def still_waiting(db, notification) -> bool:
    """Push only while the problem lasts and the person is still an admin."""
    user = db.get(User, notification.user_id)
    if not (user and user.username and user.username.lower() in admin_usernames()):
        return False
    return money_waiting(db).get(notification.event_key.split(':')[1], 0) > 0


def lifespan_with_alerts(base_lifespan, sessions):
    @asynccontextmanager
    async def lifespan(app):
        async with base_lifespan(app):
            stop = asyncio.Event()

            def sweep():
                with sessions() as db:
                    check(db)

            async def worker():
                while not stop.is_set():
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=CHECK_EVERY)
                    except asyncio.TimeoutError:
                        pass
                    if stop.is_set():
                        break
                    try:
                        await asyncio.to_thread(sweep)
                    except Exception:
                        log.warning('Admin alert check failed; retrying on the next check.')
                    wake = getattr(app.state, 'push_wake', None)
                    if wake:
                        wake.set()

            task = asyncio.create_task(worker()) if admin_usernames() else None
            try:
                yield
            finally:
                stop.set()
                if task:
                    await task
    return lifespan
