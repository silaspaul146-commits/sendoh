"""Sending codes by SMS with limits, a record of each send, and delivery reports.

Every real SMS costs money, so each number gets a daily allowance and the whole
service an hourly ceiling. The record holds the number and the provider's
message id, never the code.
"""
import hmac
import logging
import os
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update

from app.core.config import Settings
from app.core.models import SmsSend
from app.identity.otp import deliver_otp

logger = logging.getLogger('sendoh.sms')

# Providers that send real, paid messages. local and log never leave the server.
REAL_PROVIDERS = {'camoo', 'infobip'}


class SmsLimit(Exception):
    """Too many codes: for this number today, or for the service this hour."""


def per_number_daily() -> int:
    return int(os.getenv('SENDOH_SMS_PER_NUMBER_DAILY', '8'))


def hourly_ceiling() -> int:
    return int(os.getenv('SENDOH_SMS_HOURLY_LIMIT', '300'))


def check_limits(db, settings: Settings, phone: str, now: int) -> None:
    if settings.otp_provider not in REAL_PROVIDERS:
        return
    today = db.scalar(select(func.count()).select_from(SmsSend).where(
        SmsSend.phone == phone, SmsSend.created_at > now - 86400))
    if today >= per_number_daily():
        raise SmsLimit('Too many codes for this number today. Try again tomorrow.')
    hour = db.scalar(select(func.count()).select_from(SmsSend).where(SmsSend.created_at > now - 3600))
    if hour >= hourly_ceiling():
        # Unusual volume can mean someone is abusing the form to run up the bill.
        logger.error('SMS hourly ceiling reached (%s). New codes are paused for now.', hour)
        raise SmsLimit('Sendoh is sending too many codes right now. Try again in a few minutes.')


def send_code(db, settings: Settings, phone: str, challenge_id: str, code: str, purpose: str) -> str:
    """Check the limits, send, then record the send. Raises SmsLimit or the provider's error."""
    now = int(time.time())
    check_limits(db, settings, phone, now)
    receipt: dict = {}
    delivery = deliver_otp(settings, phone, challenge_id, code, receipt=receipt)
    if settings.otp_provider in REAL_PROVIDERS:
        db.add(SmsSend(phone=phone, purpose=purpose, provider=settings.otp_provider,
                       provider_id=receipt.get('provider_id'), status='SENT',
                       created_at=now, updated_at=now))
        db.commit()
    return delivery


CAMOO_STATUS = {'delivered': 'DELIVERED', 'expired': 'EXPIRED', 'delivery_failed': 'FAILED',
                'anddelivery_failed': 'FAILED', 'scheduled': 'SENT', 'sent': 'SENT', 'buffered': 'SENT'}
FINAL = {'DELIVERED', 'EXPIRED', 'FAILED'}


def router(database):
    routes = APIRouter(prefix='/api/v1/sms')

    @routes.get('/reports/camoo')
    def camoo_report(token: str = '', id: str = '', status: str = '', db=Depends(database)):
        """Camoo calls this when a message's state changes. The secret token in
        the address keeps others from writing fake reports."""
        expected = os.getenv('SENDOH_SMS_REPORT_TOKEN', '')
        if not expected or not hmac.compare_digest(token, expected):
            raise HTTPException(404, 'We couldn’t find that. Go back and try again.')
        state = CAMOO_STATUS.get(status.strip().lower())
        if id and state:
            # A final state is never replaced by a late, earlier one.
            db.execute(update(SmsSend).where(
                SmsSend.provider == 'camoo', SmsSend.provider_id == id[:64],
                SmsSend.status.notin_(FINAL)).values(status=state, updated_at=int(time.time())))
            db.commit()
        return {'ok': True}

    return routes


def summary(db, since: int) -> dict:
    """Delivery since a time: how many were sent, delivered, failed, still waiting,
    and how long delivery took. Numbers are never included."""
    rows = db.execute(select(SmsSend.status, SmsSend.created_at, SmsSend.updated_at)
                      .where(SmsSend.created_at >= since)).all()
    counts: dict[str, int] = {}
    seconds = []
    for status, created, updated in rows:
        counts[status] = counts.get(status, 0) + 1
        if status == 'DELIVERED':
            seconds.append(updated - created)
    seconds.sort()
    return dict(total=len(rows), by_status=counts,
                delivered_rate=round(counts.get('DELIVERED', 0) / len(rows), 3) if rows else None,
                median_seconds=seconds[len(seconds) // 2] if seconds else None,
                slowest_seconds=seconds[-1] if seconds else None)
