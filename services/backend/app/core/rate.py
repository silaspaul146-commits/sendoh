"""Fixed-window rate limits shared by every server worker (one row per key)."""
import time

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from app.core.models import RateCounter


def consume(db, key: str, limit: int, window: int) -> bool:
    """Count one use of `key`. False when `limit` uses already happened in this window."""
    now = int(time.time())
    reset = db.execute(update(RateCounter).where(
        RateCounter.key == key, RateCounter.window_start <= now - window)
        .values(window_start=now, count=1))
    if reset.rowcount == 1:
        return True
    counted = db.execute(update(RateCounter).where(
        RateCounter.key == key, RateCounter.count < limit)
        .values(count=RateCounter.count + 1))
    if counted.rowcount == 1:
        return True
    if db.get(RateCounter, key) is not None:
        return False
    try:
        with db.begin_nested():
            db.add(RateCounter(key=key, window_start=now, count=1))
        return True
    except IntegrityError:  # another worker created it first
        return consume(db, key, limit, window)
